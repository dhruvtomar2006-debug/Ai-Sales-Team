"""First Internal Business Activation: Web Development Service Config, Hyderabad Campaign Preset & Verifiable Website Gap Audit."""

from datetime import datetime, timezone
import re
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from app.control.approval_gate import create_approval_request
from app.control.company_brain import ingest_knowledge_document
from app.control.monitoring import write_audit_log
from app.models import ApprovalRequest, Campaign, Company, CompanyProfile
from app.services.enrichment import check_robots_allowed, validate_public_http_url

_YEAR_RE = re.compile(r"(?:©|copyright)\s*(20\d{2})", re.IGNORECASE)

DEFAULT_WEBDEV_SERVICE_CATALOG: Dict[str, Any] = {
    "service_focus": "Website Development, Redesign, Mobile UX, Lead-Gen Forms & Business Automation",
    "target_geography": {
        "primary_city": "Hyderabad",
        "expansion_cities": ["Bengaluru", "Mumbai", "Pune", "Chennai", "Delhi NCR"],
        "country": "IN",
    },
    "packages": [
        {
            "name": "Business Starter Website",
            "target_problem": "No existing website or placeholder page",
            "scope_items": ["Responsive multi-page site", "Mobile optimization", "WhatsApp + Lead Inquiry Form"],
            "pricing_notes": "",
            "delivery_timeline": "",
        },
        {
            "name": "Website Redesign & Mobile Conversion Upgrade",
            "target_problem": "Outdated layout, non-HTTPS, missing mobile viewport, or low inquiry conversion",
            "scope_items": ["Modern responsive redesign", "HTTPS & SEO metadata", "Fast lead capture CTA flows"],
            "pricing_notes": "",
            "delivery_timeline": "",
        },
        {
            "name": "Lead-Generation & Workflow Automation System",
            "target_problem": "Manual inquiry handling without CRM or automated follow-ups",
            "scope_items": ["Custom web portal", "Lead capture forms", "Automated WhatsApp/Email CRM handoff"],
            "pricing_notes": "",
            "delivery_timeline": "",
        },
    ],
    "technologies": [
        "Next.js / React",
        "TypeScript & Tailwind CSS",
        "FastAPI / Node.js",
        "Responsive Mobile-First UI & SEO Metadata",
        "WhatsApp & CRM Form Automation",
    ],
    "support_maintenance_plans": [
        {
            "name": "Monthly Care & Maintenance Plan",
            "scope_items": ["Security & SSL monitoring", "Content & banner updates", "Backup & uptime checks"],
            "pricing_notes": "",
        }
    ],
    "portfolio_samples": [],
    "testimonials": [],
    "delivery_guarantees_note": "No fixed timeline or outcome guarantee until scope discovery call is completed.",
}

DEFAULT_HYDERABAD_CAMPAIGN_SPEC: Dict[str, Any] = {
    "name": "Hyderabad Businesses — Website Redesign & Automation",
    "product": "Website Development, Redesign & Lead Automation Services",
    "business_description": "Custom websites, mobile UX upgrades, lead-capture forms, and inquiry automation for local Indian businesses.",
    "industry": "Local Services, Clinics, Real Estate, Education, Hospitality & SMEs",
    "audience": "Businesses with no website, outdated HTTP sites, poor mobile layouts, or missing lead-capture CTAs",
    "country": "IN",
    "geography_sequence": ["Hyderabad", "Bengaluru", "Mumbai", "Pune", "Chennai", "Delhi NCR"],
    "roles": ["Founder", "Managing Director", "Business Owner", "Partner"],
    "lead_count": 25,
    "sources": ["csv_import", "google_places"],
    "min_score": 50.0,
    "channels": ["email"],
    "follow_up_intervals_days": [3, 7, 14],
    "daily_limit": 20,
    "budget_usd": 5.0,
    "objective": "book_discovery_meetings",
    "approval_mode": "draft_and_approve",
}


def _compute_unfilled_fields(catalog: Dict[str, Any], profile: Optional[CompanyProfile]) -> List[str]:
    missing: List[str] = []
    packages = catalog.get("packages") or []
    if not any(str(p.get("pricing_notes") or "").strip() for p in packages if isinstance(p, dict)) and not (
        profile and str(profile.pricing_notes or "").strip()
    ):
        missing.append("pricing_notes (owner must fill verified package pricing before quoting prospects)")
    if not any(str(p.get("delivery_timeline") or "").strip() for p in packages if isinstance(p, dict)):
        missing.append("delivery_timeline (owner must fill realistic delivery timelines; never auto-invented)")
    if not (catalog.get("portfolio_samples") or []):
        missing.append("portfolio_samples (owner must add verified work sample URLs before citing past work)")
    return missing


