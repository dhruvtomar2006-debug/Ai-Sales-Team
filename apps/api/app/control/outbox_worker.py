"""Simple outbox polling worker (Master Spec v2 §4 — no premature Celery/Redis)."""

import time
from typing import Callable, Dict, Optional

from sqlalchemy.orm import Session

from app.control.compliance_guard import get_active_kill_switches
from app.core.database import get_session_factory, set_tenant_context
from app.models import AuditLog, OutboxEvent, TenantSetting

EventHandler = Callable[[Session, OutboxEvent], None]


def poll_outbox_once(
    db: Session,
    tenant_id: Optional[str] = None,
    batch_size: int = 20,
    handlers: Optional[Dict[str, EventHandler]] = None,
    max_attempts: int = 3,
) -> Dict[str, int]:
    """Process pending outbox_events in FIFO order with kill-switch checks and retry tracking."""
    query = db.query(OutboxEvent).filter(OutboxEvent.status == "pending")
    if tenant_id is not None:
        query = query.filter(OutboxEvent.tenant_id == tenant_id)
    events = query.order_by(OutboxEvent.created_at.asc()).limit(batch_size).all()

    processed = 0
    cancelled = 0
    retried = 0
    failed = 0

    for evt in events:
        payload = dict(evt.payload_json or {})
        channel = payload.get("channel")
        campaign_id = payload.get("campaign_id") or (evt.aggregate_id if evt.aggregate_type == "campaign" else None)

        settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == evt.tenant_id).first()
        active_switches = get_active_kill_switches(db, evt.tenant_id, channel=channel, campaign_id=campaign_id)
        if (settings and settings.global_kill_switch) or active_switches:
            evt.status = "cancelled_by_kill_switch"
            db.add(
                AuditLog(
                    tenant_id=evt.tenant_id,
                    actor_type="system",
                    actor_id="outbox_worker",
                    action="outbox_event_cancelled_by_kill_switch",
                    resource_type=evt.aggregate_type,
                    resource_id=evt.aggregate_id,
                    details_json={"outbox_id": evt.id, "event_type": evt.event_type},
                )
            )
            cancelled += 1
            continue

        handler = (handlers or {}).get(evt.event_type)
        try:
            if handler is not None:
                handler(db, evt)
            evt.status = "processed"
            db.add(
                AuditLog(
                    tenant_id=evt.tenant_id,
                    actor_type="system",
                    actor_id="outbox_worker",
                    action="outbox_event_processed",
                    resource_type=evt.aggregate_type,
                    resource_id=evt.aggregate_id,
                    details_json={"outbox_id": evt.id, "event_type": evt.event_type},
                )
            )
            processed += 1
        except Exception as exc:
            attempts = int(payload.get("_attempts", 0)) + 1
            payload["_attempts"] = attempts
            payload["_last_error"] = str(exc)
            evt.payload_json = payload
            if attempts >= max_attempts:
                evt.status = "failed"
                failed += 1
            else:
                retried += 1

    db.commit()
    return {
        "scanned": len(events),
        "processed": processed,
        "cancelled_by_kill_switch": cancelled,
        "retried": retried,
        "failed": failed,
    }


def run_polling_loop(interval_seconds: float = 2.0, max_cycles: Optional[int] = None) -> None:
    """Run simple polling loop against outbox_events (runnable via python -m app.control.outbox_worker)."""
    SessionLocal = get_session_factory()
    cycles = 0
    while max_cycles is None or cycles < max_cycles:
        db = SessionLocal()
        try:
            # Note: For multi-tenant PostgreSQL RLS, iterate active tenants with set_tenant_context.
            # When running against local/single-tenant or non-RLS setup, poll_outbox_once handles pending rows.
            from app.models import Tenant
            tenants = db.query(Tenant.id).all()
            for (tid,) in tenants:
                set_tenant_context(db, tid)
                poll_outbox_once(db, tenant_id=tid)
        finally:
            db.close()
        cycles += 1
        if max_cycles is None or cycles < max_cycles:
            time.sleep(interval_seconds)


if __name__ == "__main__":
    run_polling_loop()
