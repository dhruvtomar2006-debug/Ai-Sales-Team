"""Central AI Sales Director: NL command parsing, deterministic Plan Validator & daily briefing."""

import re
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.control.budget_governor import check_budget_allowance
from app.control.compliance_guard import get_active_kill_switches
from app.models import ApprovalRequest, Campaign, CompanyProfile, Deal, Lead, TenantSetting


def validate_director_plan(plan: Dict[str, Any], db: Session, tenant_id: str) -> Dict[str, Any]:
    """Deterministically validate a Director JSON plan against limits, budget, compliance & kill switches."""
    errors: List[str] = []
    warnings: List[str] = []
    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == tenant_id).first()

    # 1. Kill switch checks
    params = plan.get("parsed_parameters") or {}
    channels = params.get("channels") or []
    active_switches = get_active_kill_switches(db, tenant_id)
    if (settings and settings.global_kill_switch) or active_switches:
        errors.append("Kill switch is active; campaign execution and task creation are blocked.")
    for ch in channels:
        ch_switches = get_active_kill_switches(db, tenant_id, channel=ch)
        if ch_switches:
            errors.append(f"Channel '{ch}' kill switch is active.")

    # 2. Budget validation
    budget = check_budget_allowance(db, tenant_id)
    if not budget.allowed:
        errors.append(f"Budget cap reached: {budget.reason}")

    # 3. Campaign-specific validation
    if plan.get("intent") == "campaign_plan":
        missing = plan.get("missing_information") or []
        if missing:
            errors.append("Essential campaign details are missing: " + "; ".join(missing))

        lead_count = params.get("required_lead_count")
        if lead_count is not None and (not isinstance(lead_count, int) or lead_count < 1 or lead_count > 5000):
            errors.append("required_lead_count must be between 1 and 5000.")

        allowed_channels = {"email", "whatsapp", "sms", "voice", "linkedin"}
        for ch in channels:
            if ch not in allowed_channels:
                errors.append(f"Unsupported channel '{ch}'.")
            elif ch == "linkedin":
                warnings.append("LinkedIn outreach is DISABLED-BY-POLICY (drafts for manual sending only).")

    requires_approval = True
    if plan.get("intent") in {"query_approvals", "control_action", "sales_report", "conversion_diagnosis"}:
        requires_approval = False
    elif settings and settings.operating_mode == "restricted_autonomous":
        requires_approval = bool(params.get("requires_human_approval", True))

    return {
        "valid": len(errors) == 0,
        "can_create_tasks": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "requires_approval": requires_approval,
        "director_has_direct_send_tools": False,
    }


def _extract_industry(lower: str) -> Optional[str]:
    industries = [
        ("ai automation", "AI Automation"),
        ("saas", "SaaS"),
        ("real estate", "Real Estate"),
        ("podcast production", "Podcast Production"),
        ("fintech", "Fintech"),
        ("healthcare", "Healthcare"),
        ("e-commerce", "E-commerce"),
        ("ecommerce", "E-commerce"),
        ("dental", "Dental Clinics"),
        ("legal", "Legal Services"),
        ("logistics", "Logistics"),
        ("edtech", "EdTech"),
        ("marketing", "Marketing Agencies"),
    ]
    for needle, label in industries:
        if needle in lower:
            return label
    return None


def _extract_company_type(lower: str) -> Optional[str]:
    types = [
        ("startups", "startups"),
        ("startup", "startups"),
        ("agencies", "agencies"),
        ("agency", "agencies"),
        ("production companies", "production companies"),
        ("clinics", "clinics"),
        ("enterprises", "enterprises"),
        ("smbs", "SMBs"),
        ("companies", "B2B companies"),
    ]
    for needle, label in types:
        if needle in lower:
            return label
    return None


def _extract_geography(lower: str) -> Optional[str]:
    geos = [
        ("united states", "United States"),
        ("usa", "USA"),
        ("united kingdom", "United Kingdom"),
        ("uk", "UK"),
        ("india", "India"),
        ("dubai", "Dubai"),
        ("uae", "UAE"),
        ("london", "London"),
        ("bengaluru", "Bengaluru"),
        ("mumbai", "Mumbai"),
        ("delhi", "Delhi"),
        ("austin", "Austin"),
        ("new york", "New York"),
        ("singapore", "Singapore"),
        ("canada", "Canada"),
        ("australia", "Australia"),
        ("germany", "Germany"),
    ]
    for needle, label in geos:
        if re.search(rf"\b{re.escape(needle)}\b", lower):
            return label
    return None