def get_webdev_service_config(db: Session, tenant_id: str) -> Dict[str, Any]:
    """Return the editable website development service configuration without inventing pricing or portfolio."""
    profile = db.query(CompanyProfile).filter(CompanyProfile.tenant_id == tenant_id).first()
    prefs = (profile.meeting_preferences or {}) if profile else {}
    catalog = prefs.get("webdev_service_catalog")
    if not isinstance(catalog, dict):
        catalog = {**DEFAULT_WEBDEV_SERVICE_CATALOG}

    return {
        "configured": profile is not None and isinstance(prefs.get("webdev_service_catalog"), dict),
        "company_name": profile.company_name if profile else "",
        "website": profile.website if profile else "",
        "pricing_notes": profile.pricing_notes if profile else "",
        "brand_voice": profile.brand_voice if profile else "Helpful, consultative, evidence-based (no hype)",
        "prohibited_claims": profile.prohibited_claims if profile else [
            "guaranteed #1 Google ranking",
            "guaranteed 10x ROI",
            "unapproved discount",
        ],
        "catalog": catalog,
        "unfilled_owner_fields": _compute_unfilled_fields(catalog, profile),
    }


def save_webdev_service_config(
    db: Session,
    tenant_id: str,
    payload: Dict[str, Any],
    actor_user_id: str,
) -> Dict[str, Any]:
    """Persist editable website development business settings inside CompanyProfile cleanly."""
    profile = db.query(CompanyProfile).filter(CompanyProfile.tenant_id == tenant_id).first()
    company_name = str(payload.get("company_name") or (profile.company_name if profile else "My Web Development Studio")).strip()
    catalog = {
        **DEFAULT_WEBDEV_SERVICE_CATALOG,
        **{k: v for k, v in (payload.get("catalog") or {}).items() if v is not None},
    }
    packages = catalog.get("packages") or []

    if profile is None:
        profile = CompanyProfile(
            tenant_id=tenant_id,
            company_name=company_name,
            website=payload.get("website") or None,
            industry="Website Development & Business Automation",
            description=str(catalog.get("service_focus") or DEFAULT_WEBDEV_SERVICE_CATALOG["service_focus"]),
            products_services=[
                {"name": str(p.get("name") or ""), "description": str(p.get("target_problem") or "")}
                for p in packages
                if isinstance(p, dict)
            ],
            pricing_notes=payload.get("pricing_notes") or None,
            ideal_customer_summary="Local and SMB businesses in Hyderabad and major Indian cities needing modern websites, mobile fixes, or lead automation.",
            value_propositions=[
                "Verifiable website & mobile conversion gap review",
                "Lead-generation forms and WhatsApp inquiry integration",
            ],
            differentiators=["Consultative audit before pitching"],
            approved_offers=["Free 15-minute website gap walkthrough call"],
            prohibited_claims=payload.get("prohibited_claims") or [
                "guaranteed #1 Google ranking",
                "guaranteed 10x ROI",
                "unapproved discount",
            ],
            brand_voice=payload.get("brand_voice") or "Consultative, honest, concise",
            supported_languages=["English", "Hindi", "Hinglish"],
            meeting_preferences={"webdev_service_catalog": catalog},
        )
        db.add(profile)
    else:
        profile.company_name = company_name
        if "website" in payload:
            profile.website = payload.get("website") or None
        if "pricing_notes" in payload:
            profile.pricing_notes = payload.get("pricing_notes") or None
        if "brand_voice" in payload and payload["brand_voice"]:
            profile.brand_voice = payload["brand_voice"]
        if "prohibited_claims" in payload and payload["prohibited_claims"] is not None:
            profile.prohibited_claims = payload["prohibited_claims"]
        if packages:
            profile.products_services = [
                {"name": str(p.get("name") or ""), "description": str(p.get("target_problem") or "")}
                for p in packages
                if isinstance(p, dict)
            ]
        prefs = dict(profile.meeting_preferences or {})
        prefs["webdev_service_catalog"] = catalog
        profile.meeting_preferences = prefs

    db.commit()
    db.refresh(profile)
    write_audit_log(
        db, tenant_id, "user", actor_user_id, "webdev_service_config_updated",
        "company_profile", profile.id, {"company_name": profile.company_name},
    )
    return get_webdev_service_config(db, tenant_id)


