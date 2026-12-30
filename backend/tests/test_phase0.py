import pytest

from app.ai import get_llm_provider, scrub_pii
from app.core.config import get_settings
from app.models.ai_metric import AIRequestMetric


def test_scrub_pii_masks_aadhaar_email_phone_and_url() -> None:
    raw = (
        "Student Aadhaar 1234 5678 9012, email student@example.org, "
        "phone +91 98765-43210, link https://school.example.com/doc"
    )
    cleaned = scrub_pii(raw)
    assert "1234 5678 9012" not in cleaned
    assert "student@example.org" not in cleaned
    assert "98765-43210" not in cleaned
    assert "https://school.example.com" not in cleaned
    assert "[redacted-id]" in cleaned
    assert "[redacted-email]" in cleaned
    assert "[redacted-phone]" in cleaned
    assert "[redacted-url]" in cleaned


def test_phase0_config_defaults_and_feature_flags() -> None:
    settings = get_settings()
    assert settings.ai_enabled is True
    assert settings.ai_timeout_seconds == 15.0
    assert settings.enable_email_notifications is False
    assert settings.enable_voice_assistance is False
    assert settings.enable_financial_donations is False
    assert settings.enable_advanced_optimization is False


def test_ai_enabled_false_disables_groq_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AI_ENABLED", "false")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    get_settings.cache_clear()

    provider = get_llm_provider()
    health = provider.health_check()
    assert health["available"] is False
    assert health["provider"] == "disabled"


def test_ai_request_metric_model_metadata() -> None:
    assert AIRequestMetric.__tablename__ == "ai_request_metrics"
    assert {"provider", "model", "operation", "status_code", "latency_ms", "cache_hit"} <= set(
        AIRequestMetric.__table__.columns.keys()
    )
