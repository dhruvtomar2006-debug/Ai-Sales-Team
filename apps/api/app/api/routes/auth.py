"""Authentication, Supabase GoTrue integration, HttpOnly cookie sessions, and tenant registration."""

import re
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db, set_login_user_context, set_tenant_context
from app.core.dependencies import (
    AUTH_COOKIE_NAME,
    AuthContext,
    bearer_scheme,
    decode_request_claims,
    extract_bearer_or_cookie_token,
    get_auth_context,
    get_tenant_db,
    require_owner,
)
from app.core.rate_limit import rate_limit_auth
from app.core.security import create_access_token, hash_password, verify_password
from app.core.supabase_auth import SupabaseAuthClient, SupabaseAuthError
from app.models import AuditLog, Tenant, TenantMembership, TenantSetting, User
from app.schemas.auth import (
    AddTenantMemberRequest,
    BootstrapWorkspaceRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "workspace"
    return base[:80]


def _unique_slug(db: Session, tenant_name: str) -> str:
    base_slug = _slugify(tenant_name)
    slug = base_slug
    counter = 1
    while db.query(Tenant).filter(Tenant.slug == slug).first() is not None:
        counter += 1
        slug = f"{base_slug}-{counter}"
    return slug


def _set_auth_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    secure = settings.APP_ENV.strip().lower() == "production"
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=secure,
        max_age=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )


def _clear_auth_cookie(response: Response) -> None:
    response.delete_cookie(key=AUTH_COOKIE_NAME, path="/")


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit_auth)])
def register_owner(payload: RegisterRequest, response: Response, db: Session = Depends(get_db)):
    """Create a new owner user, isolated tenant, default safe settings, and session cookie/token."""
    settings = get_settings()
    settings.validate_auth_configuration()
    provider = settings.AUTH_PROVIDER.strip().lower()

    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Email is already registered.")

    auth_user_id = None
    password_hash = None
    supabase_token = None

    if provider == "supabase":
        sb = SupabaseAuthClient()
        try:
            sb.admin_create_user(payload.email, payload.password, payload.full_name)
            sb_session = sb.sign_in_with_password(payload.email, payload.password)
        except SupabaseAuthError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        auth_user_id = sb_session["user"]["id"]
        supabase_token = sb_session["access_token"]
    else:
        password_hash = hash_password(payload.password)

    tenant = Tenant(name=payload.tenant_name, slug=_unique_slug(db, payload.tenant_name), is_active=True)
    user = User(
        auth_user_id=auth_user_id,
        email=payload.email.lower(),
        full_name=payload.full_name,
        password_hash=password_hash,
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
            details_json={"email": user.email, "operating_mode": tenant_settings.operating_mode, "auth_provider": provider},
        )
    )
    db.commit()

    token = supabase_token if provider == "supabase" else create_access_token(subject=user.id, tenant_id=tenant.id, role="owner")
    _set_auth_cookie(response, token)
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        tenant_id=tenant.id,
        role="owner",
        auth_provider=provider,
    )


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(rate_limit_auth)])
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    """Authenticate user via configured provider (Supabase Auth or dev-only local_jwt)."""
    settings = get_settings()
    settings.validate_auth_configuration()
    provider = settings.AUTH_PROVIDER.strip().lower()

    if provider == "supabase":
        sb = SupabaseAuthClient()
        try:
            sb_session = sb.sign_in_with_password(payload.email, payload.password)
        except SupabaseAuthError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        sb_sub = sb_session["user"]["id"]
        token = sb_session["access_token"]

        user = db.query(User).filter(User.auth_user_id == sb_sub, User.is_active.is_(True)).first()
        if user is None:
            email_user = db.query(User).filter(User.email == payload.email.lower(), User.is_active.is_(True)).first()
            if email_user is not None and email_user.auth_user_id is None:
                email_user.auth_user_id = sb_sub
                db.flush()
                user = email_user
        if user is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No workspace user profile linked to this account.")

        set_login_user_context(db, user.id)
        membership = db.query(TenantMembership).filter(TenantMembership.user_id == user.id).first()
        if membership is None:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No tenant membership found.")
        db.commit()
        _set_auth_cookie(response, token)
        return TokenResponse(
            access_token=token,
            user_id=user.id,
            tenant_id=membership.tenant_id,
            role=membership.role,
            auth_provider="supabase",
        )

    user = db.query(User).filter(User.email == payload.email.lower(), User.is_active.is_(True)).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    set_login_user_context(db, user.id)
    membership = db.query(TenantMembership).filter(TenantMembership.user_id == user.id).first()
    if membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No tenant membership found.")

    token = create_access_token(subject=user.id, tenant_id=membership.tenant_id, role=membership.role)
    _set_auth_cookie(response, token)
    return TokenResponse(
        access_token=token,
        user_id=user.id,
        tenant_id=membership.tenant_id,
        role=membership.role,
        auth_provider="local_jwt",
    )


