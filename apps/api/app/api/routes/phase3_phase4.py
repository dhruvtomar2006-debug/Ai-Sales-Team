"""Phase 3 & Phase 4 API routes: real lead sources, enrichment, dedup, evals, campaign builder, planner & queues."""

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
from app.models import AgentTask, Campaign, EvalRun, ScheduledAction
from app.providers.lead_sources import discover_and_store_leads, verify_contact_email
from app.schemas.phase3_phase4 import (
    CampaignBuilderRequest,
    CampaignStateRequest,
    CompanyEnrichRequest,
    DailyPlanQueueRequest,
    EvalRunRequest,
    LeadDiscoverRequest,
    VerifyEmailRequest,
)
from app.services.campaign_planner import (
    build_and_queue_daily_plan,
    create_campaign_from_builder,
    execute_scheduler_tick,
    update_campaign_state,
)
from app.services.enrichment import enrich_company_from_website, scan_and_merge_duplicates
from app.services.eval_harness import run_golden_eval_suite

router = APIRouter(tags=["phase3-phase4"])


@router.post("/leads/discover", status_code=201, dependencies=[Depends(rate_limit_workflow)])
def discover_leads_endpoint(
    payload: LeadDiscoverRequest,
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Discover real or explicitly mocked leads via Apollo or Google Places under quota/budget caps."""
    if payload.campaign_id:
        camp = (
            db.query(Campaign)
            .filter(Campaign.id == payload.campaign_id, Campaign.tenant_id == ctx.tenant_id)
            .first()
        )
        if camp is None:
            raise HTTPException(status_code=404, detail="Campaign not found.")
    try:
        return discover_and_store_leads(
            db=db,
            tenant_id=ctx.tenant_id,
            provider=payload.provider,
            query=payload.query,
            location=payload.location,
            limit=payload.limit,
            use_mock=payload.use_mock,
            campaign_id=payload.campaign_id,
            actor_user_id=ctx.user.id,
            daily_credit_cap=payload.daily_credit_cap,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/companies/{company_id}/enrich", dependencies=[Depends(rate_limit_workflow)])
def enrich_company_endpoint(
    company_id: str,
    payload: CompanyEnrichRequest = Body(default_factory=CompanyEnrichRequest),
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Enrich company details and explicitly published contacts respecting robots.txt and SSRF rules."""
    try:
        return enrich_company_from_website(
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
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/contacts/{contact_id}/verify-email", dependencies=[Depends(rate_limit_workflow)])
def verify_contact_email_endpoint(
    contact_id: str,
    payload: VerifyEmailRequest = Body(default_factory=VerifyEmailRequest),
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Verify a contact's email address via mock or authorized provider without guessing."""
    try:
        return verify_contact_email(
            db=db,
            tenant_id=ctx.tenant_id,
            contact_id=contact_id,
            use_mock=payload.use_mock,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/crm/duplicates/scan", dependencies=[Depends(rate_limit_workflow)])
def scan_duplicates_endpoint(
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Scan tenant CRM companies and contacts for duplicates without mutating data."""
    return scan_and_merge_duplicates(db=db, tenant_id=ctx.tenant_id, dry_run=True, actor_user_id=ctx.user.id)


@router.post("/crm/duplicates/merge", dependencies=[Depends(rate_limit_workflow)])
def merge_duplicates_endpoint(
    ctx: AuthContext = Depends(require_manager_or_owner),
    db: Session = Depends(get_tenant_db),
):
    """Deterministically merge duplicate tenant companies/contacts while preserving provenance."""
    return scan_and_merge_duplicates(db=db, tenant_id=ctx.tenant_id, dry_run=False, actor_user_id=ctx.user.id)


@router.post("/evals/run", status_code=201, dependencies=[Depends(rate_limit_workflow)])
def run_evals_endpoint(
    payload: EvalRunRequest = Body(default_factory=EvalRunRequest),
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Run Spec §13 50-example golden evaluation sets and persist EvalRun audit results."""
    try:
        results = run_golden_eval_suite(
            db=db,
            tenant_id=ctx.tenant_id,
            dataset_name=payload.dataset_name,
            actor_user_id=ctx.user.id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"all_passed": all(r["passed"] for r in results), "results": results}


@router.get("/evals")
def list_evals_endpoint(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """List tenant golden evaluation run results."""
    rows = (
        db.query(EvalRun)
        .filter(EvalRun.tenant_id == ctx.tenant_id)
        .order_by(EvalRun.created_at.desc())
        .limit(50)
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "dataset_name": r.dataset_name,
                "agent_id": r.agent_id,
                "prompt_version": r.prompt_version,
                "total_cases": r.total_cases,
                "passed_cases": r.passed_cases,
                "score": r.score,
                "threshold": r.threshold,
                "passed": r.passed,
                "details": r.details_json,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.post("/campaigns/builder", status_code=201, dependencies=[Depends(rate_limit_workflow)])
def campaign_builder_endpoint(
    payload: CampaignBuilderRequest,
    ctx: AuthContext = Depends(require_manager_or_owner),
    db: Session = Depends(get_tenant_db),
):
    """Save a campaign as draft, template, or approval-queued execution plan."""
    try:
        return create_campaign_from_builder(
            db=db,
            tenant_id=ctx.tenant_id,
            user_id=ctx.user.id,
            data=payload.model_dump(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/campaigns/{campaign_id}/state", dependencies=[Depends(rate_limit_workflow)])
def update_campaign_state_endpoint(
    campaign_id: str,
    payload: CampaignStateRequest,
    ctx: AuthContext = Depends(require_manager_or_owner),
    db: Session = Depends(get_tenant_db),
):
    """Activate, pause, resume, or stop a campaign cleanly (cancels queued tasks on pause/stop)."""
    try:
        return update_campaign_state(
            db=db,
            tenant_id=ctx.tenant_id,
            campaign_id=campaign_id,
            action=payload.action,
            user_id=ctx.user.id,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/planner/daily/generate", status_code=201, dependencies=[Depends(rate_limit_workflow)])
def generate_daily_plan_queue_endpoint(
    payload: DailyPlanQueueRequest = Body(default_factory=DailyPlanQueueRequest),
    ctx: AuthContext = Depends(require_manager_or_owner),
    db: Session = Depends(get_tenant_db),
):
    """Run Spec §8 Daily Sales Planner and queue window-safe tasks/schedules across 4 departments."""
    try:
        return build_and_queue_daily_plan(
            db=db,
            tenant_id=ctx.tenant_id,
            user_id=ctx.user.id,
            enqueue_tasks=payload.enqueue_tasks,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/planner/queue")
def get_planner_queue_endpoint(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """Inspect department workload, AgentTask queue, and ScheduledAction execution history."""
    tasks = (
        db.query(AgentTask)
        .filter(AgentTask.tenant_id == ctx.tenant_id)
        .order_by(AgentTask.created_at.desc())
        .limit(100)
        .all()
    )
    schedules = (
        db.query(ScheduledAction)
        .filter(ScheduledAction.tenant_id == ctx.tenant_id)
        .order_by(ScheduledAction.run_at.desc())
        .limit(100)
        .all()
    )
    workload: dict[str, dict[str, int]] = {}
    for t in tasks:
        dept = str((t.payload or {}).get("department") or "unassigned")
        bucket = workload.setdefault(dept, {"pending": 0, "completed": 0, "cancelled": 0})
        if t.status == "pending":
            bucket["pending"] += 1
        elif t.status == "completed":
            bucket["completed"] += 1
        else:
            bucket["cancelled"] += 1

    return {
        "department_workload": workload,
        "tasks": [
            {
                "id": t.id,
                "campaign_id": (t.payload or {}).get("campaign_id"),
                "agent_id": t.agent_id,
                "department": str((t.payload or {}).get("department") or "unassigned"),
                "priority": int((t.payload or {}).get("priority") or 3),
                "status": t.status,
                "created_at": t.created_at.isoformat(),
            }
            for t in tasks
        ],
        "scheduled_actions": [
            {
                "id": s.id,
                "action_type": s.action_type,
                "run_at": s.run_at.isoformat(),
                "status": s.status,
                "payload": s.payload_json,
            }
            for s in schedules
        ],
    }


@router.post("/planner/scheduler/tick", dependencies=[Depends(rate_limit_workflow)])
def run_scheduler_tick_endpoint(
    ctx: AuthContext = Depends(require_manager_or_owner),
    db: Session = Depends(get_tenant_db),
):
    """Execute due ScheduledAction rows under active kill-switch enforcement."""
    return execute_scheduler_tick(db=db, tenant_id=ctx.tenant_id)
