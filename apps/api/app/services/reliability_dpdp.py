"""Phase 8 Reliability, Operational Alerts, Dead-Letter Outbox Replay & DPDP/GDPR Data Export/Erasure."""

from datetime import datetime, timezone
import hashlib
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.control.budget_governor import check_budget_allowance
from app.control.monitoring import write_audit_log
from app.control.outbox_worker import poll_outbox_once
from app.models import (
    AgentTask,
    CallRecord,
    Campaign,
    ChannelConsent,
    Company,
    ConsentLog,
    Contact,
    Deal,
    EmailMessage,
    Lead,
    LeadContact,
    LeadEvent,
    Meeting,
    OutboxEvent,
    SalesTask,
    SuppressionEntry,
    TenantSetting,
)
from app.services.normalization import normalize_email, normalize_phone


def get_operational_alerts(db: Session, tenant_id: str) -> Dict[str, Any]:
    """Inspect real system health: dead-letter outbox events, failed tasks, budget saturation, deliverability pauses."""
    alerts: List[Dict[str, Any]] = []

    dead_letters = (
        db.query(OutboxEvent)
        .filter(OutboxEvent.tenant_id == tenant_id, OutboxEvent.status.in_(["dead_letter", "failed"]))
        .count()
    )
    if dead_letters > 0:
        alerts.append({
            "severity": "high",
            "category": "outbox_dead_letter",
            "message": f"{dead_letters} outbox event(s) require inspection or replay.",
            "count": dead_letters,
        })

    failed_tasks = db.query(AgentTask).filter(AgentTask.tenant_id == tenant_id, AgentTask.status == "failed").count()
    if failed_tasks > 0:
        alerts.append({
            "severity": "medium",
            "category": "agent_task_failures",
            "message": f"{failed_tasks} agent task(s) failed.",
            "count": failed_tasks,
        })

    paused_camps = (
        db.query(Campaign)
        .filter(Campaign.tenant_id == tenant_id, Campaign.status == "paused_deliverability_guard")
        .count()
    )
    if paused_camps > 0:
        alerts.append({
            "severity": "high",
            "category": "deliverability_auto_pause",
            "message": f"{paused_camps} campaign(s) auto-paused by bounce/complaint guard.",
            "count": paused_camps,
        })

    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == tenant_id).first()
    if settings:
        if settings.global_kill_switch:
            alerts.append({"severity": "critical", "category": "kill_switch_active", "message": "Global tenant kill switch is active.", "count": 1})
        budget = check_budget_allowance(db, tenant_id)
        if settings.daily_budget_usd > 0 and budget.daily_spent_usd >= (0.8 * settings.daily_budget_usd):
            alerts.append({
                "severity": "warning",
                "category": "budget_saturation",
                "message": f"Daily budget reached ${budget.daily_spent_usd:.2f} of ${settings.daily_budget_usd:.2f}.",
                "count": 1,
            })

    return {"alert_count": len(alerts), "alerts": alerts}


def replay_dead_letter_outbox(
    db: Session,
    tenant_id: str,
    actor_user_id: str,
    max_events: int = 20,
) -> Dict[str, Any]:
    """Requeue dead-letter/failed outbox events up to max_events and execute one clean worker pass."""
    failed_events = (
        db.query(OutboxEvent)
        .filter(OutboxEvent.tenant_id == tenant_id, OutboxEvent.status.in_(["dead_letter", "failed"]))
        .order_by(OutboxEvent.created_at.asc())
        .limit(max_events)
        .all()
    )
    requeued = 0
    for evt in failed_events:
        p = dict(evt.payload_json or {})
        p["_attempts"] = 0
        p.pop("_last_error", None)
        evt.payload_json = p
        evt.status = "pending"
        requeued += 1
    db.commit()

    processed_res = poll_outbox_once(db, tenant_id=tenant_id, batch_size=max_events)
    write_audit_log(
        db, tenant_id, "user", actor_user_id, "outbox_dead_letters_replayed",
        "outbox", tenant_id, {"requeued": requeued, **processed_res},
    )
    return {"requeued": requeued, **processed_res}


