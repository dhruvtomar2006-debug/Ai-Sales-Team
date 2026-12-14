"""Control-layer, Director, Agent Runtime, and Provider schemas."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class DirectorCommandRequest(BaseModel):
    command: str = Field(min_length=2, max_length=2000)


class AgentExecuteRequest(BaseModel):
    payload: Dict[str, Any] = Field(default_factory=dict)
    requested_tools: List[str] = Field(default_factory=list)
    campaign_id: Optional[str] = None
    trigger_event: Optional[str] = None


class TenantSettingsUpdate(BaseModel):
    operating_mode: Optional[str] = None
    global_kill_switch: Optional[bool] = None
    daily_budget_usd: Optional[float] = Field(default=None, ge=0.0)
    monthly_budget_usd: Optional[float] = Field(default=None, ge=0.0)
    default_country: Optional[str] = None
    default_timezone: Optional[str] = None
    compliance_rules: Optional[Dict[str, Any]] = None


class CanSendCheckRequest(BaseModel):
    channel: str
    recipient_identifier: str
    contact_id: Optional[str] = None
    campaign_id: Optional[str] = None
    action: str = "send"
    country_code: Optional[str] = None
    recipient_timezone: Optional[str] = None
    has_unsubscribe_mechanism: bool = True
    has_approved_template: bool = False
    registry_status: str = "clear"
    attempt_count_today: int = Field(default=0, ge=0)
    approval_granted: bool = False
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)


class KillSwitchCreateRequest(BaseModel):
    scope_type: str = Field(pattern="^(global|tenant|channel|campaign)$")
    scope_id: Optional[str] = None
    reason: str = Field(min_length=2, max_length=500)


class ApprovalDecisionRequest(BaseModel):
    decision: str
    note: Optional[str] = None
    edited_payload: Optional[Dict[str, Any]] = None
    execute_mock: bool = False
    idempotency_key: Optional[str] = Field(default=None, max_length=120)


class SuppressionCreateRequest(BaseModel):
    channel: str = "all"
    identifier: str = Field(min_length=2, max_length=320)
    reason: str = Field(min_length=2, max_length=120)


class ProviderCredentialUpsert(BaseModel):
    provider_key: str = Field(min_length=2, max_length=80)
    category: str = Field(min_length=2, max_length=40)
    config: Dict[str, Any] = Field(default_factory=dict)
    is_enabled: bool = False
    is_paid_tier: bool = False
    confirm_paid_tier: bool = False


class CampaignCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    instruction_text: str = Field(min_length=3, max_length=3000)
    target_lead_count: int = Field(default=50, ge=1, le=5000)
    budget_limit_usd: float = Field(default=5.0, ge=0.0)
    channels: List[str] = Field(default_factory=lambda: ["email"])
    plan_json: Dict[str, Any] = Field(default_factory=dict)


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    limit: int = Field(default=5, ge=1, le=20)