@router.post("/session")
def sync_session_cookie(
    request: Request,
    response: Response,
    ctx: AuthContext = Depends(get_auth_context),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    """Bind an HttpOnly session cookie for a validated Bearer token (e.g., Supabase client session)."""
    token = extract_bearer_or_cookie_token(request, credentials)
    if token:
        _set_auth_cookie(response, token)
    return {
        "user_id": ctx.user.id,
        "tenant_id": ctx.tenant_id,
        "role": ctx.role,
        "auth_provider": ctx.auth_mode,
    }


@router.post("/bootstrap-workspace", status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit_auth)])
def bootstrap_supabase_workspace(
    payload: BootstrapWorkspaceRequest,
    request: Request,
    response: Response,
    claims: dict = Depends(decode_request_claims),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    """Create a tenant workspace for a newly authenticated Supabase Auth user."""
    if claims.get("_auth_mode") != "supabase":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Workspace bootstrap is only valid for Supabase Auth tokens.")

    sb_sub = claims["sub"]
    email = str(claims.get("email") or "").lower()
    if not email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Verified email claim is required in Supabase token.")

    user = db.query(User).filter((User.auth_user_id == sb_sub) | (User.email == email)).first()
    if user is not None:
        set_login_user_context(db, user.id)
        existing_membership = db.query(TenantMembership).filter(TenantMembership.user_id == user.id).first()
        if existing_membership is not None:
            raise HTTPException(status_code=409, detail="Workspace membership already initialized for this user.")
        if user.auth_user_id is None:
            user.auth_user_id = sb_sub
    else:
        full_name = payload.full_name or (claims.get("user_metadata") or {}).get("full_name") or email.split("@")[0]
        user = User(auth_user_id=sb_sub, email=email, full_name=full_name, password_hash=None, is_active=True)
        db.add(user)
        db.flush()

    settings = get_settings()
    tenant = Tenant(name=payload.tenant_name, slug=_unique_slug(db, payload.tenant_name), is_active=True)
    db.add(tenant)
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
            details_json={"email": user.email, "operating_mode": tenant_settings.operating_mode, "auth_provider": "supabase"},
        )
    )
    db.commit()

    raw_token = extract_bearer_or_cookie_token(request, credentials)
    if raw_token:
        _set_auth_cookie(response, raw_token)
    return {
        "user_id": user.id,
        "tenant_id": tenant.id,
        "role": "owner",
        "auth_provider": "supabase",
    }


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    """Clear HttpOnly session cookie and revoke Supabase session when configured."""
    settings = get_settings()
    raw_token = request.cookies.get(AUTH_COOKIE_NAME) or (credentials.credentials if credentials else None)
    _clear_auth_cookie(response)
    if settings.AUTH_PROVIDER.strip().lower() == "supabase" and raw_token:
        SupabaseAuthClient().sign_out(raw_token)
    return {"status": "logged_out"}


@router.get("/me")
def get_me(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_tenant_db),
):
    """Return active user and tenant identity."""
    tenant = db.query(Tenant).filter(Tenant.id == ctx.tenant_id).first()
    return {
        "user_id": ctx.user.id,
        "email": ctx.user.email,
        "full_name": ctx.user.full_name,
        "tenant_id": ctx.tenant_id,
        "tenant_name": tenant.name if tenant else None,
        "role": ctx.role,
        "auth_provider": ctx.auth_mode,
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

    settings = get_settings()
    provider = settings.AUTH_PROVIDER.strip().lower()
    auth_user_id = None
    password_hash = None

    if provider == "supabase":
        try:
            sb_user = SupabaseAuthClient().admin_create_user(payload.email, payload.password, payload.full_name)
        except SupabaseAuthError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        auth_user_id = sb_user.get("id")
    else:
        password_hash = hash_password(payload.password)

    user = User(
        auth_user_id=auth_user_id,
        email=payload.email.lower(),
        full_name=payload.full_name,
        password_hash=password_hash,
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
            details_json={"role": payload.role, "auth_provider": provider},
        )
    )
    db.commit()
    return {"user_id": user.id, "tenant_id": ctx.tenant_id, "role": payload.role}