def export_lead_data(db: Session, tenant_id: str, lead_id: str, actor_user_id: str) -> Dict[str, Any]:
    """Spec §5 DPDP/GDPR Subject Access Export for one lead (tenant-scoped, no secrets)."""
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.tenant_id == tenant_id).first()
    if lead is None:
        raise LookupError(f"Lead '{lead_id}' not found.")

    company = db.query(Company).filter(Company.id == lead.company_id, Company.tenant_id == tenant_id).first() if lead.company_id else None
    links = db.query(LeadContact).filter(LeadContact.tenant_id == tenant_id, LeadContact.lead_id == lead.id).all()
    contacts = [
        db.query(Contact).filter(Contact.id == lnk.contact_id, Contact.tenant_id == tenant_id).first()
        for lnk in links
    ]
    contacts = [c for c in contacts if c is not None]

    consents = []
    consent_logs = []
    for c in contacts:
        consents.extend(db.query(ChannelConsent).filter(ChannelConsent.tenant_id == tenant_id, ChannelConsent.contact_id == c.id).all())
        consent_logs.extend(db.query(ConsentLog).filter(ConsentLog.tenant_id == tenant_id, ConsentLog.contact_id == c.id).all())

    emails = db.query(EmailMessage).filter(EmailMessage.tenant_id == tenant_id, EmailMessage.lead_id == lead.id).all()
    calls = db.query(CallRecord).filter(CallRecord.tenant_id == tenant_id, CallRecord.lead_id == lead.id).all()
    meetings = db.query(Meeting).filter(Meeting.tenant_id == tenant_id, Meeting.lead_id == lead.id).all()
    deals = db.query(Deal).filter(Deal.tenant_id == tenant_id, Deal.lead_id == lead.id).all()
    events = db.query(LeadEvent).filter(LeadEvent.tenant_id == tenant_id, LeadEvent.lead_id == lead.id).all()

    write_audit_log(db, tenant_id, "user", actor_user_id, "lead_data_exported_dpdp_gdpr", "lead", lead.id, {})
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "lead": {"id": lead.id, "status": lead.status, "qualification_score": lead.qualification_score, "source_provider": lead.source_provider},
        "company": {"id": company.id, "name": company.name, "domain": company.domain, "country": company.country} if company else None,
        "contacts": [{"id": c.id, "full_name": c.full_name, "email": c.email, "phone": c.phone, "title": c.title} for c in contacts],
        "consents": [{"channel": cs.channel, "status": cs.status, "lawful_basis": cs.lawful_basis} for cs in consents],
        "consent_logs": [{"channel": cl.channel, "new_status": cl.new_status, "reason": cl.reason} for cl in consent_logs],
        "emails_count": len(emails),
        "calls_count": len(calls),
        "meetings_count": len(meetings),
        "deals_count": len(deals),
        "events_count": len(events),
    }


def erase_lead_data(
    db: Session,
    tenant_id: str,
    lead_id: str,
    actor_user_id: str,
    reason: str = "dpdp_gdpr_erasure_request",
) -> Dict[str, Any]:
    """Spec §5 DPDP/GDPR Right-to-Erasure: anonymize PII across lead records while preserving suppression hash & audit trail."""
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.tenant_id == tenant_id).first()
    if lead is None:
        raise LookupError(f"Lead '{lead_id}' not found.")

    links = db.query(LeadContact).filter(LeadContact.tenant_id == tenant_id, LeadContact.lead_id == lead.id).all()
    erased_contacts = 0
    for lnk in links:
        c = db.query(Contact).filter(Contact.id == lnk.contact_id, Contact.tenant_id == tenant_id).first()
        if c:
            for ident in (normalize_email(c.email), normalize_phone(c.phone)):
                if ident:
                    if not db.query(SuppressionEntry).filter(SuppressionEntry.tenant_id == tenant_id, SuppressionEntry.channel == "all", SuppressionEntry.identifier == ident).first():
                        db.add(SuppressionEntry(tenant_id=tenant_id, channel="all", identifier=ident, reason=reason))
            hashed_tag = hashlib.sha256(c.id.encode("utf-8")).hexdigest()[:12]
            c.full_name = f"Erased Subject ({hashed_tag})"
            c.email = None
            c.phone = None
            c.title = None
            c.linkedin_url = None
            erased_contacts += 1

    for em in db.query(EmailMessage).filter(EmailMessage.tenant_id == tenant_id, EmailMessage.lead_id == lead.id).all():
        em.subject = "[ERASED BY PRIVACY REQUEST]"
        em.body_text = "[ERASED BY PRIVACY REQUEST]"

    for cr in db.query(CallRecord).filter(CallRecord.tenant_id == tenant_id, CallRecord.lead_id == lead.id).all():
        cr.transcript_text = "[ERASED BY PRIVACY REQUEST]" if cr.transcript_text else None

    for st in db.query(SalesTask).filter(SalesTask.tenant_id == tenant_id, SalesTask.lead_id == lead.id, SalesTask.status == "pending").all():
        st.status = "cancelled_erasure"

    lead.status = "erased"
    lead.evidence_json = {"erased_dpdp_gdpr": True}
    db.add(
        LeadEvent(
            tenant_id=tenant_id,
            lead_id=lead.id,
            event_type="lead.erased_dpdp_gdpr",
            actor_type="user",
            actor_id=actor_user_id,
            summary="Lead PII erased per DPDP/GDPR request; suppression preserved.",
            metadata_json={"erased_contacts": erased_contacts, "reason": reason},
        )
    )
    db.commit()
    write_audit_log(
        db, tenant_id, "user", actor_user_id, "lead_erased_dpdp_gdpr",
        "lead", lead.id, {"erased_contacts": erased_contacts, "reason": reason},
    )
    return {"lead_id": lead.id, "status": "erased", "erased_contacts": erased_contacts}