def parse_director_command(
    command: str,
    db: Session,
    tenant_id: str,
    profile_override: Optional[CompanyProfile] = None,
) -> Dict[str, Any]:
    """Convert natural-language instruction into a validated structured campaign/operational plan."""
    text = command.strip()
    lower = text.lower()

    profile = profile_override or db.query(CompanyProfile).filter(CompanyProfile.tenant_id == tenant_id).first()
    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == tenant_id).first()

    # 1. Voice / campaign emergency pause or stop control intents
    if any(kw in lower for kw in ["pause all outbound calls", "stop voice calling", "stop calling", "pause all voice calls", "pause outbound calls"]):
        plan: Dict[str, Any] = {
            "intent": "control_action",
            "action": "pause_voice_calling",
            "requires_approval": False,
            "missing_information": [],
            "department_assignments": [
                {
                    "department": "sales_calling",
                    "manager": "sales_calling_manager",
                    "agents": ["outbound_voice_sdr", "follow_up_calling"],
                }
            ],
            "preview_summary": "Pause all outbound voice calling across active campaigns.",
        }
        plan["validation"] = validate_director_plan(plan, db, tenant_id)
        return plan

    if any(kw in lower for kw in ["stop campaign", "stop a campaign", "pause campaign", "pause all campaigns", "halt campaign"]):
        plan = {
            "intent": "control_action",
            "action": "pause_or_stop_campaign",
            "requires_approval": False,
            "missing_information": [],
            "department_assignments": [
                {"department": "outreach", "manager": "outreach_manager", "agents": ["outreach_compliance", "email_follow_up"]},
                {"department": "sales_calling", "manager": "sales_calling_manager", "agents": ["outbound_voice_sdr"]},
            ],
            "preview_summary": "Pause or stop targeted campaign and cancel queued outreach tasks.",
        }
        plan["validation"] = validate_director_plan(plan, db, tenant_id)
        return plan

    if "pending approval" in lower or "approvals" in lower and ("show" in lower or "how many" in lower or "list" in lower):
        pending = (
            db.query(ApprovalRequest)
            .filter(ApprovalRequest.tenant_id == tenant_id, ApprovalRequest.status == "pending")
            .count()
        )
        plan = {
            "intent": "query_approvals",
            "pending_count": pending,
            "requires_approval": False,
            "missing_information": [],
            "department_assignments": [],
            "preview_summary": f"You currently have {pending} pending approval request(s).",
        }
        plan["validation"] = validate_director_plan(plan, db, tenant_id)
        return plan

    if any(kw in lower for kw in ["today's sales report", "daily report", "today's sales performance", "sales performance", "daily performance"]):
        plan = {
            "intent": "sales_report",
            "action": "generate_daily_report",
            "requires_approval": False,
            "missing_information": [],
            "department_assignments": [
                {"department": "crm_operations", "manager": "crm_operations_manager", "agents": ["sales_reporting", "revenue_intelligence"]}
            ],
            "preview_summary": "Generate daily sales report separating verified actual results from MOCK simulation counts.",
        }
        plan["validation"] = validate_director_plan(plan, db, tenant_id)
        return plan

    if any(kw in lower for kw in ["not converting", "why positive replies", "conversion bottleneck", "underperforming"]):
        plan = {
            "intent": "conversion_diagnosis",
            "action": "analyze_reply_to_meeting_conversion",
            "requires_approval": False,
            "missing_information": [],
            "department_assignments": [
                {"department": "outreach", "manager": "outreach_manager", "agents": ["outreach_optimization", "conversation_management"]},
                {"department": "crm_operations", "manager": "crm_operations_manager", "agents": ["sales_reporting", "revenue_intelligence"]},
            ],
            "preview_summary": "Audit actual campaign reply-to-meeting conversion ratios and highlight messaging or booking friction.",
        }
        plan["validation"] = validate_director_plan(plan, db, tenant_id)
        return plan

    if any(kw in lower for kw in ["follow up with interested", "follow-up with interested", "have not booked", "haven't booked"]):
        plan = {
            "intent": "follow_up_action",
            "action": "follow_up_interested_unbooked",
            "parsed_parameters": {"channels": ["email"], "target_stage": "Interested", "requires_human_approval": True},
            "requires_approval": True,
            "missing_information": [],
            "department_assignments": [
                {"department": "outreach", "manager": "outreach_manager", "agents": ["email_follow_up", "sales_copywriting", "outreach_compliance"]},
                {"department": "sales_calling", "manager": "sales_calling_manager", "agents": ["appointment_booking"]},
            ],
            "preview_summary": "Identify Interested leads without booked meetings and prepare compliant follow-up drafts for approval.",
        }
        plan["validation"] = validate_director_plan(plan, db, tenant_id)
        return plan

    # 2. Campaign planning intent
    count_match = re.search(r"\b(\d{1,4})\b", text)
    lead_count = int(count_match.group(1)) if count_match else None

    geo = _extract_geography(lower)
    industry = _extract_industry(lower)
    company_type = _extract_company_type(lower)

    size_match = re.search(r"\b(\d{1,4}\s*-\s*\d{1,4}\s*employees|seed|series\s*[abc]|smb|mid-market|enterprise)\b", lower)
    company_size = size_match.group(1) if size_match else None

    role_keywords = [
        "founders", "founder", "ceos", "ceo", "ctos", "cto", "coos", "coo",
        "vp sales", "head of marketing", "head of sales", "owners", "owner", "directors", "director",
    ]
    titles: List[str] = []
    for r in role_keywords:
        if re.search(rf"\b{re.escape(r)}\b", lower):
            formatted = r.upper() if r in {"ceo", "ceos", "cto", "ctos", "coo", "coos"} else r.title()
            if formatted not in titles:
                titles.append(formatted)

    channels: List[str] = []
    if "email" in lower:
        channels.append("email")
    if "whatsapp" in lower:
        channels.append("whatsapp")
    if "call" in lower or "voice" in lower:
        channels.append("voice")
    if "linkedin" in lower:
        channels.append("linkedin")
    if not channels:
        channels = ["email"]

    sources: List[str] = []
    if "apollo" in lower:
        sources.append("apollo")
    if "google maps" in lower or "google places" in lower or "local business" in lower:
        sources.append("google_places")
    if "csv" in lower:
        sources.append("csv_import")
    if not sources:
        sources = ["csv_import", "apollo"]

    wait_for_approval = (
        "wait for my approval" in lower
        or "do not send until i approve" in lower
        or "until i approve" in lower
        or (settings.operating_mode if settings else "draft_and_approve") != "restricted_autonomous"
    )

    missing: List[str] = []
    if not profile or not profile.products_services:
        missing.append("Company Brain / product & service offering (complete Company Onboarding first)")
    if lead_count is None:
        missing.append("Target lead count (e.g., 50 or 100)")
    if geo is None:
        missing.append("Geographic market (e.g., India, USA, UK, UAE)")
    if not titles:
        missing.append("Target decision-maker titles (e.g., Founders, CEOs, CTOs)")

    plan = {
        "intent": "campaign_plan",
        "parsed_parameters": {
            "product_or_service": (profile.products_services[0].get("name") if profile and profile.products_services else None),
            "industry": industry,
            "company_type": company_type,
            "geography": geo,
            "company_size": company_size,
            "decision_maker_titles": titles,
            "required_lead_count": lead_count,
            "sources": sources,
            "qualification_criteria": {"min_score": 50},
            "channels": channels,
            "follow_up_intervals_days": [3, 7, 14],
            "objective": "book_discovery_meetings",
            "operating_mode": settings.operating_mode if settings else "draft_and_approve",
            "requires_human_approval": wait_for_approval,
            "daily_budget_usd": settings.daily_budget_usd if settings else 5.0,
        },
        "missing_information": missing,
        "ready_for_campaign_creation": len(missing) == 0,
        "department_assignments": [
            {
                "department": "lead_generation",
                "manager": "lead_generation_manager",
                "agents": [
                    "market_research", "icp_builder", "lead_discovery", "company_enrichment",
                    "contact_finder", "email_verification", "duplicate_detection", "lead_qualification_scoring",
                ],
            },
            {
                "department": "outreach",
                "manager": "outreach_manager",
                "agents": ["outreach_strategy", "personalization", "sales_copywriting", "outreach_compliance", "email_outreach"],
            },
            {
                "department": "crm_operations",
                "manager": "crm_operations_manager",
                "agents": ["company_management", "contact_management", "activity_logging", "sales_reporting"],
            },
        ],
        "preview_summary": (
            "Campaign plan parsed. Please provide the missing essential details before execution."
            if missing
            else f"Ready to queue campaign for {lead_count} prospects in {geo} targeting {', '.join(titles)} (approval gated)."
        ),
    }
    plan["validation"] = validate_director_plan(plan, db, tenant_id)
    return plan


