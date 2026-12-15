"""Schemas for Phase 10+ (WhatsApp/SMS, Plans, Branding) and Phase 9 Pilot KPIs."""

from typing import Optional

from pydantic import BaseModel, Field


class MessagingSendRequest(BaseModel):
    contact_id: str
    channel: str = Field(pattern="^(whatsapp|sms)$")
    template_name: str = Field(min_length=2, max_length=150)
    body_text: str = Field(min_length=2, max_length=1600)
    dlt_template_id: Optional[str] = Field(default=None, max_length=100)
    dlt_sender_id: Optional[str] = Field(default=None, max_length=20)
    country_code: str = Field(default="IN", max_length=10)
    use_mock: bool = True


class TenantPlanUpdateRequest(BaseModel):
    plan_key: str = Field(pattern="^(free|starter_pilot|growth)$")
    confirm_paid_upgrade: bool = False


class TenantBrandingUpdateRequest(BaseModel):
    brand_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    primary_color: Optional[str] = Field(default=None, pattern="^#[0-9a-fA-F]{6}$")
    support_email: Optional[str] = Field(default=None, max_length=200)
    custom_domain: Optional[str] = Field(default=None, max_length=200)
    white_label_enabled: Optional[bool] = None
