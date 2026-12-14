"""Request schemas for Phase 2 vertical slice API endpoints."""

from typing import List, Optional

from pydantic import BaseModel, Field


class LeadQualifyRequest(BaseModel):
    min_score: float = Field(default=50.0, ge=0.0, le=100.0)
    target_industries: Optional[List[str]] = None
    target_roles: Optional[List[str]] = None
    target_countries: Optional[List[str]] = None


class CampaignQualifyRequest(LeadQualifyRequest):
    lead_ids: Optional[List[str]] = None


class GenerateDraftRequest(BaseModel):
    campaign_id: Optional[str] = None


class EditDraftRequest(BaseModel):
    subject: str = Field(min_length=1, max_length=500)
    body_text: str = Field(min_length=1, max_length=20000)


class MockEmailSendRequest(BaseModel):
    idempotency_key: Optional[str] = Field(default=None, max_length=120)


class SimulateReplyRequest(BaseModel):
    reply_text: str = Field(min_length=1, max_length=5000)


class MockBookMeetingRequest(BaseModel):
    lead_id: str = Field(min_length=1, max_length=36)
    title: str = Field(default="[MOCK] Discovery Call", min_length=2, max_length=255)
    start_iso: str = Field(min_length=10, max_length=64)
    end_iso: str = Field(min_length=10, max_length=64)
