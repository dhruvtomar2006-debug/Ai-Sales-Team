"""Request schemas for Phase 5 Email Deliverability/Webhooks & Phase 6 Voice/Calendar."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class DeliverabilityCheckRequest(BaseModel):
    sending_domain: str = Field(min_length=3, max_length=255)
    warmup_day: int = Field(default=1, ge=1, le=365)


class EmailSendLiveOrMockRequest(BaseModel):
    use_mock: bool = False
    warmup_day: int = Field(default=1, ge=1, le=365)
    idempotency_key: Optional[str] = Field(default=None, max_length=120)


class EmailSequenceCreateRequest(BaseModel):
    campaign_id: str
    name: str = Field(min_length=2, max_length=200)
    steps: List[Dict[str, Any]] = Field(min_length=1)


class HumanTakeoverRequest(BaseModel):
    enabled: bool = True


class OutboundCallRequest(BaseModel):
    lead_id: str
    use_mock: bool = True
    recording_consent_verified: bool = True
    country_code: Optional[str] = None
    recipient_timezone: Optional[str] = None


class CallTranscriptAnalyzeRequest(BaseModel):
    transcript_text: str = Field(min_length=2, max_length=20000)
    recording_consent_verified: bool = True


class MeetingBookRequest(BaseModel):
    lead_id: str
    title: str = Field(default="Discovery Call", min_length=2, max_length=255)
    start_iso: str
    end_iso: str
    use_mock: bool = True
