"""Phase 2 mock-safe specialist agent handlers wired into AgentRuntime."""

from typing import Any, Dict

from sqlalchemy.orm import Session

from app.control.company_brain import retrieve_company_knowledge
from app.models import Company, Lead, LeadEvent
from app.runtime.agent_runtime import AgentContract, AgentRuntime
from app.providers.lead_sources import discover_and_store_leads
from app.services.enrichment import enrich_company_from_website
from app.services.csv_importer import import_leads_from_csv, mock_verify_email_status
from app.services.draft_service import generate_personalized_email_draft
from app.services.lead_qualification import score_and_qualify_lead
from app.services.mock_execution import (
    book_mock_meeting,
    execute_mock_email_send,
    generate_daily_sales_report,
    process_simulated_reply,
)
from app.services.normalization import normalize_domain, normalize_email
from app.services.crm_operations import audit_crm_data_quality, compute_revenue_intelligence, get_deal_handover_packet
from app.services.voice_and_calendar import analyze_call_transcript, initiate_outbound_call


def _handle_lead_discovery(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    csv_text = payload.get("csv_text")
    if not csv_text:
        return {"status": "no_csv_provided", "created_leads": 0, "is_mock": False}
    summary = import_leads_from_csv(
        db=db,
        tenant_id=tenant_id,
        file_name=str(payload.get("file_name") or "leads.csv"),
        raw_bytes=str(csv_text).encode("utf-8"),
        campaign_id=payload.get("campaign_id"),
    )
    return {
        "file_name": summary.file_name,
        "total_rows": summary.total_rows,
        "created_leads": summary.created_leads,
        "deduplicated_rows": summary.deduplicated_rows,
        "lead_ids": summary.lead_ids,
    }


def _handle_email_verification(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    status, method = mock_verify_email_status(payload.get("email"))
    return {"verification_status": status, "verification_method": method or "unknown", "is_mock": True}


def _handle_lead_qualification(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    res = score_and_qualify_lead(
        db=db,
        tenant_id=tenant_id,
        lead_id=str(payload["lead_id"]),
        min_score=float(payload.get("min_score", 50.0)),
    )
    return {"score": res.score, "qualified": res.qualified, "status": res.status, "breakdown": res.breakdown}


def _handle_draft_copywriting(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    res = generate_personalized_email_draft(
        db=db,
        tenant_id=tenant_id,
        lead_id=str(payload["lead_id"]),
        campaign_id=payload.get("campaign_id"),
    )
    return {
        "email_id": res.email_id,
        "thread_id": res.thread_id,
        "approval_request_id": res.approval_request_id,
        "draft_version": res.draft_version,
        "brain_citations": res.brain_citations,
        "brain_gaps": res.brain_gaps,
        "is_mock": res.is_mock,
    }


def _handle_email_outreach(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    return execute_mock_email_send(
        db=db,
        tenant_id=tenant_id,
        email_id=str(payload["email_message_id"]),
        idempotency_key=payload.get("idempotency_key"),
    )


def _handle_reply_classification(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    return process_simulated_reply(
        db=db,
        tenant_id=tenant_id,
        thread_id=str(payload["thread_id"]),
        reply_text=str(payload["raw_reply"]),
    )


def _handle_appointment_booking(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    slot = payload["preferred_slot"]
    return book_mock_meeting(
        db=db,
        tenant_id=tenant_id,
        lead_id=str(payload["lead_id"]),
        title=str(payload.get("title") or "[MOCK] Discovery Call"),
        start_iso=str(slot["start_iso"]),
        end_iso=str(slot["end_iso"]),
    )


def _handle_activity_logging(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    evt = LeadEvent(
        tenant_id=tenant_id,
        lead_id=str(payload["lead_id"]),
        event_type=str(payload["event_type"]),
        actor_type="agent",
        actor_id="activity_logging",
        summary=str(payload["summary"]),
        metadata_json=dict(payload.get("metadata") or {}),
    )
    db.add(evt)
    db.commit()
    db.refresh(evt)
    return {"event_id": evt.id}


def _handle_duplicate_detection(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    candidates = payload.get("candidate_records") or []
    seen = set()
    canonical = []
    merged_ids = []
    for rec in candidates:
        dom = normalize_domain(raw_domain=rec.get("domain"), website=rec.get("website"))
        em = normalize_email(rec.get("email"))
        key = (dom or str(rec.get("company_name", "")).strip().lower(), em or "")
        if key in seen:
            merged_ids.append(str(rec.get("id") or key))
        else:
            seen.add(key)
            canonical.append({**rec, "domain": dom, "email": em})
    return {"canonical_records": canonical, "merged_ids": merged_ids}


def _handle_personalization(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    lead_id = str(payload["lead_id"])
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.tenant_id == tenant_id).first()
    if lead is None:
        raise LookupError(f"Lead '{lead_id}' not found.")
    company = db.query(Company).filter(Company.id == lead.company_id, Company.tenant_id == tenant_id).first() if lead.company_id else None
    hits = retrieve_company_knowledge(db, tenant_id, query=(company.description or company.industry or "company") if company else "company", limit=2)
    return {
        "personalization_brief": f"Grounded brief for {company.name if company else lead_id}",
        "citations": [str(h["source_reference"]) for h in hits],
    }


def _handle_sales_reporting(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    report = generate_daily_sales_report(db=db, tenant_id=tenant_id)
    return {
        "report_id": report.id,
        "actual_metrics": report.actual_metrics,
        "mock_metrics": report.mock_metrics,
        "estimated_metrics": report.estimated_metrics,
        "unavailable_metrics": report.unavailable_metrics,
    }


def _unwrap_runtime_str(val: Any) -> str:
    return (
        str(val or "")
        .replace("<untrusted_prospect_data>", "")
        .replace("</untrusted_prospect_data>", "")
        .strip()
    )


def _handle_apollo_research(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    icp = payload.get("icp_schema") or {}
    query = _unwrap_runtime_str(icp.get("industry") if isinstance(icp, dict) else payload.get("query") or "SaaS")
    return discover_and_store_leads(
        db=db,
        tenant_id=tenant_id,
        provider="apollo",
        query=query or "SaaS",
        limit=int(payload.get("limit", 5)),
        use_mock=bool(payload.get("use_mock", True)),
    )


def _handle_google_maps_research(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    return discover_and_store_leads(
        db=db,
        tenant_id=tenant_id,
        provider="google_places",
        query=_unwrap_runtime_str(payload.get("query") or "business"),
        location=_unwrap_runtime_str(payload.get("location") or "Bengaluru"),
        limit=int(payload.get("limit", 5)),
        use_mock=bool(payload.get("use_mock", True)),
    )


def _handle_company_enrichment(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    return enrich_company_from_website(
        db=db,
        tenant_id=tenant_id,
        company_id=_unwrap_runtime_str(payload["company_id"]),
        use_mock=bool(payload.get("use_mock", True)),
    )


def _handle_outbound_voice(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    return initiate_outbound_call(
        db=db,
        tenant_id=tenant_id,
        lead_id=_unwrap_runtime_str(payload["lead_id"]),
        use_mock=bool(payload.get("use_mock", True)),
        recording_consent_verified=bool(payload.get("recording_consent_verified", True)),
        country_code=_unwrap_runtime_str(payload.get("country_code")) or None,
        recipient_timezone=_unwrap_runtime_str(payload.get("recipient_timezone")) or None,
    )


def _handle_call_analysis(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    return analyze_call_transcript(
        db=db,
        tenant_id=tenant_id,
        call_id=_unwrap_runtime_str(payload["call_id"]),
        transcript_text=_unwrap_runtime_str(payload.get("transcript_text") or ""),
        recording_consent_verified=bool(payload.get("recording_consent_verified", True)),
    )


def _handle_crm_data_quality(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    return audit_crm_data_quality(db=db, tenant_id=tenant_id, create_cleanup_tasks=bool(payload.get("create_cleanup_tasks", False)))


def _handle_revenue_intelligence(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    return compute_revenue_intelligence(db=db, tenant_id=tenant_id)


def _handle_customer_handover(db: Session, tenant_id: str, payload: Dict[str, Any], contract: AgentContract) -> Dict[str, Any]:
    return get_deal_handover_packet(db=db, tenant_id=tenant_id, deal_id=_unwrap_runtime_str(payload["deal_id"]))


def register_phase2_handlers(runtime: AgentRuntime) -> AgentRuntime:
    """Attach verified specialist handlers onto an AgentRuntime instance."""
    runtime.register_handler("lead_discovery", _handle_lead_discovery)
    runtime.register_handler("google_maps_research", _handle_google_maps_research)
    runtime.register_handler("apollo_research", _handle_apollo_research)
    runtime.register_handler("company_enrichment", _handle_company_enrichment)
    runtime.register_handler("email_verification", _handle_email_verification)
    runtime.register_handler("duplicate_detection", _handle_duplicate_detection)
    runtime.register_handler("lead_qualification_scoring", _handle_lead_qualification)
    runtime.register_handler("personalization", _handle_personalization)
    runtime.register_handler("sales_copywriting", _handle_draft_copywriting)
    runtime.register_handler("email_outreach", _handle_email_outreach)
    runtime.register_handler("reply_classification", _handle_reply_classification)
    runtime.register_handler("outbound_voice_sdr", _handle_outbound_voice)
    runtime.register_handler("call_analysis", _handle_call_analysis)
    runtime.register_handler("appointment_booking", _handle_appointment_booking)
    runtime.register_handler("activity_logging", _handle_activity_logging)
    runtime.register_handler("crm_data_quality", _handle_crm_data_quality)
    runtime.register_handler("sales_reporting", _handle_sales_reporting)
    runtime.register_handler("revenue_intelligence", _handle_revenue_intelligence)
    runtime.register_handler("customer_handover", _handle_customer_handover)
    return runtime
