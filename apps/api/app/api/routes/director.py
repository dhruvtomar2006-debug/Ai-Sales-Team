"""Central AI Sales Director endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.control.director import generate_daily_sales_plan, parse_director_command
from app.control.monitoring import write_audit_log
from app.core.dependencies import AuthContext, get_auth_context, get_tenant_db, require_operator
from app.schemas.control import DirectorCommandRequest

router = APIRouter(prefix="/director", tags=["director"])


@router.post("/command")
def handle_director_command(
    payload: DirectorCommandRequest,
    ctx: AuthContext = Depends(require_operator),
    db: Session = Depends(get_tenant_db),
):
    """Parse natural-language command into structured parameters & department delegation plan."""
    plan = parse_director_command(payload.command, db, ctx.tenant_id)
    write_audit_log(
        db,
        ctx.tenant_id,
        "user",
        ctx.user.id,
        "director_command_parsed",
        "director",
        None,
        {"intent": plan.get("intent"), "missing_count": len(plan.get("missing_information", []))},
    )
    return plan


@router.get("/daily-plan")
def get_daily_plan(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """Return daily sales operating plan based on real database counts."""
    return generate_daily_sales_plan(db, ctx.tenant_id)
