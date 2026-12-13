"""Provider configuration and encrypted credential management."""

import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.control.monitoring import write_audit_log
from app.core.dependencies import AuthContext, get_auth_context, get_tenant_db, require_owner
from app.core.security import encrypt_secret
from app.models import ProviderCredential, ProviderHealth
from app.providers.interfaces import get_provider_catalog
from app.schemas.control import ProviderCredentialUpsert

router = APIRouter(prefix="/providers", tags=["providers"])


@router.get("")
def list_providers(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """Return environment + tenant-configured provider statuses (never expose secrets)."""
    catalog = get_provider_catalog()
    creds = {
        c.provider_key: c
        for c in db.query(ProviderCredential).filter(ProviderCredential.tenant_id == ctx.tenant_id).all()
    }
    health_map = {
        h.provider_key: h
        for h in db.query(ProviderHealth).filter(ProviderHealth.tenant_id == ctx.tenant_id).all()
    }
    for item in catalog:
        key = item["provider_key"]
        cred = creds.get(key)
        health = health_map.get(key)
        if item["status"] == "disabled_by_policy":
            item["tenant_configured"] = False
            continue
        item["tenant_configured"] = cred is not None
        item["is_enabled"] = cred.is_enabled if cred else False
        if cred and cred.is_enabled:
            item["status"] = "connected"
        elif health:
            item["status"] = health.status
    return {"items": catalog}


@router.put("/credentials")
def save_provider_credential(
    payload: ProviderCredentialUpsert,
    ctx: AuthContext = Depends(require_owner),
    db: Session = Depends(get_tenant_db),
):
    """Encrypt and store tenant provider credentials (requires explicit paid-tier opt-in if paid)."""
    if payload.provider_key in {"linkedin", "instagram", "facebook"}:
        raise HTTPException(status_code=403, detail=f"{payload.provider_key} automation is DISABLED-BY-POLICY.")
    if payload.is_paid_tier and payload.is_enabled and not payload.confirm_paid_tier:
        raise HTTPException(
            status_code=400,
            detail="Enabling a paid provider requires explicit owner confirmation (confirm_paid_tier=true).",
        )

    encrypted = encrypt_secret(json.dumps(payload.config))
    cred = (
        db.query(ProviderCredential)
        .filter(
            ProviderCredential.tenant_id == ctx.tenant_id,
            ProviderCredential.provider_key == payload.provider_key,
        )
        .first()
    )
    if cred is None:
        cred = ProviderCredential(
            tenant_id=ctx.tenant_id,
            provider_key=payload.provider_key,
            category=payload.category,
            encrypted_config=encrypted,
            is_enabled=payload.is_enabled,
            is_paid_tier=payload.is_paid_tier,
        )
        db.add(cred)
    else:
        cred.encrypted_config = encrypted
        cred.category = payload.category
        cred.is_enabled = payload.is_enabled
        cred.is_paid_tier = payload.is_paid_tier

    health = (
        db.query(ProviderHealth)
        .filter(
            ProviderHealth.tenant_id == ctx.tenant_id,
            ProviderHealth.provider_key == payload.provider_key,
        )
        .first()
    )
    new_status = "connected" if payload.is_enabled else "disconnected"
    if health is None:
        db.add(
            ProviderHealth(
                tenant_id=ctx.tenant_id,
                provider_key=payload.provider_key,
                status=new_status,
                detail="Credentials encrypted and stored; awaiting provider verification.",
            )
        )
    else:
        health.status = new_status

    db.commit()
    write_audit_log(
        db, ctx.tenant_id, "user", ctx.user.id, "provider_credential_saved", "provider",
        payload.provider_key, {"is_enabled": payload.is_enabled, "is_paid_tier": payload.is_paid_tier},
    )
    return {"provider_key": payload.provider_key, "status": new_status, "encrypted": True}
