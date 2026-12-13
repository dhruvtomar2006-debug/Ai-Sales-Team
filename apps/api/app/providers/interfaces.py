"""Independent communication, lead-source, and CRM provider interfaces + mock/unconfigured adapters."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
import uuid

from app.core.config import get_settings


@dataclass(frozen=True)
class ProviderActionResult:
    """Truthful provider operation response (mocks always carry is_mock=True and status='mocked')."""

    ok: bool
    provider_name: str
    status: str  # mocked | disconnected | accepted | delivered | booked | error | disabled_by_policy
    is_mock: bool = False
    external_id: Optional[str] = None
    error: Optional[str] = None
    raw_metadata: Optional[Dict[str, Any]] = None


class EmailProvider(ABC):
    provider_name: str

    @abstractmethod
    def send_email(self, to_email: str, subject: str, body: str, unsubscribe_url: str) -> ProviderActionResult:
        pass


class WhatsAppProvider(ABC):
    provider_name: str

    @abstractmethod
    def send_template(self, to_phone: str, template_name: str, params: Dict[str, str]) -> ProviderActionResult:
        pass


class SMSProvider(ABC):
    provider_name: str

    @abstractmethod
    def send_sms(self, to_phone: str, message: str, dlt_template_id: Optional[str] = None) -> ProviderActionResult:
        pass


class VoiceProvider(ABC):
    provider_name: str

    @abstractmethod
    def initiate_call(self, to_phone: str, caller_id: str, metadata: Dict[str, Any]) -> ProviderActionResult:
        pass


class CalendarProvider(ABC):
    provider_name: str

    @abstractmethod
    def book_meeting(self, attendee_email: str, title: str, start_iso: str, end_iso: str) -> ProviderActionResult:
        pass


class LeadSourceProvider(ABC):
    provider_name: str

    @abstractmethod
    def search_companies(self, query: str, limit: int = 10) -> ProviderActionResult:
        pass


class CRMProvider(ABC):
    provider_name: str

    @abstractmethod
    def sync_entity(self, entity_type: str, entity_id: str, payload: Dict[str, Any]) -> ProviderActionResult:
        pass


# --- Unconfigured (fail-closed) adapters ---

class UnconfiguredEmailProvider(EmailProvider):
    provider_name = "unconfigured"

    def send_email(self, to_email: str, subject: str, body: str, unsubscribe_url: str) -> ProviderActionResult:
        return ProviderActionResult(
            ok=False,
            provider_name=self.provider_name,
            status="disconnected",
            error="No authorized EmailProvider is configured. Configure SMTP/provider credentials first.",
        )


class UnconfiguredWhatsAppProvider(WhatsAppProvider):
    provider_name = "unconfigured"

    def send_template(self, to_phone: str, template_name: str, params: Dict[str, str]) -> ProviderActionResult:
        return ProviderActionResult(
            ok=False,
            provider_name=self.provider_name,
            status="disconnected",
            error="No authorized WhatsAppProvider is configured.",
        )


class UnconfiguredSMSProvider(SMSProvider):
    provider_name = "unconfigured"

    def send_sms(self, to_phone: str, message: str, dlt_template_id: Optional[str] = None) -> ProviderActionResult:
        return ProviderActionResult(
            ok=False,
            provider_name=self.provider_name,
            status="disconnected",
            error="No authorized SMSProvider is configured.",
        )


class UnconfiguredVoiceProvider(VoiceProvider):
    provider_name = "unconfigured"

    def initiate_call(self, to_phone: str, caller_id: str, metadata: Dict[str, Any]) -> ProviderActionResult:
        return ProviderActionResult(
            ok=False,
            provider_name=self.provider_name,
            status="disconnected",
            error="No authorized VoiceProvider is configured.",
        )


class UnconfiguredCalendarProvider(CalendarProvider):
    provider_name = "unconfigured"

    def book_meeting(self, attendee_email: str, title: str, start_iso: str, end_iso: str) -> ProviderActionResult:
        return ProviderActionResult(
            ok=False,
            provider_name=self.provider_name,
            status="disconnected",
            error="No authorized CalendarProvider is configured. Meeting cannot be marked booked without confirmation.",
        )


class UnconfiguredLeadSourceProvider(LeadSourceProvider):
    provider_name = "unconfigured"

    def search_companies(self, query: str, limit: int = 10) -> ProviderActionResult:
        return ProviderActionResult(
            ok=False,
            provider_name=self.provider_name,
            status="disconnected",
            error="No authorized LeadSourceProvider is configured.",
        )


class UnconfiguredCRMProvider(CRMProvider):
    provider_name = "unconfigured"

    def sync_entity(self, entity_type: str, entity_id: str, payload: Dict[str, Any]) -> ProviderActionResult:
        return ProviderActionResult(
            ok=False,
            provider_name=self.provider_name,
            status="disconnected",
            error="No external CRMProvider is configured.",
        )


# --- Mock adapters (strictly marked is_mock=True, status='mocked'; never perform real outreach) ---

class MockEmailProvider(EmailProvider):
    provider_name = "mock_email"

    def send_email(self, to_email: str, subject: str, body: str, unsubscribe_url: str) -> ProviderActionResult:
        return ProviderActionResult(
            ok=True,
            provider_name=self.provider_name,
            status="mocked",
            is_mock=True,
            external_id=f"mock-email-{uuid.uuid4().hex[:12]}",
            raw_metadata={"to_email": to_email, "subject": subject, "has_unsubscribe": bool(unsubscribe_url)},
        )


class MockWhatsAppProvider(WhatsAppProvider):
    provider_name = "mock_whatsapp"

    def send_template(self, to_phone: str, template_name: str, params: Dict[str, str]) -> ProviderActionResult:
        return ProviderActionResult(
            ok=True,
            provider_name=self.provider_name,
            status="mocked",
            is_mock=True,
            external_id=f"mock-wa-{uuid.uuid4().hex[:12]}",
            raw_metadata={"template_name": template_name},
        )


class MockSMSProvider(SMSProvider):
    provider_name = "mock_sms"

    def send_sms(self, to_phone: str, message: str, dlt_template_id: Optional[str] = None) -> ProviderActionResult:
        return ProviderActionResult(
            ok=True,
            provider_name=self.provider_name,
            status="mocked",
            is_mock=True,
            external_id=f"mock-sms-{uuid.uuid4().hex[:12]}",
            raw_metadata={"dlt_template_id": dlt_template_id},
        )


class MockVoiceProvider(VoiceProvider):
    provider_name = "mock_voice"

    def initiate_call(self, to_phone: str, caller_id: str, metadata: Dict[str, Any]) -> ProviderActionResult:
        return ProviderActionResult(
            ok=True,
            provider_name=self.provider_name,
            status="mocked",
            is_mock=True,
            external_id=f"mock-call-{uuid.uuid4().hex[:12]}",
            raw_metadata={"caller_id": caller_id, "ai_disclosure": True},
        )


class MockCalendarProvider(CalendarProvider):
    provider_name = "mock_calendar"

    def book_meeting(self, attendee_email: str, title: str, start_iso: str, end_iso: str) -> ProviderActionResult:
        return ProviderActionResult(
            ok=True,
            provider_name=self.provider_name,
            status="mocked",
            is_mock=True,
            external_id=f"mock-cal-{uuid.uuid4().hex[:12]}",
            raw_metadata={"title": title, "start_iso": start_iso, "end_iso": end_iso},
        )


class MockLeadSourceProvider(LeadSourceProvider):
    provider_name = "mock_lead_source"

    def search_companies(self, query: str, limit: int = 10) -> ProviderActionResult:
        return ProviderActionResult(
            ok=True,
            provider_name=self.provider_name,
            status="mocked",
            is_mock=True,
            external_id=f"mock-search-{uuid.uuid4().hex[:12]}",
            raw_metadata={"query": query, "limit": limit, "items": []},
        )


class MockCRMProvider(CRMProvider):
    provider_name = "mock_crm"

    def sync_entity(self, entity_type: str, entity_id: str, payload: Dict[str, Any]) -> ProviderActionResult:
        return ProviderActionResult(
            ok=True,
            provider_name=self.provider_name,
            status="mocked",
            is_mock=True,
            external_id=f"mock-crm-{uuid.uuid4().hex[:12]}",
            raw_metadata={"entity_type": entity_type, "entity_id": entity_id},
        )


def _health_from_env(value: str, has_mock: bool = False) -> str:
    """Map env value onto Spec §4/§15 health states: connected | mocked | disconnected | rate-limited."""
    norm = (value or "").strip().lower()
    if norm == "mock" and has_mock:
        return "mocked"
    if norm in {"", "unconfigured", "disconnected"}:
        return "mocked" if has_mock else "disconnected"
    if norm == "rate-limited":
        return "rate-limited"
    return "connected"


def get_provider_catalog() -> List[Dict[str, Any]]:
    """Report honest baseline status of all external integrations using Spec §4/§15 health states."""
    s = get_settings()
    return [
        {
            "provider_key": "gemini_llm",
            "category": "ai",
            "display_name": "Google Gemini (LLMProvider)",
            "status": "connected" if bool(s.GEMINI_API_KEY) else ("mocked" if s.LLM_PROVIDER == "mock" else "disconnected"),
            "free_tier_available": True,
            "is_paid_tier": False,
        },
        {
            "provider_key": "apollo",
            "category": "lead_generation",
            "display_name": "Apollo Research API",
            "status": "connected" if bool(s.APOLLO_API_KEY) else "disconnected",
            "free_tier_available": True,
            "is_paid_tier": False,
        },
        {
            "provider_key": "google_places",
            "category": "lead_generation",
            "display_name": "Google Maps / Places API",
            "status": "connected" if bool(s.GOOGLE_PLACES_API_KEY) else "disconnected",
            "free_tier_available": True,
            "is_paid_tier": False,
        },
        {
            "provider_key": "email_verifier",
            "category": "lead_generation",
            "display_name": "Email Verification Provider",
            "status": "connected" if bool(s.EMAIL_VERIFIER_API_KEY) else "mocked",
            "free_tier_available": True,
            "is_paid_tier": False,
        },
        {
            "provider_key": "email",
            "category": "outreach",
            "display_name": "EmailProvider",
            "status": _health_from_env(s.EMAIL_PROVIDER, has_mock=True),
            "free_tier_available": True,
            "is_paid_tier": False,
        },
        {
            "provider_key": "whatsapp",
            "category": "outreach",
            "display_name": "WhatsAppProvider",
            "status": _health_from_env(s.WHATSAPP_PROVIDER, has_mock=False),
            "free_tier_available": False,
            "is_paid_tier": True,
        },
        {
            "provider_key": "sms",
            "category": "outreach",
            "display_name": "SMSProvider",
            "status": _health_from_env(s.SMS_PROVIDER, has_mock=False),
            "free_tier_available": False,
            "is_paid_tier": True,
        },
        {
            "provider_key": "voice",
            "category": "sales_calling",
            "display_name": "VoiceProvider",
            "status": _health_from_env(s.VOICE_PROVIDER, has_mock=True),
            "free_tier_available": False,
            "is_paid_tier": True,
        },
        {
            "provider_key": "calendar",
            "category": "sales_calling",
            "display_name": "CalendarProvider",
            "status": _health_from_env(s.CALENDAR_PROVIDER, has_mock=True),
            "free_tier_available": True,
            "is_paid_tier": False,
        },
        {
            "provider_key": "external_crm",
            "category": "crm_operations",
            "display_name": "External CRMProvider",
            "status": "disconnected",
            "free_tier_available": True,
            "is_paid_tier": False,
        },
        {
            "provider_key": "linkedin",
            "category": "policy_restricted",
            "display_name": "LinkedIn Automated Scraping",
            "status": "disabled_by_policy",
            "free_tier_available": False,
            "is_paid_tier": False,
        },
    ]
