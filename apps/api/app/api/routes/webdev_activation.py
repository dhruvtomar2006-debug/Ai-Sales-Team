"""Routes for Web Development Business Service Setup, Hyderabad Campaign Preset & Website Gap Audit."""

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.dependencies import (
    AuthContext,
    get_auth_context,
    get_tenant_db,
    require_manager_or_owner,
    require_operator,
)
from app.core.rate_limit import rate_limit_workflow
from app.schemas.webdev import (
    WebDevPresetActivateRequest,
    WebDevServiceConfigUpdate,
    WebsiteGapAuditRequest,
)
from app.services.webdev_activation import (
    activate_webdev_business_setup,
    audit_company_website_gaps,
    get_webdev_service_config,
    save_webdev_service_config,
)

router = APIRouter(tags=["webdev-business"])


@router.get("/business/webdev-config")
def get_webdev_config_endpoint(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    return get_webdev_service_config(db, ctx.tenant_id)


@router.put("/business/webdev-config", dependencies=[Depends(rate_limit_workflow)])
def save_webdev_config_endpoint(
    payload: WebDevServiceConfigUpdate,
    ctx: AuthContext = Depends(require_manager_or_owner),
    db: Session = Depends(get_tenant_db),
):
    return save_webdev_service_config(db, ctx.tenant_id, payload.model_dump(), ctx.user.id)


@router.post("/business/webdev-preset", status_code=201, dependencies=[Depends(rate_limit_workflow)])
def activate_webdev_preset_endpoint(
    payload: WebDevPresetActivateRequest = Body(default_factory=WebDevPresetActivateRequest),
    ctx: AuthContext = Depends(require_manager_or_owner),
    db: Session = Depends(get_tenant_db),
):
    return activate_webdev_business_setup(db, ctx.tenant_id, ctx.user.id, company_name=payload.company_name)


@router.post("/companies/{company_id}/website-gaps", dependencies=[Depends(rate_limit_workflow)])
def audit_website_gaps_endpoint(
    company_id: str,
    payload: WebsiteGapAuditRequest = Body(default_factory=WebsiteGapAuditRequest),
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    try:
        return audit_company_website_gaps(
            db=db,
            tenant_id=ctx.tenant_id,
            company_id=company_id,
            use_mock=payload.use_mock,
            actor_user_id=ctx.user.id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
