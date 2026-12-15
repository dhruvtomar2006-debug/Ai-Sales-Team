"""Phase 7 (Full CRM, Deal Transitions, Closing Approval, Handover, Tasks, Sync, Quality, Revenue) & Phase 8 (Alerts, Replay, DPDP/GDPR) routes."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.control.monitoring import write_audit_log
from app.core.dependencies import (
    AuthContext,
    get_auth_context,
    get_tenant_db,
    require_manager_or_owner,
    require_operator,
)
from app.core.rate_limit import rate_limit_workflow
from app.models import Company, Deal, Lead
from app.schemas.batch3_phase7_phase8 import (
    CRMDataQualityRequest,
    CRMSyncRequest,
    DealCreateRequest,
    DealStageTransitionRequest,
    OutboxReplayRequest,
    SalesTaskCreateRequest,
    SalesTaskUpdateRequest,
)
from app.services.crm_operations import (
    DEFAULT_PIPELINE_STAGES,
    audit_crm_data_quality,
    compute_revenue_intelligence,
    create_sales_task,
    escalate_overdue_tasks,
    get_deal_handover_packet,
    sync_external_crm,
    transition_deal_stage,
    update_sales_task_status,
)
from app.services.reliability_dpdp import (
    erase_lead_data,
    export_lead_data,
    get_operational_alerts,
    replay_dead_letter_outbox,
)

router = APIRouter(tags=["phase7-phase8"])


@router.post("/tasks", status_code=201, dependencies=[Depends(rate_limit_workflow)])
def create_task_endpoint(
    payload: SalesTaskCreateRequest,
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    try:
        return create_sales_task(
            db=db,
            tenant_id=ctx.tenant_id,
            title=payload.title,
            description=payload.description,
            lead_id=payload.lead_id,
            assignee_type=payload.assignee_type,
            assignee_id=payload.assignee_id,
            priority=payload.priority,
            due_at=payload.due_at,
            actor_user_id=ctx.user.id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/tasks/{task_id}", dependencies=[Depends(rate_limit_workflow)])
def update_task_endpoint(
    task_id: str,
    payload: SalesTaskUpdateRequest,
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    try:
        return update_sales_task_status(db, ctx.tenant_id, task_id, payload.status, ctx.user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/tasks/escalate-overdue", dependencies=[Depends(rate_limit_workflow)])
def escalate_tasks_endpoint(
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    return escalate_overdue_tasks(db, ctx.tenant_id, actor_user_id=ctx.user.id)


@router.post("/deals", status_code=201, dependencies=[Depends(rate_limit_workflow)])
def create_deal_endpoint(
    payload: DealCreateRequest,
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    if payload.stage == "Won":
        raise HTTPException(
            status_code=403,
            detail="Deals cannot be created directly in Won stage; create first and route Sales Closing approval (#38).",
        )
    if payload.stage not in DEFAULT_PIPELINE_STAGES:
        raise HTTPException(status_code=400, detail=f"Invalid stage '{payload.stage}'.")
    if payload.lead_id:
        lead = db.query(Lead).filter(Lead.id == payload.lead_id, Lead.tenant_id == ctx.tenant_id).first()
        if lead is None:
            raise HTTPException(status_code=404, detail="Lead not found.")
    if payload.company_id:
        comp = db.query(Company).filter(Company.id == payload.company_id, Company.tenant_id == ctx.tenant_id).first()
        if comp is None:
            raise HTTPException(status_code=404, detail="Company not found.")
    deal = Deal(
        tenant_id=ctx.tenant_id,
        title=payload.title.strip(),
        lead_id=payload.lead_id,
        company_id=payload.company_id,
        stage=payload.stage,
        value_usd=payload.value_usd,
        outcome="open",
        is_mock=payload.is_mock,
    )
    db.add(deal)
    db.commit()
    db.refresh(deal)
    write_audit_log(db, ctx.tenant_id, "user", ctx.user.id, "deal_created", "deal", deal.id, {"stage": deal.stage, "is_mock": deal.is_mock})
    return {
        "id": deal.id,
        "title": deal.title,
        "lead_id": deal.lead_id,
        "stage": deal.stage,
        "value_usd": deal.value_usd,
        "outcome": deal.outcome,
        "is_mock": deal.is_mock,
    }


@router.patch("/deals/{deal_id}/stage", dependencies=[Depends(rate_limit_workflow)])
def transition_deal_stage_endpoint(
    deal_id: str,
    payload: DealStageTransitionRequest,
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    try:
        return transition_deal_stage(
            db=db,
            tenant_id=ctx.tenant_id,
            deal_id=deal_id,
            target_stage=payload.target_stage,
            actor_user_id=ctx.user.id,
            value_usd=payload.value_usd,
            outcome_reason=payload.outcome_reason,
            approval_request_id=payload.approval_request_id,
            reopen=payload.reopen,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/deals/{deal_id}/handover")
def get_deal_handover_endpoint(
    deal_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    try:
        return get_deal_handover_packet(db, ctx.tenant_id, deal_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/crm/sync", dependencies=[Depends(rate_limit_workflow)])
def crm_sync_endpoint(
    payload: CRMSyncRequest,
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    try:
        return sync_external_crm(
            db=db,
            tenant_id=ctx.tenant_id,
            use_mock=payload.use_mock,
            provider_key=payload.provider_key,
            actor_user_id=ctx.user.id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/crm/data-quality", dependencies=[Depends(rate_limit_workflow)])
def crm_data_quality_endpoint(
    payload: CRMDataQualityRequest,
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    return audit_crm_data_quality(
        db=db,
        tenant_id=ctx.tenant_id,
        create_cleanup_tasks=payload.create_cleanup_tasks,
        actor_user_id=ctx.user.id,
    )


@router.get("/revenue/intelligence")
def revenue_intelligence_endpoint(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    return compute_revenue_intelligence(db, ctx.tenant_id)


@router.get("/control/alerts")
def operational_alerts_endpoint(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    return get_operational_alerts(db, ctx.tenant_id)


@router.post("/control/outbox/replay", dependencies=[Depends(rate_limit_workflow)])
def replay_outbox_endpoint(
    payload: OutboxReplayRequest,
    ctx: AuthContext = Depends(require_manager_or_owner),
    db: Session = Depends(get_tenant_db),
):
    return replay_dead_letter_outbox(db, ctx.tenant_id, ctx.user.id, max_events=payload.max_events)


@router.get("/leads/{lead_id}/export")
def dpdp_export_lead_endpoint(
    lead_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    try:
        return export_lead_data(db, ctx.tenant_id, lead_id, ctx.user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/leads/{lead_id}/erase", dependencies=[Depends(rate_limit_workflow)])
def dpdp_erase_lead_endpoint(
    lead_id: str,
    ctx: AuthContext = Depends(require_manager_or_owner),
    db: Session = Depends(get_tenant_db),
):
    try:
        return erase_lead_data(db, ctx.tenant_id, lead_id, ctx.user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
