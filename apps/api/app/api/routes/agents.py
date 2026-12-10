"""Departments and 50-agent registry + AgentRuntime inspection endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.agents.registry import AGENT_BY_ID, ALL_50_AGENTS, DEPARTMENTS
from app.core.dependencies import AuthContext, get_auth_context, get_tenant_db
from app.models import AgentRun
from app.runtime.agent_runtime import AgentRuntime
from app.schemas.control import AgentExecuteRequest

router = APIRouter(tags=["agents"])
_runtime = AgentRuntime()


@router.get("/departments")
def list_departments(
    _ctx: AuthContext = Depends(get_auth_context),
):
    """Return all 4 departments with real agent counts and status summaries."""
    summaries = []
    for dept in DEPARTMENTS:
        members = [a for a in ALL_50_AGENTS if a.department == dept["id"]]
        summaries.append(
            {
                **dept,
                "registered_count": len(members),
                "disabled_by_policy_count": sum(1 for m in members if m.implementation_status == "disabled_by_policy"),
                "unconfigured_provider_count": sum(1 for m in members if m.provider_status == "unconfigured"),
                "agents": [
                    {
                        "agent_number": m.agent_number,
                        "id": m.id,
                        "name": m.name,
                        "implementation_status": m.implementation_status,
                        "test_status": m.test_status,
                        "provider_status": m.provider_status,
                    }
                    for m in members
                ],
            }
        )
    return {"total_departments": len(summaries), "total_agents": len(ALL_50_AGENTS), "departments": summaries}


@router.get("/agents")
def list_agents(
    department: Optional[str] = Query(default=None),
    _ctx: AuthContext = Depends(get_auth_context),
):
    """List all 50 specialist agents with honest implementation, test, and provider statuses."""
    items = [a for a in ALL_50_AGENTS if department is None or a.department == department]
    return {
        "total": len(items),
        "items": [
            {
                "agent_number": a.agent_number,
                "id": a.id,
                "name": a.name,
                "department": a.department,
                "responsibilities": a.responsibilities,
                "allowed_tools": a.allowed_tools,
                "trigger_events": a.trigger_events,
                "dependencies": a.dependencies,
                "required_integrations": a.required_integrations,
                "permission_requirements": a.permission_requirements,
                "approval_requirements": a.approval_requirements,
                "implementation_status": a.implementation_status,
                "test_status": a.test_status,
                "provider_status": a.provider_status,
            }
            for a in items
        ],
    }


@router.get("/agents/{agent_id}")
def get_agent_detail(agent_id: str, _ctx: AuthContext = Depends(get_auth_context)):
    """Return full contract schema for one specialist agent."""
    contract = AGENT_BY_ID.get(agent_id)
    if contract is None:
        raise HTTPException(status_code=404, detail="Specialist agent not found.")
    return contract.__dict__


@router.post("/agents/{agent_id}/execute")
def execute_agent(
    agent_id: str,
    payload: AgentExecuteRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """Execute an agent through the guarded AgentRuntime."""
    contract = AGENT_BY_ID.get(agent_id)
    if contract is None:
        raise HTTPException(status_code=404, detail="Specialist agent not found.")
    result = _runtime.execute(
        db=db,
        contract=contract,
        tenant_id=ctx.tenant_id,
        payload=payload.payload,
        requested_tools=payload.requested_tools,
        campaign_id=payload.campaign_id,
        trigger_event=payload.trigger_event,
    )
    return {
        "run_id": result.run_id,
        "agent_id": result.agent_id,
        "status": result.status,
        "output": result.output,
        "error": result.error,
    }


@router.get("/agent-runs")
def list_agent_runs(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """List recent agent execution runs for the active tenant."""
    runs = (
        db.query(AgentRun)
        .filter(AgentRun.tenant_id == ctx.tenant_id)
        .order_by(AgentRun.created_at.desc())
        .limit(50)
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "agent_id": r.agent_id,
                "status": r.status,
                "error_message": r.error_message,
                "created_at": r.created_at.isoformat(),
            }
            for r in runs
        ]
    }