def activate_webdev_business_setup(
    db: Session,
    tenant_id: str,
    actor_user_id: str,
    company_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Initialize editable web-dev service config, Company Brain capabilities doc, and Hyderabad draft campaign."""
    existing = get_webdev_service_config(db, tenant_id)
    effective_name = (company_name or existing.get("company_name") or "My Web Development Studio").strip()
    saved_cfg = save_webdev_service_config(
        db=db,
        tenant_id=tenant_id,
        payload={
            "company_name": effective_name,
            "website": existing.get("website"),
            "pricing_notes": existing.get("pricing_notes"),
            "brand_voice": existing.get("brand_voice"),
            "prohibited_claims": existing.get("prohibited_claims"),
            "catalog": existing.get("catalog") or DEFAULT_WEBDEV_SERVICE_CATALOG,
        },
        actor_user_id=actor_user_id,
    )

    brain_text = (
        f"{effective_name} — Website Development & Automation Capabilities Brief\n"
        f"Services offered: New business websites, website redesigns, mobile-responsive UX fixes, "
        f"lead-generation contact/WhatsApp forms, and inquiry automation.\n"
        f"Target geography: Initial launch in Hyderabad, expanding to Bengaluru, Mumbai, Pune, Chennai, and Delhi NCR.\n"
        f"Verified offer: Free 15-minute website gap walkthrough call.\n"
        f"Strict commercial guardrail: Never quote unapproved pricing, never invent portfolio projects or testimonials, "
        f"and never promise fixed timelines or SEO ranking guarantees before owner scope sign-off."
    ).encode("utf-8")

    brain_doc = ingest_knowledge_document(
        db=db,
        tenant_id=tenant_id,
        title="Web Development Capabilities & Outreach Guardrails",
        category="service_catalog",
        file_name="webdev_capabilities_brief.txt",
        raw_bytes=brain_text,
        uploaded_by_user_id=actor_user_id,
    )

    campaign = (
        db.query(Campaign)
        .filter(Campaign.tenant_id == tenant_id, Campaign.name == DEFAULT_HYDERABAD_CAMPAIGN_SPEC["name"])
        .first()
    )
    created_campaign = False
    launch_approval_id = None
    if campaign is None:
        campaign = Campaign(
            tenant_id=tenant_id,
            name=DEFAULT_HYDERABAD_CAMPAIGN_SPEC["name"],
            instruction_text=(
                "Find local businesses in Hyderabad (expanding across India) needing a new website, redesign, "
                "mobile improvements, lead-generation forms, or business automation. Score gaps using verifiable evidence "
                "and hold all outreach drafts for human approval."
            ),
            status="draft",
            operating_mode="draft_and_approve",
            target_lead_count=DEFAULT_HYDERABAD_CAMPAIGN_SPEC["lead_count"],
            budget_limit_usd=DEFAULT_HYDERABAD_CAMPAIGN_SPEC["budget_usd"],
            channels=DEFAULT_HYDERABAD_CAMPAIGN_SPEC["channels"],
            plan_json=DEFAULT_HYDERABAD_CAMPAIGN_SPEC,
            created_by_user_id=actor_user_id,
        )
        db.add(campaign)
        db.commit()
        db.refresh(campaign)
        created_campaign = True
        launch_req = create_approval_request(
            db=db,
            tenant_id=tenant_id,
            action_type="launch_campaign",
            resource_type="campaign",
            resource_id=campaign.id,
            summary=f"Approve launch of campaign '{campaign.name}' ({campaign.target_lead_count} leads, email)",
            payload={"campaign_id": campaign.id, "channels": campaign.channels, "operating_mode": campaign.operating_mode},
        )
        launch_approval_id = launch_req.id
        write_audit_log(
            db, tenant_id, "user", actor_user_id, "webdev_hyderabad_campaign_created",
            "campaign", campaign.id, {"status": "draft", "approval_request_id": launch_approval_id},
        )
    else:
        existing_req = (
            db.query(ApprovalRequest)
            .filter(
                ApprovalRequest.tenant_id == tenant_id,
                ApprovalRequest.action_type == "launch_campaign",
                ApprovalRequest.resource_id == campaign.id,
            )
            .order_by(ApprovalRequest.created_at.desc())
            .first()
        )
        launch_approval_id = existing_req.id if existing_req else None

    return {
        "service_config": saved_cfg,
        "brain_document": {"id": brain_doc.id, "title": brain_doc.title, "chunk_count": brain_doc.chunk_count},
        "campaign": {
            "id": campaign.id,
            "name": campaign.name,
            "status": campaign.status,
            "operating_mode": campaign.operating_mode,
            "approval_request_id": launch_approval_id,
            "created_new": created_campaign,
        },
    }


def inspect_html_website_gaps(target_url: Optional[str], raw_html: Optional[str]) -> Dict[str, Any]:
    """Deterministically extract verifiable website/mobile/lead-form/CTA gaps from URL & HTML evidence."""
    gaps: List[str] = []
    evidence: Dict[str, Any] = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "url": target_url,
    }

    if not target_url:
        gaps.append("no_website_listed")
        evidence["has_website"] = False
        return {"has_gaps": True, "gap_count": len(gaps), "gaps": gaps, "evidence": evidence}

    evidence["has_website"] = True
    parsed = urlparse(target_url)
    is_https = parsed.scheme.lower() == "https"
    evidence["uses_https"] = is_https
    if not is_https:
        gaps.append("not_using_https")

    if raw_html is None:
        gaps.append("website_html_unavailable_for_inspection")
        return {"has_gaps": True, "gap_count": len(gaps), "gaps": gaps, "evidence": evidence}

    lower = raw_html.lower()
    has_viewport = ('name="viewport"' in lower) or ("name='viewport'" in lower)
    has_meta_desc = ('name="description"' in lower) or ("name='description'" in lower)
    has_lead_form = ("<form" in lower) or ("contact" in lower and ("inquiry" in lower or "book" in lower or "quote" in lower))
    has_whatsapp_cta = ("wa.me/" in lower) or ("api.whatsapp.com" in lower) or ("whatsapp" in lower)

    evidence.update({
        "has_mobile_viewport": has_viewport,
        "has_meta_description": has_meta_desc,
        "has_lead_capture_or_form": has_lead_form,
        "has_whatsapp_cta": has_whatsapp_cta,
    })

    if not has_viewport:
        gaps.append("missing_mobile_viewport")
    if not has_meta_desc:
        gaps.append("missing_meta_description")
    if not has_lead_form:
        gaps.append("missing_lead_generation_form")
    if not has_whatsapp_cta:
        gaps.append("missing_whatsapp_quick_cta")

    years = [int(y) for y in _YEAR_RE.findall(raw_html)]
    if years and max(years) < 2025:
        evidence["latest_copyright_year"] = max(years)
        gaps.append(f"outdated_footer_year_{max(years)}")

    return {"has_gaps": len(gaps) > 0, "gap_count": len(gaps), "gaps": gaps, "evidence": evidence}


def audit_company_website_gaps(
    db: Session,
    tenant_id: str,
    company_id: str,
    use_mock: bool = True,
    robots_txt_override: Optional[str] = None,
    html_fetcher: Optional[Callable[[str], str]] = None,
    actor_user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Run robots.txt & SSRF-safe verifiable website gap inspection for web-dev qualification."""
    company = db.query(Company).filter(Company.id == company_id, Company.tenant_id == tenant_id).first()
    if company is None:
        raise LookupError(f"Company '{company_id}' not found.")

    raw_url = company.website or (f"https://{company.domain}" if company.domain else None)
    if not raw_url:
        res = inspect_html_website_gaps(None, None)
    else:
        safe_url = validate_public_http_url(raw_url)
        if use_mock and html_fetcher is None:
            mock_html = (
                f"<html><head><title>{company.name}</title></head>"
                f"<body><h1>{company.name}</h1><p>Welcome to {company.name}.</p>"
                f"<footer>Copyright 2022 {company.name}</footer></body></html>"
            )
            res = inspect_html_website_gaps(safe_url, mock_html)
            res["evidence"]["is_mock"] = True
        else:
            if not check_robots_allowed(safe_url, robots_txt_text=robots_txt_override):
                raise PermissionError(f"robots.txt prohibits automated inspection for {safe_url}")
            html = html_fetcher(safe_url) if html_fetcher else httpx.get(safe_url, timeout=10.0, follow_redirects=False).text
            res = inspect_html_website_gaps(safe_url, html)
            res["evidence"]["is_mock"] = False

    ev = dict(company.evidence_json or {})
    ev["website_gap_audit"] = res
    company.evidence_json = ev
    if res["gaps"] and not company.description:
        company.description = f"Observed website gaps: {', '.join(res['gaps'])}"
    db.commit()
    write_audit_log(
        db, tenant_id, "user" if actor_user_id else "agent", actor_user_id or "company_enrichment",
        "company_website_gaps_audited", "company", company.id, {"gap_count": res["gap_count"], "is_mock": res["evidence"].get("is_mock", use_mock)},
    )
    return {"company_id": company.id, "company_name": company.name, **res}
