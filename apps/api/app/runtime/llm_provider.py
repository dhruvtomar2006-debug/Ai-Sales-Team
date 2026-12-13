"""LLMProvider abstraction with Gemini and MockLLMProvider + Pydantic retry-once validation."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
import json
from typing import Any, Callable, Dict, Generic, Optional, Type, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class LLMResponse:
    """Structured LLM generation response."""

    ok: bool
    provider: str
    model: str
    content: str
    is_mock: bool = False
    error: Optional[str] = None
    usage_units: int = 0


@dataclass(frozen=True)
class StructuredLLMResult(Generic[T]):
    """Result of Pydantic-validated structured LLM call with retry-once fail-safe."""

    ok: bool
    provider: str
    model: str
    parsed: Optional[T]
    attempts: int
    action_taken: str  # validated | fail_safe_no_action
    is_mock: bool = False
    error: Optional[str] = None


class LLMProvider(ABC):
    """Abstract interface for pluggable LLM providers."""

    provider_name: str

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True when usable (genuine API key or explicit mock mode)."""

    @abstractmethod
    def generate(self, system_prompt: str, user_prompt: str, json_mode: bool = False) -> LLMResponse:
        """Execute a completion call against the provider."""

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema_model: Type[T],
        max_retries: int = 1,
    ) -> StructuredLLMResult[T]:
        """Validate LLM JSON against a Pydantic schema; retry once on invalid output, then fail safe."""
        attempts = 0
        last_error = "Unknown validation failure"
        prompt = user_prompt

        while attempts <= max_retries:
            attempts += 1
            raw = self.generate(system_prompt=system_prompt, user_prompt=prompt, json_mode=True)
            if not raw.ok:
                last_error = raw.error or "LLM generation failed."
                continue
            try:
                data = json.loads(raw.content)
                validated = schema_model.model_validate(data)
                return StructuredLLMResult(
                    ok=True,
                    provider=raw.provider,
                    model=raw.model,
                    parsed=validated,
                    attempts=attempts,
                    action_taken="validated",
                    is_mock=raw.is_mock,
                )
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = f"Schema validation error on attempt {attempts}: {exc}"
                prompt = (
                    f"{user_prompt}\n\n"
                    f"Previous JSON output failed schema validation ({exc}). "
                    f"Return valid JSON matching schema {schema_model.__name__}."
                )

        return StructuredLLMResult(
            ok=False,
            provider=self.provider_name,
            model=getattr(self, "model", "unknown"),
            parsed=None,
            attempts=attempts,
            action_taken="fail_safe_no_action",
            is_mock=(self.provider_name == "mock"),
            error=last_error,
        )


class MockLLMProvider(LLMProvider):
    """Deterministic mock LLM provider for offline Phase 1-2 testing (never makes external calls)."""

    provider_name = "mock"

    def __init__(
        self,
        response_fn: Optional[Callable[[str, str, int], str]] = None,
        model: str = "mock-llm-v1",
    ) -> None:
        self.model = model
        self._response_fn = response_fn
        self._call_count = 0

    def is_configured(self) -> bool:
        return True

    def generate(self, system_prompt: str, user_prompt: str, json_mode: bool = False) -> LLMResponse:
        self._call_count += 1
        if self._response_fn is not None:
            content = self._response_fn(system_prompt, user_prompt, self._call_count)
        elif json_mode:
            content = json.dumps({"status": "mocked", "summary": "Deterministic mock JSON response"})
        else:
            content = "[MOCK_LLM] Deterministic mock response."
        return LLMResponse(
            ok=True,
            provider=self.provider_name,
            model=self.model,
            content=content,
            is_mock=True,
            usage_units=0,
        )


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
                is_mock=False,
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


def get_llm_provider(api_key: Optional[str] = None, mode: Optional[str] = None) -> LLMProvider:
    """Return configured LLM provider adapter (mock or Gemini)."""
    selected = (mode or get_settings().LLM_PROVIDER or "gemini").lower()
    if selected == "mock":
        return MockLLMProvider()
    return GeminiLLMProvider(api_key=api_key)
