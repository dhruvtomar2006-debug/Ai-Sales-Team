"""Monitoring and audit logging utilities."""

from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.core.sanitization import scrub_dict_for_logs
from app.models import AuditLog, OutboxEvent


def write_audit_log(
    db: Session,
    tenant_id: str,
    actor_type: str,
    actor_id: Optional[str],
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> AuditLog:
    """Persist an immutable audit log entry with sensitive fields scrubbed."""
    entry = AuditLog(
        tenant_id=tenant_id,
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details_json=scrub_dict_for_logs(details or {}),
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def emit_outbox_event(
    db: Session,
    tenant_id: str,
    event_type: str,
    aggregate_type: str,
    aggregate_id: str,
    payload: Optional[Dict[str, Any]] = None,
) -> OutboxEvent:
    """Persist a transactional outbox domain event."""
    evt = OutboxEvent(
        tenant_id=tenant_id,
        event_type=event_type,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        payload_json=payload or {},
        status="pending",
    )
    db.add(evt)
    db.commit()
    db.refresh(evt)
    return evt
