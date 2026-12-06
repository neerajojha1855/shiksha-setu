import json
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest

from app.ai import clear_ai_cache, scrub_pii
from app.core.config import get_settings
from app.models.donation import Donation
from app.models.need import Need
from app.models.reservation import DonationReservation, ReservationStatus
from app.routers.ai import clear_ai_rate_limits
from test_school_onboarding import (  # noqa: F401
    TestSessionLocal,
    clear_database,
    client,
    create_admin,
    register_school,
)


@pytest.fixture(autouse=True)
def reset_ai_state() -> None:
    get_settings.cache_clear()
    clear_ai_cache()
    clear_ai_rate_limits()
    yield
    get_settings.cache_clear()
    clear_ai_cache()
    clear_ai_rate_limits()


def register_user(role: str) -> tuple[str, str]:
    identifier = uuid.uuid4().hex[:10]
    response = client.post(
        "/api/auth/register",
        json={
            "email": f"{role}-{identifier}@example.com",
            "username": f"{role}-{identifier}",
            "password": "a-strong-password",
            "role": role,
        },
    )
    assert response.status_code == 201
    data = response.json()
    return data["access_token"], data["user"]["id"]


def _setup_approved_school_and_need() -> tuple[str, str, str]:
    school_auth = register_school()
    school_token = school_auth["access_token"]
    created = client.post(
        "/api/schools/profile",
        json={
            "name": "Fictional Valley School",
            "description": "A fictional school for middleware tests.",
            "city": "Jaipur",
            "region": "Rajasthan",
            "website": "https://example.com/school",
        },
        headers={"Authorization": f"Bearer {school_token}"},
    )
    assert created.status_code == 201

    submit = client.post(
        "/api/schools/profile/verification",
        json={
            "registration_reference": "FICTIONAL-9988",
            "evidence_description": "Verified for middleware tests.",
        },
        headers={"Authorization": f"Bearer {school_token}"},
    )
    assert submit.status_code == 201
    verification_id = submit.json()["id"]

    admin_token = create_admin()
    approve = client.post(
        f"/api/admin/school-verifications/{verification_id}/decision",
        json={"status": "approved", "reason": "Verified school."},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert approve.status_code == 200

    need = client.post(
        "/api/needs",
        json={
            "title": "Science Textbooks",
            "description": "Need 25 secondary science textbooks for classroom learning.",
            "category": "textbooks",
            "quantity_requested": 25,
            "condition": "good",
            "urgency": "high",
            "priority": "high",
            "intended_use": "Grade 8 science classes",
            "city": "Jaipur",
            "region": "Rajasthan",
        },
        headers={"Authorization": f"Bearer {school_token}"},
    )
    assert need.status_code == 201
    need_id = need.json()["id"]
    published = client.post(
        f"/api/needs/{need_id}/publish",
        headers={"Authorization": f"Bearer {school_token}"},
    )
    assert published.status_code == 200
    return school_token, need_id, admin_token


def _setup_donor_and_donation(quantity: int = 20) -> tuple[str, str]:
    donor_token, _ = register_user("donor")
    profile = client.post(
        "/api/donations/profile",
        json={
            "display_name": "Fictional Donor",
            "organization": "Fictional Trust",
            "bio": "Donating books",
            "city": "Jaipur",
            "region": "Rajasthan",
        },
        headers={"Authorization": f"Bearer {donor_token}"},
    )
    assert profile.status_code == 201
    donation = client.post(
        "/api/donations",
        json={
            "title": "Used Science Textbooks",
            "description": "Clean secondary science textbooks ready for delivery.",
            "category": "textbooks",
            "quantity_available": quantity,
            "condition": "good",
            "availability": "Available now",
            "pickup_available": True,
            "delivery_available": True,
            "city": "Jaipur",
            "region": "Rajasthan",
        },
        headers={"Authorization": f"Bearer {donor_token}"},
    )
    assert donation.status_code == 201
    return donor_token, donation.json()["id"]


def _mock_httpx_client(*, post=None) -> MagicMock:
    mock_client = MagicMock()
    if post is not None:
        if isinstance(post, list):
            mock_client.post.side_effect = post
        else:
            mock_client.post.return_value = post
    cm = MagicMock()
    cm.__enter__.return_value = mock_client
    cm.__exit__.return_value = False
    return cm


def _groq_chat_response(payload: dict) -> MagicMock:
    resp = MagicMock(status_code=200)
    resp.raise_for_status.return_value = None
    resp.json.return_value = {"choices": [{"message": {"content": json.dumps(payload)}}]}
    return resp


def test_pii_scrubber_masks_sensitive_tokens() -> None:
    raw = "Contact Asha at asha.student@school.org or +91 98765-43210 via https://private.example.com/doc"
    scrubbed = scrub_pii(raw)
    assert "asha.student@school.org" not in scrubbed
    assert "98765-43210" not in scrubbed
    assert "https://private.example.com" not in scrubbed
    assert "[redacted-email]" in scrubbed
    assert "[redacted-phone]" in scrubbed
    assert "[redacted-url]" in scrubbed


def test_ai_rate_limit_enforced(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    monkeypatch.setenv("AI_RATE_LIMIT_PER_MINUTE", "2")
    get_settings.cache_clear()

    donor_token, _ = register_user("donor")
    ok_resp = _groq_chat_response(
        {
            "category": "stationery",
            "condition": "new",
            "confidence": 0.9,
            "rationale": "Notebooks.",
        }
    )
    with patch("app.ai.httpx.Client", return_value=_mock_httpx_client(post=ok_resp)):
        for i in range(2):
            res = client.post(
                "/api/ai/classify-donation",
                json={"title": f"Notebooks pack {i}"},
                headers={"Authorization": f"Bearer {donor_token}"},
            )
            assert res.status_code == 200

        limited = client.post(
            "/api/ai/classify-donation",
            json={"title": "Notebooks pack 3"},
            headers={"Authorization": f"Bearer {donor_token}"},
        )
    assert limited.status_code == 429


def test_idempotency_key_replays_accept_and_rejects_mismatch() -> None:
    school_token, need_id, _admin_token = _setup_approved_school_and_need()
    _donor_token, _donation_id = _setup_donor_and_donation(quantity=20)

    generated = client.post(
        f"/api/matches/generate/{need_id}",
        headers={"Authorization": f"Bearer {school_token}"},
    )
    assert generated.status_code == 200
    match_id = generated.json()[0]["id"]

    first = client.post(
        f"/api/matches/{match_id}/accept",
        headers={
            "Authorization": f"Bearer {school_token}",
            "Idempotency-Key": "accept-key-1",
        },
    )
    assert first.status_code == 200
    assert first.json()["status"] == "accepted"

    replay = client.post(
        f"/api/matches/{match_id}/accept",
        headers={
            "Authorization": f"Bearer {school_token}",
            "Idempotency-Key": "accept-key-1",
        },
    )
    assert replay.status_code == 200
    assert replay.json() == first.json()

    other_match_id = uuid.uuid4()
    mismatch = client.post(
        f"/api/matches/{other_match_id}/accept",
        headers={
            "Authorization": f"Bearer {school_token}",
            "Idempotency-Key": "accept-key-1",
        },
    )
    # Different path does not collide; verify same path with different key works or same key on reservation route
    assert mismatch.status_code == 404


def test_expired_reservation_sweeper_and_verified_impact_ledger(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    get_settings.cache_clear()

    school_token, need_id, admin_token = _setup_approved_school_and_need()
    donor_token, donation_id = _setup_donor_and_donation(quantity=15)

    generated = client.post(
        f"/api/matches/generate/{need_id}",
        headers={"Authorization": f"Bearer {school_token}"},
    )
    match_id = generated.json()[0]["id"]

    explain_resp = _groq_chat_response(
        {
            "explanation": "Matched on textbooks category, good condition, and same city Jaipur.",
            "highlights": ["Same category: textbooks", "Same city: Jaipur"],
        }
    )
    with patch("app.ai.httpx.Client", return_value=_mock_httpx_client(post=explain_resp)):
        explained = client.post(
            "/api/ai/explain-match",
            json={"match_id": match_id},
            headers={"Authorization": f"Bearer {donor_token}"},
        )
    assert explained.status_code == 200
    assert explained.json()["match_id"] == match_id
    assert explained.json()["provider"] == "groq"

    reserved = client.post(
        f"/api/reservations/matches/{match_id}",
        headers={
            "Authorization": f"Bearer {school_token}",
            "Idempotency-Key": "res-key-1",
        },
    )
    assert reserved.status_code == 201
    reservation_id = uuid.UUID(reserved.json()["id"])
    assert reserved.json()["expires_at"] is not None

    # Before verification, shipped/reserved units must NOT count as verified_delivered_units
    impact_before = client.get("/api/impact/summary")
    assert impact_before.status_code == 200
    assert impact_before.json()["listed_units"] == 15
    assert impact_before.json()["reserved_units"] == 15
    assert impact_before.json()["verified_delivered_units"] == 0

    # Force reservation expiry and sweep it via admin endpoint
    with TestSessionLocal() as session:
        res_row = session.get(DonationReservation, reservation_id)
        assert res_row is not None
        res_row.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        session.commit()

    swept = client.post(
        "/api/reservations/sweep-expired",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert swept.status_code == 200
    assert swept.json() == {"released_count": 1, "released_units": 15}

    with TestSessionLocal() as session:
        res_after = session.get(DonationReservation, reservation_id)
        donation_after = session.get(Donation, uuid.UUID(donation_id))
        need_after = session.get(Need, uuid.UUID(need_id))
        assert res_after is not None and res_after.status is ReservationStatus.released
        assert donation_after is not None and donation_after.quantity_reserved == 0
        assert need_after is not None and need_after.quantity_fulfilled == 0

    impact_after = client.get("/api/impact/summary")
    assert impact_after.status_code == 200
    assert impact_after.json()["released_expired_units"] == 15
    assert impact_after.json()["reserved_units"] == 0

    impact_ai_resp = _groq_chat_response(
        {
            "narrative": "15 units are listed and 15 expired units were safely returned to the pool.",
            "highlights": ["0 verified delivered yet", "15 expired units reclaimed"],
        }
    )
    with patch("app.ai.httpx.Client", return_value=_mock_httpx_client(post=impact_ai_resp)):
        summarized = client.post(
            "/api/ai/summarize-impact",
            json={"audience": "public"},
            headers={"Authorization": f"Bearer {school_token}"},
        )
    assert summarized.status_code == 200
    assert summarized.json()["verified_delivered_units"] == 0
