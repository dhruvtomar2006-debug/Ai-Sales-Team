"""Schemas for Web Development Business Service Catalog & Verifiable Gap Audit."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class WebDevServiceConfigUpdate(BaseModel):
    company_name: str = Field(min_length=2, max_length=200)
    website: Optional[str] = Field(default=None, max_length=500)
    pricing_notes: Optional[str] = Field(default=None, max_length=3000)
    brand_voice: Optional[str] = Field(default=None, max_length=500)
    prohibited_claims: Optional[List[str]] = None
    catalog: Dict[str, Any] = Field(default_factory=dict)


class WebDevPresetActivateRequest(BaseModel):
    company_name: Optional[str] = Field(default=None, max_length=200)


class WebsiteGapAuditRequest(BaseModel):
    use_mock: bool = True
