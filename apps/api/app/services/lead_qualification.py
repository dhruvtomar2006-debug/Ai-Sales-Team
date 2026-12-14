"""Lead qualification and transparent evidence-based ICP scoring service (Agent #13)."""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.control.company_brain import retrieve_company_knowledge
from app.control.monitoring import emit_outbox_event
from app.models import Company, CompanyProfile, Contact, Lead, LeadContact, LeadEvent

_SENIOR_TITLES = ("founder", "co-founder", "ceo", "cto", "coo", "vp", "director", "head", "owner", "partner")


@dataclass(frozen=True)
class QualificationResult:
    lead_id: str
    score: float
    qualified: bool
    status: str
    breakdown: Dict[str, Any]


def score_and_qualify_lead(
    db: Session,
    tenant_id: str,
    lead_id: str,
    min_score: float = 50.0,
    target_industries: Optional[List[str]] = None,
    target_roles: Optional[List[str]] = None,
    target_countries: Optional[List[str]] = None,
) -> QualificationResult:
    """Evaluate a lead deterministically against Company Brain & ICP rubric (0 points for unknown fields)."""
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.tenant_id == tenant_id).first()
    if lead is None:
        raise LookupError(f"Lead '{lead_id}' not found.")

    company = (
        db.query(Company).filter(Company.id == lead.company_id, Company.tenant_id == tenant_id).first()
        if lead.company_id
        else None
    )
    link = (
        db.query(LeadContact)
        .filter(LeadContact.tenant_id == tenant_id, LeadContact.lead_id == lead.id)
        .order_by(LeadContact.is_primary.desc())
        .first()
    )
    contact = (
        db.query(Contact).filter(Contact.id == link.contact_id, Contact.tenant_id == tenant_id).first()
        if link
        else None
    )
    profile = db.query(CompanyProfile).filter(CompanyProfile.tenant_id == tenant_id).first()

    # 1. ICP match (30 pts): country + website/domain + size evidence
    icp_pts = 0.0
    icp_evidence: List[str] = []
    allowed_countries = {c.upper() for c in (target_countries or []) if c}
    if company and company.country:
        if not allowed_countries or company.country.upper() in allowed_countries:
            icp_pts += 12.0
            icp_evidence.append(f"Country verified: {company.country}")
    if company and company.domain:
        icp_pts += 10.0
        icp_evidence.append(f"Canonical domain verified: {company.domain}")
    if company and company.employee_count_evidence:
        icp_pts += 8.0
        icp_evidence.append(f"Size evidence present: {company.employee_count_evidence}")

    # 2. Industry relevance (20 pts)
    industry_pts = 0.0
    industry_evidence: List[str] = []
    if company and company.industry:
        norm_ind = company.industry.strip().lower()
        target_inds = [i.strip().lower() for i in (target_industries or []) if i.strip()]
        if not target_inds and profile and profile.industry:
            target_inds = [profile.industry.strip().lower()]
        if not target_inds or any(ti in norm_ind or norm_ind in ti for ti in target_inds):
            industry_pts = 20.0
            industry_evidence.append(f"Industry match: {company.industry}")
        else:
            industry_pts = 8.0
            industry_evidence.append(f"Industry recorded (partial match): {company.industry}")

    # 3. Business need evidence (20 pts): company description + Company Brain overlap
    need_pts = 0.0
    need_evidence: List[str] = []
    if company and company.description:
        need_pts += 10.0
        need_evidence.append("Company business description recorded.")
        brain_hits = retrieve_company_knowledge(db, tenant_id, company.description, limit=2)
        if brain_hits:
            need_pts += 10.0
            need_evidence.extend(str(h["source_reference"]) for h in brain_hits)
        elif profile and profile.ideal_customer_summary:
            need_pts += 6.0
            need_evidence.append("Matched against CompanyProfile ICP summary.")

    # 4. Decision-maker relevance (15 pts): 0 points if title unknown
    dm_pts = 0.0
    dm_evidence: List[str] = []
    if contact and contact.title:
        lower_title = contact.title.strip().lower()
        explicit_roles = [r.strip().lower() for r in (target_roles or []) if r.strip()]
        if explicit_roles and any(role in lower_title for role in explicit_roles):
            dm_pts = 15.0
            dm_evidence.append(f"Target role match: {contact.title}")
        elif any(st in lower_title for st in _SENIOR_TITLES):
            dm_pts = 15.0
            dm_evidence.append(f"Decision-maker seniority match: {contact.title}")
        else:
            dm_pts = 6.0
            dm_evidence.append(f"Contact title recorded: {contact.title}")

    # 5. Contact/data quality (15 pts): 0 points if missing/invalid
    quality_pts = 0.0
    quality_evidence: List[str] = []
    if contact and contact.email:
        if contact.email_verification_status in {"valid", "mock_valid"}:
            quality_pts += 12.0
            quality_evidence.append(f"Email status: {contact.email_verification_status}")
        elif contact.email_verification_status == "risky":
            quality_pts += 5.0
            quality_evidence.append("Email status: risky")
        if contact.full_name:
            quality_pts += 3.0
            quality_evidence.append("Contact full name present")

    total_score = round(icp_pts + industry_pts + need_pts + dm_pts + quality_pts, 2)
    qualified = total_score >= min_score
    new_status = "Qualified" if qualified else "Rejected"

    breakdown = {
        "total_score": total_score,
        "min_score": min_score,
        "components": {
            "icp_match": {"score": icp_pts, "max": 30, "evidence": icp_evidence},
            "industry_relevance": {"score": industry_pts, "max": 20, "evidence": industry_evidence},
            "business_need_evidence": {"score": need_pts, "max": 20, "evidence": need_evidence},
            "decision_maker_relevance": {"score": dm_pts, "max": 15, "evidence": dm_evidence},
            "contact_data_quality": {"score": quality_pts, "max": 15, "evidence": quality_evidence},
        },
        "unknown_fields": [
            field
            for field, present in (
                ("company.domain", bool(company and company.domain)),
                ("company.industry", bool(company and company.industry)),
                ("company.employee_count_evidence", bool(company and company.employee_count_evidence)),
                ("contact.title", bool(contact and contact.title)),
                ("contact.email", bool(contact and contact.email)),
            )
            if not present
        ],
    }

    lead.qualification_score = total_score
    lead.score_breakdown = breakdown
    lead.status = new_status

    db.add(
        LeadEvent(
            tenant_id=tenant_id,
            lead_id=lead.id,
            event_type="lead.qualified" if qualified else "lead.rejected",
            actor_type="agent",
            actor_id="lead_qualification_scoring",
            summary=f"Scored lead {total_score}/100 -> {new_status}",
            metadata_json={"score": total_score, "qualified": qualified},
        )
    )
    db.commit()
    db.refresh(lead)

    emit_outbox_event(
        db,
        tenant_id,
        "lead.qualified" if qualified else "lead.rejected",
        "lead",
        lead.id,
        {"score": total_score, "status": new_status},
    )
    return QualificationResult(
        lead_id=lead.id,
        score=total_score,
        qualified=qualified,
        status=new_status,
        breakdown=breakdown,
    )
