"""LLMProvider abstraction with Gemini free-tier-first adapter."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, Optional

import httpx

from app.core.config import get_settings


@dataclass(frozen=True)
class LLMResponse:
    """Structured LLM generation response."""

    ok: bool
    provider: str
    model: str
    content: str
    error: Optional[str] = None
    usage_units: int = 0


class LLMProvider(ABC):
    """Abstract interface for pluggable LLM providers."""

    provider_name: str

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True only when genuine API credentials are configured."""

    @abstractmethod
    def generate(self, system_prompt: str, user_prompt: str, json_mode: bool = False) -> LLMResponse:
        """Execute a completion call against the provider."""


class GeminiLLMProvider(LLMProvider):
    """Gemini adapter using REST API when GEMINI_API_KEY is configured."""

    provider_name = "gemini"

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None) -> None:
        settings = get_settings()
        self.api_key = api_key if api_key is not None else settings.GEMINI_API_KEY
        self.model = model or settings.GEMINI_MODEL

    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_key.strip())

    def generate(self, system_prompt: str, user_prompt: str, json_mode: bool = False) -> LLMResponse:
        if not self.is_configured():
            return LLMResponse(
                ok=False,
                provider=self.provider_name,
                model=self.model,
                content="",
                error="GEMINI_API_KEY is not configured. Add a valid key in .env or Integrations.",
            )

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}"
            f":generateContent?key={self.api_key}"
        )
        payload: Dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        }
        if json_mode:
            payload["generationConfig"] = {"responseMimeType": "application/json"}

        try:
            with httpx.Client(timeout=30.0) as client:
                resp = client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()
            candidates = data.get("candidates") or []
            text = ""
            if candidates:
                parts = (candidates[0].get("content") or {}).get("parts") or []
                text = "".join(p.get("text", "") for p in parts)
            usage = (data.get("usageMetadata") or {}).get("totalTokenCount", 0)
            return LLMResponse(
                ok=True,
                provider=self.provider_name,
                model=self.model,
                content=text,
                usage_units=int(usage or 0),
            )
        except Exception as exc:
            return LLMResponse(
                ok=False,
                provider=self.provider_name,
                model=self.model,
                content="",
                error=f"Gemini API error: {exc}",
            )


def get_llm_provider(api_key: Optional[str] = None) -> LLMProvider:
    """Return configured LLM provider adapter."""
    return GeminiLLMProvider(api_key=api_key)
