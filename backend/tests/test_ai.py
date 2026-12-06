import json
import uuid
from unittest.mock import MagicMock, patch

import httpx
import pytest

from app.ai import clear_ai_cache
from app.core.config import get_settings
from app.routers.ai import clear_ai_rate_limits
from test_school_onboarding import clear_database, client  # noqa: F401


@pytest.fixture(autouse=True)
def reset_settings_cache() -> None:
    get_settings.cache_clear()
    clear_ai_cache()
    clear_ai_rate_limits()
    yield
    get_settings.cache_clear()
    clear_ai_cache()
    clear_ai_rate_limits()


def register_user(role: str) -> str:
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
    return response.json()["access_token"]


def _groq_chat_response(payload: dict) -> MagicMock:
    resp = MagicMock(status_code=200)
    resp.raise_for_status.return_value = None
    resp.json.return_value = {
        "choices": [{"message": {"content": json.dumps(payload)}}]
    }
    return resp


def _mock_httpx_client(*, get=None, post=None) -> MagicMock:
    mock_client = MagicMock()
    if get is not None:
        if isinstance(get, Exception):
            mock_client.get.side_effect = get
        else:
            mock_client.get.return_value = get
    if post is not None:
        if isinstance(post, list):
            mock_client.post.side_effect = post
        else:
            mock_client.post.return_value = post
    cm = MagicMock()
    cm.__enter__.return_value = mock_client
    cm.__exit__.return_value = False
    return cm


def test_ai_health_unconfigured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "")
    get_settings.cache_clear()

    resp = client.get("/api/ai/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["available"] is False
    assert data["provider"] == "groq"


def test_ai_health_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "disabled")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key")
    get_settings.cache_clear()

    resp = client.get("/api/ai/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["available"] is False
    assert data["provider"] == "disabled"


def test_ai_health_reachable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key")
    get_settings.cache_clear()

    mock_resp = MagicMock(status_code=200)
    with patch("app.ai.httpx.Client", return_value=_mock_httpx_client(get=mock_resp)):
        resp = client.get("/api/ai/health")
    assert resp.status_code == 200
    assert resp.json()["available"] is True
    assert resp.json()["provider"] == "groq"


def test_ai_health_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key")
    get_settings.cache_clear()

    with patch(
        "app.ai.httpx.Client",
        return_value=_mock_httpx_client(get=httpx.ConnectError("down")),
    ):
        resp = client.get("/api/ai/health")
    assert resp.status_code == 200
    assert resp.json()["available"] is False


def test_classify_donation_requires_auth_and_role() -> None:
    unauth = client.post(
        "/api/ai/classify-donation",
        json={"title": "Math workbooks", "description": "Unused grade 6 books."},
    )
    assert unauth.status_code == 401

    school_token = register_user("school")
    forbidden = client.post(
        "/api/ai/classify-donation",
        json={"title": "Math workbooks", "description": "Unused grade 6 books."},
        headers={"Authorization": f"Bearer {school_token}"},
    )
    assert forbidden.status_code == 403


def test_classify_donation_success_and_normalization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key")
    get_settings.cache_clear()
    donor_token = register_user("donor")

    mock_resp = _groq_chat_response(
        {
            "category": "Textbooks",
            "condition": "like_new",
            "confidence": 0.92,
            "rationale": "The title and description refer to unused grade 6 workbooks.",
        }
    )
    with patch("app.ai.httpx.Client", return_value=_mock_httpx_client(post=mock_resp)):
        resp = client.post(
            "/api/ai/classify-donation",
            json={"title": "Math workbooks", "description": "Unused grade 6 books."},
            headers={"Authorization": f"Bearer {donor_token}"},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["category"] == "textbooks"
    assert data["condition"] == "like new"
    assert data["confidence"] == 0.92
    assert data["provider"] == "groq"


def test_classify_donation_retries_transient_503(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key")
    get_settings.cache_clear()
    donor_token = register_user("donor")

    transient = MagicMock(status_code=503)
    success = _groq_chat_response(
        {
            "category": "stationery",
            "condition": "new",
            "confidence": 0.88,
            "rationale": "Packs of notebooks and pens.",
        }
    )
    with (
        patch("app.ai.time.sleep") as mock_sleep,
        patch(
            "app.ai.httpx.Client",
            return_value=_mock_httpx_client(post=[transient, success]),
        ),
    ):
        resp = client.post(
            "/api/ai/classify-donation",
            json={"title": "Notebooks and pens"},
            headers={"Authorization": f"Bearer {donor_token}"},
        )

    assert resp.status_code == 200
    assert resp.json()["category"] == "stationery"
    mock_sleep.assert_called_once()


def test_classify_donation_invalid_json_returns_503(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key")
    get_settings.cache_clear()
    donor_token = register_user("donor")

    bad_resp = MagicMock(status_code=200)
    bad_resp.raise_for_status.return_value = None
    bad_resp.json.return_value = {"choices": [{"message": {"content": "not-json"}}]}

    with patch("app.ai.httpx.Client", return_value=_mock_httpx_client(post=bad_resp)):
        resp = client.post(
            "/api/ai/classify-donation",
            json={"title": "Notebooks and pens"},
            headers={"Authorization": f"Bearer {donor_token}"},
        )

    assert resp.status_code == 503


def test_summarize_need_success(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key")
    get_settings.cache_clear()
    school_token = register_user("school")

    mock_resp = _groq_chat_response(
        {
            "summary": "School needs 40 science textbooks for grade 8 classrooms.",
            "key_points": ["40 science textbooks", "Grade 8 curriculum", "Immediate term need"],
            "urgency_hint": "High",
        }
    )
    with patch("app.ai.httpx.Client", return_value=_mock_httpx_client(post=mock_resp)):
        resp = client.post(
            "/api/ai/summarize-need",
            json={
                "title": "Grade 8 Science Textbooks",
                "description": "We need 40 updated science textbooks for our new term.",
                "category": "textbooks",
                "quantity": 40,
            },
            headers={"Authorization": f"Bearer {school_token}"},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["urgency_hint"] == "high"
    assert len(data["key_points"]) == 3
    assert data["provider"] == "groq"
