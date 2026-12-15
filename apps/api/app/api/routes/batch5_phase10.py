"""Phase 10+ (WhatsApp/SMS, Plans, White-Label Branding) & Phase 9 Pilot KPI endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.dependencies import (
    AuthContext,
    get_auth_context,
    get_tenant_db,
    require_operator,
    require_owner,
)
from app.core.rate_limit import rate_limit_workflow
from app.models import ChannelMessage
from app.schemas.batch5_phase10 import (
    MessagingSendRequest,
    TenantBrandingUpdateRequest,
    TenantPlanUpdateRequest,
)
from app.services.phase10_channels_billing import (
    compute_pilot_kpis,
    get_tenant_plan_and_branding,
    send_whatsapp_or_sms_message,
    update_tenant_branding,
    update_tenant_plan,
)

router = APIRouter(tags=["phase9-phase10"])


@router.post("/messaging/send", status_code=201, dependencies=[Depends(rate_limit_workflow)])
def send_messaging_endpoint(
    payload: MessagingSendRequest,
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    try:
        return send_whatsapp_or_sms_message(
            db=db,
            tenant_id=ctx.tenant_id,
            contact_id=payload.contact_id,
            channel=payload.channel,
            template_name=payload.template_name,
            body_text=payload.body_text,
            dlt_template_id=payload.dlt_template_id,
            dlt_sender_id=payload.dlt_sender_id,
            country_code=payload.country_code,
            use_mock=payload.use_mock,
            actor_user_id=ctx.user.id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/messaging/messages")
def list_channel_messages_endpoint(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    rows = db.query(ChannelMessage).filter(ChannelMessage.tenant_id == ctx.tenant_id).order_by(ChannelMessage.created_at.desc()).all()
    return {
        "items": [
            {
                "id": r.id,
                "contact_id": r.contact_id,
                "channel": r.channel,
                "direction": r.direction,
                "template_name": r.template_name,
                "body_text": r.body_text,
                "status": r.status,
                "provider_message_id": r.provider_message_id,
                "is_mock": r.status == "mock_sent",
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.get("/tenant/plan-branding")
def get_plan_and_branding_endpoint(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    return get_tenant_plan_and_branding(db, ctx.tenant_id)


@router.patch("/tenant/plan", dependencies=[Depends(rate_limit_workflow)])
def update_plan_endpoint(
    payload: TenantPlanUpdateRequest,
    ctx: AuthContext = Depends(require_owner),
    db: Session = Depends(get_tenant_db),
):
    try:
        return update_tenant_plan(db, ctx.tenant_id, payload.plan_key, payload.confirm_paid_upgrade, ctx.user.id)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/tenant/branding", dependencies=[Depends(rate_limit_workflow)])
def update_branding_endpoint(
    payload: TenantBrandingUpdateRequest,
    ctx: AuthContext = Depends(require_owner),
    db: Session = Depends(get_tenant_db),
):
    return update_tenant_branding(db, ctx.tenant_id, payload.model_dump(), ctx.user.id)


@router.get("/pilot/kpis")
def pilot_kpis_endpoint(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    return compute_pilot_kpis(db, ctx.tenant_id)