def generate_daily_sales_plan(db: Session, tenant_id: str) -> Dict[str, Any]:
    """Build a truthful start-of-day operational plan from real database state."""
    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == tenant_id).first()
    active_campaigns = db.query(Campaign).filter(Campaign.tenant_id == tenant_id, Campaign.status == "active").count()
    pending_approvals = db.query(ApprovalRequest).filter(ApprovalRequest.tenant_id == tenant_id, ApprovalRequest.status == "pending").count()
    total_leads = db.query(Lead).filter(Lead.tenant_id == tenant_id).count()
    open_deals = db.query(Deal).filter(Deal.tenant_id == tenant_id, Deal.outcome == "open").count()

    return {
        "operating_mode": settings.operating_mode if settings else "draft_and_approve",
        "global_kill_switch": settings.global_kill_switch if settings else False,
        "snapshot": {
            "active_campaigns": active_campaigns,
            "pending_approvals": pending_approvals,
            "total_leads": total_leads,
            "open_deals": open_deals,
        },
        "schedule_blocks": [
            {"window": "Morning", "focus": "Market research & permitted lead discovery", "department": "lead_generation"},
            {"window": "Late Morning", "focus": "Company enrichment, verification & scoring", "department": "lead_generation"},
            {"window": "Midday", "focus": "Outreach copy drafting & approval queue", "department": "outreach"},
            {"window": "Afternoon", "focus": "Reply classification, follow-ups & eligible calls", "department": "sales_calling"},
            {"window": "End of Day", "focus": "CRM reconciliation, audit & factual EOD report", "department": "crm_operations"},
        ],
    }
