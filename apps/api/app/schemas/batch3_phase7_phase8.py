"""Request schemas for Phase 7 CRM Operations & Phase 8 Reliability/DPDP Privacy."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class SalesTaskCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    description: Optional[str] = Field(default=None, max_length=2000)
    lead_id: Optional[str] = None
    assignee_type: str = Field(default="human", pattern="^(human|agent)$")
    assignee_id: Optional[str] = Field(default=None, max_length=80)
    priority: str = Field(default="medium", pattern="^(low|medium|high|urgent)$")
    due_at: Optional[datetime] = None


class SalesTaskUpdateRequest(BaseModel):
    status: str = Field(pattern="^(pending|in_progress|completed|cancelled|escalated_overdue)$")


class DealCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    lead_id: Optional[str] = None
    company_id: Optional[str] = None
    stage: str = Field(default="New", max_length=60)
    value_usd: Optional[float] = Field(default=None, ge=0.0)
    is_mock: bool = False


class DealStageTransitionRequest(BaseModel):
    target_stage: str = Field(min_length=2, max_length=60)
    value_usd: Optional[float] = Field(default=None, ge=0.0)
    outcome_reason: Optional[str] = Field(default=None, max_length=1000)
    approval_request_id: Optional[str] = None
    reopen: bool = False


class CRMSyncRequest(BaseModel):
    use_mock: bool = True
    provider_key: str = Field(default="crm", max_length=80)


class CRMDataQualityRequest(BaseModel):
    create_cleanup_tasks: bool = False


class OutboxReplayRequest(BaseModel):
    max_events: int = Field(default=20, ge=1, le=200)
