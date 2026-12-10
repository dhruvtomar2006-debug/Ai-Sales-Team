"""Separate provider interfaces with truthful unconfigured adapters."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.core.config import get_settings


@dataclass(frozen=True)
class ProviderActionResult:
    """Truthful provider operation response (never claims unconfirmed success)."""

    ok: bool
    provider_name: str
    status: str  # unconfigured | accepted | delivered | booked | error | disabled_by_policy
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


class UnconfiguredEmailProvider(EmailProvider):
    provider_name = "unconfigured"

    def send_email(self, to_email: str, subject: str, body: str, unsubscribe_url: str) -> ProviderActionResult:
        return ProviderActionResult(
            ok=False,
            provider_name=self.provider_name,
            status="unconfigured",
            error="No authorized EmailProvider is configured. Configure SMTP/provider credentials first.",
        )


class UnconfiguredWhatsAppProvider(WhatsAppProvider):
    provider_name = "unconfigured"

    def send_template(self, to_phone: str, template_name: str, params: Dict[str, str]) -> ProviderActionResult:
        return ProviderActionResult(
            ok=False,
            provider_name=self.provider_name,
            status="unconfigured",
            error="No authorized WhatsAppProvider is configured.",
        )


class UnconfiguredSMSProvider(SMSProvider):
    provider_name = "unconfigured"

    def send_sms(self, to_phone: str, message: str, dlt_template_id: Optional[str] = None) -> ProviderActionResult:
        return ProviderActionResult(
            ok=False,
            provider_name=self.provider_name,
            status="unconfigured",
            error="No authorized SMSProvider is configured.",
        )


class UnconfiguredVoiceProvider(VoiceProvider):
    provider_name = "unconfigured"

    def initiate_call(self, to_phone: str, caller_id: str, metadata: Dict[str, Any]) -> ProviderActionResult:
        return ProviderActionResult(
            ok=False,
            provider_name=self.provider_name,
            status="unconfigured",
            error="No authorized VoiceProvider is configured.",
        )


class UnconfiguredCalendarProvider(CalendarProvider):
    provider_name = "unconfigured"

    def book_meeting(self, attendee_email: str, title: str, start_iso: str, end_iso: str) -> ProviderActionResult:
        return ProviderActionResult(
            ok=False,
            provider_name=self.provider_name,
            status="unconfigured",
            error="No authorized CalendarProvider is configured. Meeting cannot be marked booked without confirmation.",
        )


def get_provider_catalog() -> List[Dict[str, Any]]:
    """Report honest baseline status of all external integrations from environment."""
    s = get_settings()
    return [
        {
            "provider_key": "gemini_llm",
            "category": "ai",
            "display_name": "Google Gemini (LLMProvider)",
            "status": "configured" if bool(s.GEMINI_API_KEY) else "unconfigured",
            "free_tier_available": True,
            "is_paid_tier": False,
        },
        {
            "provider_key": "apollo",
            "category": "lead_generation",
            "display_name": "Apollo Research API",
            "status": "configured" if bool(s.APOLLO_API_KEY) else "unconfigured",
            "free_tier_available": True,
            "is_paid_tier": False,
        },
        {
            "provider_key": "google_places",
            "category": "lead_generation",
            "display_name": "Google Maps / Places API",
            "status": "configured" if bool(s.GOOGLE_PLACES_API_KEY) else "unconfigured",
            "free_tier_available": True,
            "is_paid_tier": False,
        },
        {
            "provider_key": "email_verifier",
            "category": "lead_generation",
            "display_name": "Email Verification Provider",
            "status": "configured" if bool(s.EMAIL_VERIFIER_API_KEY) else "unconfigured",
            "free_tier_available": True,
            "is_paid_tier": False,
        },
        {
            "provider_key": "email",
            "category": "outreach",
            "display_name": "EmailProvider",
            "status": "unconfigured" if s.EMAIL_PROVIDER == "unconfigured" else "configured",
            "free_tier_available": True,
            "is_paid_tier": False,
        },
        {
            "provider_key": "whatsapp",
            "category": "outreach",
            "display_name": "WhatsAppProvider",
            "status": "unconfigured" if s.WHATSAPP_PROVIDER == "unconfigured" else "configured",
            "free_tier_available": False,
            "is_paid_tier": True,
        },
        {
            "provider_key": "sms",
            "category": "outreach",
            "display_name": "SMSProvider",
            "status": "unconfigured" if s.SMS_PROVIDER == "unconfigured" else "configured",
            "free_tier_available": False,
            "is_paid_tier": True,
        },
        {
            "provider_key": "voice",
            "category": "sales_calling",
            "display_name": "VoiceProvider",
            "status": "unconfigured" if s.VOICE_PROVIDER == "unconfigured" else "configured",
            "free_tier_available": False,
            "is_paid_tier": True,
        },
        {
            "provider_key": "calendar",
            "category": "sales_calling",
            "display_name": "CalendarProvider",
            "status": "unconfigured" if s.CALENDAR_PROVIDER == "unconfigured" else "configured",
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
