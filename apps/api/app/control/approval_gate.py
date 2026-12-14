"""Human Approval Gate: 5 operating modes and auditable owner decisions."""

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.core.sanitization import check_outbound_text_safety
from app.models import ApprovalRequest, AuditLog, CompanyProfile, EmailMessage
from app.services.normalization import compute_email_content_sha256

OPERATING_MODES = (
    "simulation_only",
    "draft_only",
    "draft_and_approve",
    "approved_campaign_execution",
    "restricted_autonomous",
)

ALWAYS_APPROVAL_REQUIRED_ACTIONS = {
    "launch_campaign",
    "approve_targeting",
    "first_outreach_send",
    "sensitive_reply",
    "voice_campaign_activation",
    "discount_or_special_offer",
    "pricing_exception",
    "contractual_commitment",
    "high_value_deal",
    "compliance_policy_change",
    "enable_paid_provider",
    "increase_spend_limit",
}

ALLOWED_DECISIONS = {"approve", "reject", "edit", "pause", "resume", "cancel", "escalate"}


def create_approval_request(
    db: Session,
    tenant_id: str,
    action_type: str,
    resource_type: str,
    resource_id: str,
    summary: str,
    payload: Dict[str, Any],
    requested_by_agent: Optional[str] = None,
) -> ApprovalRequest:
    """Queue an auditable human approval request."""
    req = ApprovalRequest(
        tenant_id=tenant_id,
        action_type=action_type,
        resource_type=resource_type,
        resource_id=resource_id,
        summary=summary,
        payload_json=payload,
        requested_by_agent=requested_by_agent,
        status="pending",
    )
    db.add(req)
    db.add(
        AuditLog(
            tenant_id=tenant_id,
            actor_type="agent" if requested_by_agent else "system",
            actor_id=requested_by_agent or "approval_gate",
            action="approval_requested",
            resource_type=resource_type,
            resource_id=resource_id,
            details_json={"action_type": action_type, "summary": summary},
        )
    )
    db.commit()
    db.refresh(req)
    return req


def decide_approval_request(
    db: Session,
    tenant_id: str,
    approval_id: str,
    decision: str,
    user_id: str,
    note: Optional[str] = None,
    edited_payload: Optional[Dict[str, Any]] = None,
) -> ApprovalRequest:
    """Record an owner decision (approve/reject/edit/pause/resume/cancel/escalate)."""
    if decision not in ALLOWED_DECISIONS:
        raise ValueError(f"Unsupported approval decision '{decision}'.")

    req = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.id == approval_id, ApprovalRequest.tenant_id == tenant_id)
        .first()
    )
    if req is None:
        raise LookupError("Approval request not found.")
    if req.status == "superseded":
        raise ValueError("Approval request was superseded by a newer edit and can no longer be decided.")

    status_map = {
        "approve": "approved",
        "reject": "rejected",
        "edit": "edited_and_approved",
        "pause": "paused",
        "resume": "approved",
        "cancel": "cancelled",
        "escalate": "escalated",
    }
    if req.resource_type == "email_message":
        email_msg = (
            db.query(EmailMessage)
            .filter(EmailMessage.id == req.resource_id, EmailMessage.tenant_id == tenant_id)
            .first()
        )
        if email_msg is None:
            raise LookupError("Referenced email draft not found.")
        if decision in {"approve", "resume", "edit"}:
            if decision == "edit" and edited_payload:
                if "subject" in edited_payload:
                    email_msg.subject = str(edited_payload["subject"]).strip()
                if "body_text" in edited_payload:
                    email_msg.body_text = str(edited_payload["body_text"]).strip()
                combined = f"{email_msg.subject}\n{email_msg.body_text}"
                safety = check_outbound_text_safety(combined)
                if not safety.safe:
                    raise ValueError(f"Edited draft failed safety checks: {', '.join(safety.violations)}")
                profile = db.query(CompanyProfile).filter(CompanyProfile.tenant_id == tenant_id).first()
                if profile:
                    for prohibited in profile.prohibited_claims or []:
                        if prohibited and prohibited.strip().lower() in combined.lower():
                            raise ValueError(f"Edited draft contains prohibited claim: '{prohibited}'.")
                email_msg.draft_version += 1
                email_msg.content_sha256 = compute_email_content_sha256(email_msg.subject, email_msg.body_text)
                email_msg.approved_draft_version = email_msg.draft_version
                req.payload_json = {
                    **(req.payload_json or {}),
                    "draft_version": email_msg.draft_version,
                    "content_sha256": email_msg.content_sha256,
                }
            else:
                expected_ver = (req.payload_json or {}).get("draft_version")
                expected_hash = (req.payload_json or {}).get("content_sha256")
                actual_hash = compute_email_content_sha256(email_msg.subject, email_msg.body_text)
                if expected_ver != email_msg.draft_version or expected_hash != actual_hash:
                    raise ValueError(
                        "Approval request is stale because the email draft was edited; approve the latest draft request instead."
                    )
                email_msg.content_sha256 = actual_hash
                email_msg.approved_draft_version = email_msg.draft_version
        elif decision in {"reject", "cancel", "pause", "escalate"}:
            email_msg.approved_draft_version = None

    req.status = status_map[decision]
    req.decision_note = note
    req.decided_by_user_id = user_id
    req.decided_at = datetime.now(timezone.utc)
    if edited_payload is not None:
        if req.resource_type == "email_message" and decision == "edit":
            req.payload_json = {**edited_payload, **(req.payload_json or {})}
        else:
            req.payload_json = edited_payload

    db.add(
        AuditLog(
            tenant_id=tenant_id,
            actor_type="user",
            actor_id=user_id,
            action=f"approval_{decision}",
            resource_type=req.resource_type,
            resource_id=req.resource_id,
            details_json={"approval_id": req.id, "new_status": req.status, "note": note},
        )
    )
    db.commit()
    db.refresh(req)
    return req
