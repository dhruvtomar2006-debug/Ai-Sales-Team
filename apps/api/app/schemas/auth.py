"""Auth and tenant onboarding schemas."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=200)
    tenant_name: str = Field(min_length=2, max_length=200)
    default_country: str = Field(default="IN", max_length=10)
    default_timezone: str = Field(default="Asia/Kolkata", max_length=64)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    tenant_id: str
    role: str
    auth_provider: str = "local_jwt"


class SessionSyncRequest(BaseModel):
    refresh_token: Optional[str] = None


class BootstrapWorkspaceRequest(BaseModel):
    tenant_name: str = Field(min_length=2, max_length=200)
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    default_country: str = Field(default="IN", max_length=10)
    default_timezone: str = Field(default="Asia/Kolkata", max_length=64)
    refresh_token: Optional[str] = None


class AddTenantMemberRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=200)
    role: str = Field(pattern="^(owner|manager|human_sdr|viewer)$")


class CompanyProfileUpsert(BaseModel):
    company_name: str = Field(min_length=2, max_length=200)
    website: Optional[str] = None
    industry: Optional[str] = None
    description: Optional[str] = None
    products_services: List[Dict[str, Any]] = Field(default_factory=list)
    pricing_notes: Optional[str] = None
    ideal_customer_summary: Optional[str] = None
    value_propositions: List[str] = Field(default_factory=list)
    differentiators: List[str] = Field(default_factory=list)
    approved_offers: List[str] = Field(default_factory=list)
    prohibited_claims: List[str] = Field(default_factory=list)
    brand_voice: Optional[str] = None
    supported_languages: List[str] = Field(default_factory=lambda: ["English"])
    meeting_preferences: Dict[str, Any] = Field(default_factory=dict)
