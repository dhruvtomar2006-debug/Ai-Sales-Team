"""Authentication and tenant registration endpoints."""

import re
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db, set_login_user_context, set_tenant_context
from app.core.dependencies import AuthContext, get_auth_context, get_tenant_db, require_owner
from app.core.rate_limit import rate_limit_auth
from app.core.security import create_access_token, hash_password, verify_password
from app.models import AuditLog, Tenant, TenantMembership, TenantSetting, User
from app.schemas.auth import AddTenantMemberRequest, LoginRequest, RegisterRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["auth"])


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "workspace"
    return base[:80]


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit_auth)])
def register_owner(payload: RegisterRequest, db: Session = Depends(get_db)):
    """Create a new owner user, isolated tenant, default safe settings, and JWT."""
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Email is already registered.")

    base_slug = _slugify(payload.tenant_name)
    slug = base_slug
    counter = 1
    while db.query(Tenant).filter(Tenant.slug == slug).first() is not None:
        counter += 1
        slug = f"{base_slug}-{counter}"

    settings = get_settings()
    tenant = Tenant(name=payload.tenant_name, slug=slug, is_active=True)
    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add_all([tenant, user])
    db.flush()
    set_tenant_context(db, tenant.id)

    membership = TenantMembership(tenant_id=tenant.id, user_id=user.id, role="owner")
    tenant_settings = TenantSetting(
        tenant_id=tenant.id,
        operating_mode=settings.DEFAULT_OPERATING_MODE,
        global_kill_switch=settings.GLOBAL_KILL_SWITCH,
        daily_budget_usd=settings.DEFAULT_DAILY_API_BUDGET_USD,
        monthly_budget_usd=settings.DEFAULT_MONTHLY_API_BUDGET_USD,
        default_country=payload.default_country.upper(),
        default_timezone=payload.default_timezone,
    )
    db.add_all([membership, tenant_settings])
    db.add(
        AuditLog(
            tenant_id=tenant.id,
            actor_type="user",
            actor_id=user.id,
            action="tenant_registered",
            resource_type="tenant",
            resource_id=tenant.id,
            details_json={"email": user.email, "operating_mode": tenant_settings.operating_mode},
        )
    )
    db.commit()

    token = create_access_token(subject=user.id, tenant_id=tenant.id, role="owner")
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        tenant_id=tenant.id,
        role="owner",
    )


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(rate_limit_auth)])
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    """Authenticate user and issue tenant-scoped JWT."""
    user = db.query(User).filter(User.email == payload.email.lower(), User.is_active.is_(True)).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    set_login_user_context(db, user.id)
    membership = db.query(TenantMembership).filter(TenantMembership.user_id == user.id).first()
    if membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No tenant membership found.")

    token = create_access_token(subject=user.id, tenant_id=membership.tenant_id, role=membership.role)
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        tenant_id=membership.tenant_id,
        role=membership.role,
    )


@router.get("/me")
def get_me(ctx: AuthContext = Depends(get_auth_context)):
    """Return active user and tenant identity."""
    return {
        "user_id": ctx.user.id,
        "email": ctx.user.email,
        "full_name": ctx.user.full_name,
        "tenant_id": ctx.tenant_id,
        "role": ctx.role,
    }


@router.post("/members", status_code=status.HTTP_201_CREATED)
def add_tenant_member(
    payload: AddTenantMemberRequest,
    ctx: AuthContext = Depends(require_owner),
    db: Session = Depends(get_tenant_db),
):
    """Add a least-privilege member (owner, manager, human_sdr, viewer) to the active tenant."""
    if db.query(User).filter(User.email == payload.email.lower()).first() is not None:
        raise HTTPException(status_code=409, detail="Email is already registered.")
    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.flush()
    membership = TenantMembership(tenant_id=ctx.tenant_id, user_id=user.id, role=payload.role)
    db.add(membership)
    db.add(
        AuditLog(
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user.id,
            action="tenant_member_added",
            resource_type="tenant_membership",
            resource_id=membership.id,
            details_json={"role": payload.role},
        )
    )
    db.commit()
    return {"user_id": user.id, "tenant_id": ctx.tenant_id, "role": payload.role}
