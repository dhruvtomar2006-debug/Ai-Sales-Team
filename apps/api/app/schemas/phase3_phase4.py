"""Pydantic request schemas for Phase 3 (Lead Discovery/Enrichment/Evals) & Phase 4 (Campaign Builder/Planner)."""

from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class LeadDiscoverRequest(BaseModel):
    provider: str = Field(pattern="^(apollo|google_places)$")
    query: str = Field(min_length=2, max_length=200)
    location: Optional[str] = Field(default=None, max_length=120)
    limit: int = Field(default=5, ge=1, le=25)
    use_mock: bool = True
    campaign_id: Optional[str] = None
    daily_credit_cap: int = Field(default=50, ge=1, le=500)


class CompanyEnrichRequest(BaseModel):
    use_mock: bool = True


class VerifyEmailRequest(BaseModel):
    use_mock: bool = True


class EvalRunRequest(BaseModel):
    dataset_name: str = Field(default="all", pattern="^(all|reply_classification|campaign_parsing|lead_scoring|voice_safety)$")


class CampaignBuilderRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    product: Optional[str] = None
    business_description: Optional[str] = None
    instruction_text: Optional[str] = None
    industry: Optional[str] = None
    audience: Optional[str] = None
    country: str = Field(default="IN", max_length=10)
    company_size: Optional[str] = None
    roles: List[str] = Field(default_factory=list)
    lead_count: int = Field(default=50, ge=1, le=5000)
    sources: List[str] = Field(default_factory=lambda: ["csv_import"])
    min_score: float = Field(default=50.0, ge=0.0, le=100.0)
    channels: List[str] = Field(default_factory=lambda: ["email"])
    email_sequence_steps: int = Field(default=3, ge=1, le=10)
    follow_up_intervals_days: List[int] = Field(default_factory=lambda: [3, 7, 14])
    start_date: Optional[str] = None
    working_days: List[str] = Field(default_factory=lambda: ["Mon", "Tue", "Wed", "Thu", "Fri"])
    working_hours: Dict[str, int] = Field(default_factory=lambda: {"start_hour": 10, "end_hour": 19})
    daily_limit: int = Field(default=25, ge=1, le=500)
    budget_usd: float = Field(default=5.0, ge=0.0, le=5000.0)
    objective: str = Field(default="book_discovery_meetings", max_length=120)
    approval_mode: Optional[str] = None
    save_mode: str = Field(default="submit_for_approval", pattern="^(draft|template|submit_for_approval)$")


class CampaignStateRequest(BaseModel):
    action: str = Field(pattern="^(activate|pause|resume|stop)$")


class DailyPlanQueueRequest(BaseModel):
    enqueue_tasks: bool = True
