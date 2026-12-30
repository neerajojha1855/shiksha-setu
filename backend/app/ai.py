import hashlib
import json
import logging
import re
import time
import uuid
from typing import Any, Protocol

import httpx
from fastapi import HTTPException, status
from pydantic import BaseModel, ValidationError

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

VALID_CATEGORIES = (
    "textbooks",
    "stationery",
    "uniforms",
    "furniture",
    "electronics",
    "sports",
    "other",
)
VALID_CONDITIONS = ("new", "like new", "excellent", "good", "fair", "usable")
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_AADHAAR_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
_PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)

_CACHE_TTL_SECONDS = 300.0
_CACHE_MAX_ENTRIES = 256
_RESPONSE_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def scrub_pii(text: str) -> str:
    """Mask emails, Aadhaar-like 12-digit IDs, phone numbers, and URLs before external LLM calls."""
    cleaned = _EMAIL_RE.sub("[redacted-email]", text)
    cleaned = _URL_RE.sub("[redacted-url]", cleaned)
    cleaned = _AADHAAR_RE.sub("[redacted-id]", cleaned)
    cleaned = _PHONE_RE.sub("[redacted-phone]", cleaned)
    return cleaned.strip()


def clear_ai_cache() -> None:
    _RESPONSE_CACHE.clear()


def _cache_get(key: str) -> dict[str, Any] | None:
    entry = _RESPONSE_CACHE.get(key)
    if entry is None:
        return None
    expires_at, payload = entry
    if time.monotonic() > expires_at:
        _RESPONSE_CACHE.pop(key, None)
        return None
    return dict(payload)


def _cache_set(key: str, payload: dict[str, Any]) -> None:
    if len(_RESPONSE_CACHE) >= _CACHE_MAX_ENTRIES:
        oldest_key = next(iter(_RESPONSE_CACHE))
        _RESPONSE_CACHE.pop(oldest_key, None)
    _RESPONSE_CACHE[key] = (time.monotonic() + _CACHE_TTL_SECONDS, dict(payload))


class LLMProvider(Protocol):
    """Protocol for backend LLM adapters."""

    def health_check(self) -> dict[str, Any]: ...


class OpenAICompatibleLLMProvider:
    """Shared OpenAI-compatible client with PII scrubbing, timeouts, retries, and caching."""

    def __init__(
        self,
        provider_name: str,
        base_url: str,
        model: str,
        api_key: str,
        timeout_seconds: float = 15.0,
        max_retries: int = 2,
        disabled: bool = False,
    ) -> None:
        self.provider_name = provider_name
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.disabled = disabled

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def health_check(self) -> dict[str, Any]:
        if self.disabled:
            return {
                "available": False,
                "provider": "disabled",
                "model": self.model,
                "detail": "AI assistance is disabled by configuration.",
            }
        if not self.api_key:
            return {
                "available": False,
                "provider": self.provider_name,
                "model": self.model,
                "detail": f"{self.provider_name.upper()}_API_KEY is not configured.",
            }
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.get(f"{self.base_url}/models", headers=self._headers())
            if resp.status_code == 200:
                return {
                    "available": True,
                    "provider": self.provider_name,
                    "model": self.model,
                    "detail": f"{self.provider_name.title()} API is reachable.",
                }
            return {
                "available": False,
                "provider": self.provider_name,
                "model": self.model,
                "detail": f"{self.provider_name.title()} API returned status {resp.status_code}.",
            }
        except httpx.HTTPError:
            return {
                "available": False,
                "provider": self.provider_name,
                "model": self.model,
                "detail": f"Unable to reach {self.provider_name.title()} API.",
            }

    def _chat_json(
        self,
        operation: str,
        system_prompt: str,
        user_prompt: str,
        schema: type[BaseModel],
        extra_fields: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if self.disabled:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="AI assistance is disabled.",
            )
        if not self.api_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"AI assistance is not configured (missing {self.provider_name.upper()}_API_KEY).",
            )

        cache_digest = hashlib.sha256(
            f"{self.provider_name}:{self.model}:{operation}:{user_prompt}".encode("utf-8")
        ).hexdigest()
        cached = _cache_get(cache_digest)
        if cached is not None:
            if extra_fields:
                cached.update(extra_fields)
            return cached

        body = {
            "model": self.model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

        last_error = "unknown error"
        for attempt in range(self.max_retries + 1):
            try:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    resp = client.post(
                        f"{self.base_url}/chat/completions",
                        headers=self._headers(),
                        json=body,
                    )
                if resp.status_code in RETRYABLE_STATUS_CODES and attempt < self.max_retries:
                    last_error = f"HTTP {resp.status_code}"
                    time.sleep(0.5 * (attempt + 1))
                    continue

                resp.raise_for_status()
                content = resp.json()["choices"][0]["message"]["content"]
                parsed = json.loads(content)
                if not isinstance(parsed, dict):
                    raise ValueError("LLM response JSON must be an object.")
                parsed["provider"] = self.provider_name
                if extra_fields:
                    parsed.update(extra_fields)
                schema.model_validate(parsed)
                _cache_set(cache_digest, parsed)
                return parsed
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                last_error = type(exc).__name__
                if attempt < self.max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
            except (
                httpx.HTTPStatusError,
                httpx.HTTPError,
                KeyError,
                IndexError,
                TypeError,
                ValueError,
                json.JSONDecodeError,
                ValidationError,
            ) as exc:
                last_error = type(exc).__name__
                break

        logger.warning("%s AI request failed (%s)", self.provider_name, last_error)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"{self.provider_name.title()} AI request failed: {last_error}",
        )


class GroqLLMProvider(OpenAICompatibleLLMProvider):
    """Groq API adapter (primary provider)."""

    def __init__(
        self,
        settings: Settings,
        timeout_seconds: float | None = None,
        max_retries: int = 2,
    ) -> None:
        super().__init__(
            provider_name="groq",
            base_url=settings.groq_base_url,
            model=settings.groq_model,
            api_key=settings.groq_api_key,
            timeout_seconds=timeout_seconds if timeout_seconds is not None else settings.ai_timeout_seconds,
            max_retries=max_retries,
            disabled=(not settings.ai_enabled) or settings.llm_provider.lower() == "disabled",
        )


def get_llm_provider() -> GroqLLMProvider:
    return GroqLLMProvider(settings=get_settings())
