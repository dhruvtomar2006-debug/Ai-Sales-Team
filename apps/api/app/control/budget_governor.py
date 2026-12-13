"""Budget and Rate Governor: daily/monthly spend caps and quota enforcement."""

from dataclasses import dataclass
from datetime import date, datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import AuditLog, CostLedger, DailyUsage, TenantSetting, UsageMetering


@dataclass(frozen=True)
class BudgetCheckResult:
    allowed: bool
    reason: str
    daily_spent_usd: float
    daily_limit_usd: float
    monthly_spent_usd: float
    monthly_limit_usd: float


def check_budget_allowance(
    db: Session,
    tenant_id: str,
    estimated_additional_usd: float = 0.0,
) -> BudgetCheckResult:
    """Verify whether tenant daily and monthly API budgets allow execution."""
    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == tenant_id).first()
    daily_limit = settings.daily_budget_usd if settings else 5.0
    monthly_limit = settings.monthly_budget_usd if settings else 50.0

    today = datetime.now(timezone.utc).date()
    month_start = date(today.year, today.month, 1)

    daily_spent = (
        db.query(func.coalesce(func.sum(DailyUsage.estimated_cost_usd), 0.0))
        .filter(DailyUsage.tenant_id == tenant_id, DailyUsage.usage_date == today)
        .scalar()
        or 0.0
    )
    monthly_spent = (
        db.query(func.coalesce(func.sum(DailyUsage.estimated_cost_usd), 0.0))
        .filter(DailyUsage.tenant_id == tenant_id, DailyUsage.usage_date >= month_start)
        .scalar()
        or 0.0
    )

    if daily_spent + estimated_additional_usd > daily_limit:
        return BudgetCheckResult(
            allowed=False,
            reason="Daily API budget limit reached.",
            daily_spent_usd=float(daily_spent),
            daily_limit_usd=float(daily_limit),
            monthly_spent_usd=float(monthly_spent),
            monthly_limit_usd=float(monthly_limit),
        )
    if monthly_spent + estimated_additional_usd > monthly_limit:
        return BudgetCheckResult(
            allowed=False,
            reason="Monthly API budget limit reached.",
            daily_spent_usd=float(daily_spent),
            daily_limit_usd=float(daily_limit),
            monthly_spent_usd=float(monthly_spent),
            monthly_limit_usd=float(monthly_limit),
        )
    return BudgetCheckResult(
        allowed=True,
        reason="Within configured daily and monthly budget limits.",
        daily_spent_usd=float(daily_spent),
        daily_limit_usd=float(daily_limit),
        monthly_spent_usd=float(monthly_spent),
        monthly_limit_usd=float(monthly_limit),
    )


def record_usage(
    db: Session,
    tenant_id: str,
    provider_key: str,
    operation: str,
    units: int = 1,
    cost_usd: float = 0.0,
    agent_id: str | None = None,
    agent_run_id: str | None = None,
    model: str | None = None,
    input_tokens: int = 0,
    output_tokens: int = 0,
    is_mock: bool = False,
    is_measured: bool = True,
    correlation_id: str | None = None,
) -> None:
    """Record metered provider usage, CostLedger entry, and daily rollup."""
    today = datetime.now(timezone.utc).date()
    db.add(
        UsageMetering(
            tenant_id=tenant_id,
            provider_key=provider_key,
            agent_id=agent_id,
            operation=operation,
            units=units,
            cost_usd=cost_usd,
            is_measured=is_measured,
        )
    )
    db.add(
        CostLedger(
            tenant_id=tenant_id,
            provider_key=provider_key,
            model=model,
            agent_id=agent_id,
            agent_run_id=agent_run_id,
            operation=operation,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            units=units,
            cost_usd=cost_usd,
            is_mock=is_mock,
            is_measured=is_measured,
            correlation_id=correlation_id,
        )
    )
    daily = (
        db.query(DailyUsage)
        .filter(
            DailyUsage.tenant_id == tenant_id,
            DailyUsage.usage_date == today,
            DailyUsage.provider_key == provider_key,
        )
        .first()
    )
    if daily is None:
        db.add(
            DailyUsage(
                tenant_id=tenant_id,
                usage_date=today,
                provider_key=provider_key,
                request_count=units,
                estimated_cost_usd=cost_usd,
            )
        )
    else:
        daily.request_count += units
        daily.estimated_cost_usd += cost_usd
    db.add(
        AuditLog(
            tenant_id=tenant_id,
            actor_type="system",
            actor_id="budget_governor",
            action="usage_recorded",
            resource_type="provider",
            resource_id=provider_key,
            details_json={"operation": operation, "units": units, "cost_usd": cost_usd},
        )
    )
    db.commit()
