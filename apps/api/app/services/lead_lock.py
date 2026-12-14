"""Atomic database-level lead contact locking with TTL stale-lock recovery."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Generator, Optional

from sqlalchemy import or_, update
from sqlalchemy.orm import Session

from app.models import AuditLog, Lead

DEFAULT_LEAD_LOCK_TTL_SECONDS = 300


class LeadLockConflictError(RuntimeError):
    """Raised when another active worker holds the contact lock on a lead."""


def acquire_lead_lock(
    db: Session,
    tenant_id: str,
    lead_id: str,
    owner_id: str,
    ttl_seconds: int = DEFAULT_LEAD_LOCK_TTL_SECONDS,
    now_utc: Optional[datetime] = None,
) -> bool:
    """Atomically acquire a lead contact lock or recover an expired stale lock."""
    now = now_utc or datetime.now(timezone.utc)
    stale_cutoff = now - timedelta(seconds=ttl_seconds)

    prior = db.query(Lead).filter(Lead.id == lead_id, Lead.tenant_id == tenant_id).first()
    if prior is None:
        return False
    was_stale_recovery = bool(
        prior.contact_lock_owner
        and prior.contact_locked_at
        and _ensure_utc(prior.contact_locked_at) < stale_cutoff
    )

    stmt = (
        update(Lead)
        .where(
            Lead.id == lead_id,
            Lead.tenant_id == tenant_id,
            or_(
                Lead.contact_lock_owner.is_(None),
                Lead.contact_locked_at.is_(None),
                Lead.contact_locked_at < stale_cutoff,
            ),
        )
        .values(contact_lock_owner=owner_id, contact_locked_at=now)
        .execution_options(synchronize_session=False)
    )
    res = db.execute(stmt)
    if res.rowcount != 1:
        db.rollback()
        return False

    prev_owner = prior.contact_lock_owner
    if was_stale_recovery:
        db.add(
            AuditLog(
                tenant_id=tenant_id,
                actor_type="system",
                actor_id="lead_lock",
                action="lead_stale_lock_recovered",
                resource_type="lead",
                resource_id=lead_id,
                details_json={"previous_owner": prev_owner, "new_owner": owner_id},
            )
        )
    db.commit()
    db.expire_all()
    return True


def release_lead_lock(
    db: Session,
    tenant_id: str,
    lead_id: str,
    owner_id: str,
) -> bool:
    """Atomically release a lead lock only when held by owner_id."""
    stmt = (
        update(Lead)
        .where(
            Lead.id == lead_id,
            Lead.tenant_id == tenant_id,
            Lead.contact_lock_owner == owner_id,
        )
        .values(contact_lock_owner=None, contact_locked_at=None)
        .execution_options(synchronize_session=False)
    )
    res = db.execute(stmt)
    db.commit()
    db.expire_all()
    return res.rowcount == 1


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@contextmanager
def lead_contact_lock(
    db: Session,
    tenant_id: str,
    lead_id: str,
    owner_id: str,
    ttl_seconds: int = DEFAULT_LEAD_LOCK_TTL_SECONDS,
) -> Generator[None, None, None]:
    """Acquire atomic lead lock and guarantee release on both success and failure."""
    acquired = acquire_lead_lock(db, tenant_id, lead_id, owner_id, ttl_seconds=ttl_seconds)
    if not acquired:
        raise LeadLockConflictError(f"Lead '{lead_id}' is currently locked by another active contact attempt.")
    try:
        yield
    except Exception:
        db.rollback()
        release_lead_lock(db, tenant_id, lead_id, owner_id)
        raise
    else:
        release_lead_lock(db, tenant_id, lead_id, owner_id)
