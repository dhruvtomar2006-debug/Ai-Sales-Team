"""Central AI Sales Director: natural-language command parsing, planning & daily briefing."""

import re
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.models import ApprovalRequest, Campaign, CompanyProfile, Deal, Lead, TenantSetting


def parse_director_command(command: str, db: Session, tenant_id: str) -> Dict[str, Any]:
    """Convert natural-language instruction into a structured campaign/operational plan."""
    text = command.strip()
    lower = text.lower()

    profile = db.query(CompanyProfile).filter(CompanyProfile.tenant_id == tenant_id).first()
    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == tenant_id).first()

    # Check control commands first
    if any(kw in lower for kw in ["pause all outbound calls", "stop voice calling", "stop calling"]):
        return {
            "intent": "control_action",
            "action": "pause_voice_calling",
            "requires_approval": False,
            "missing_information": [],
            "department_assignments": [{"department": "sales_calling", "agents": ["outbound_voice_sdr", "follow_up_calling"]}],
            "preview_summary": "Pause all outbound voice calling across active campaigns.",
        }

    if "pending approval" in lower:
        pending = (
            db.query(ApprovalRequest)
            .filter(ApprovalRequest.tenant_id == tenant_id, ApprovalRequest.status == "pending")
            .count()
        )
        return {
            "intent": "query_approvals",
            "pending_count": pending,
            "requires_approval": False,
            "missing_information": [],
            "department_assignments": [],
            "preview_summary": f"You currently have {pending} pending approval request(s).",
        }

    # Parse lead count
    count_match = re.search(r"\b(\d{1,4})\b", text)
    lead_count = int(count_match.group(1)) if count_match else None

    # Parse geography
    geo = None
    for candidate in ["usa", "united states", "india", "uk", "united kingdom", "uae", "dubai", "london"]:
        if candidate in lower:
            geo = candidate.upper() if candidate in {"usa", "uk", "uae"} else candidate.title()
            break

    # Parse roles
    role_keywords = ["founder", "founders", "ceo", "ceos", "cto", "ctos", "vp sales", "head of marketing", "owner"]
    titles = [r.upper() if r in {"ceo", "ceos", "cto", "ctos"} else r.title() for r in role_keywords if r in lower]

    # Parse channels
    channels: List[str] = []
    if "email" in lower:
        channels.append("email")
    if "whatsapp" in lower:
        channels.append("whatsapp")
    if "call" in lower or "voice" in lower:
        channels.append("voice")
    if not channels:
        channels = ["email"]

    # Approval requirement inferred from command or safe default
    wait_for_approval = (
        "wait for my approval" in lower
        or "do not send until i approve" in lower
        or (settings.operating_mode if settings else "draft_and_approve") != "restricted_autonomous"
    )

    # Identify missing essential campaign planning inputs
    missing: List[str] = []
    if not profile or not profile.products_services:
        missing.append("Company Brain / product & service offering (complete Company Onboarding first)")
    if lead_count is None and ("find" in lower or "research" in lower):
        missing.append("Target lead count (e.g., 50 or 100)")
    if geo is None and ("find" in lower or "research" in lower):
        missing.append("Geographic market (e.g., India, USA, UK, UAE)")
    if not titles and ("find" in lower or "target" in lower):
        missing.append("Target decision-maker titles (e.g., Founders, CEOs, CTOs)")

    return {
        "intent": "campaign_plan",
        "parsed_parameters": {
            "product_or_service": (profile.products_services[0].get("name") if profile and profile.products_services else None),
            "geography": geo,
            "decision_maker_titles": titles,
            "required_lead_count": lead_count,
            "channels": channels,
            "operating_mode": settings.operating_mode if settings else "draft_and_approve",
            "requires_human_approval": wait_for_approval,
            "daily_budget_usd": settings.daily_budget_usd if settings else 5.0,
        },
        "missing_information": missing,
        "ready_for_campaign_creation": len(missing) == 0,
        "department_assignments": [
            {"department": "lead_generation", "agents": ["market_research", "icp_builder", "lead_discovery", "company_enrichment", "contact_finder", "email_verification", "duplicate_detection", "lead_qualification_scoring"]},
            {"department": "outreach", "agents": ["outreach_strategy", "personalization", "sales_copywriting", "outreach_compliance", "email_outreach"]},
            {"department": "crm_operations", "agents": ["lead_synchronization", "company_management", "contact_management", "activity_logging", "sales_reporting"]},
        ],
        "preview_summary": (
            "Campaign plan parsed. Please provide the missing essential details before execution."
            if missing
            else f"Ready to queue campaign for {lead_count} prospects in {geo} targeting {', '.join(titles)} (approval gated)."
        ),
    }


def generate_daily_sales_plan(db: Session, tenant_id: str) -> Dict[str, Any]:
    """Build a truthful start-of-day operational plan from real database state."""
    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == tenant_id).first()
    active_campaigns = db.query(Campaign).filter(Campaign.tenant_id == tenant_id, Campaign.status == "active").count()
    pending_approvals = db.query(ApprovalRequest).filter(ApprovalRequest.tenant_id == tenant_id, ApprovalRequest.status == "pending").count()
    total_leads = db.query(Lead).filter(Lead.tenant_id == tenant_id).count()
    open_deals = db.query(Deal).filter(Deal.tenant_id == tenant_id, Deal.outcome.is_(None)).count()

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
