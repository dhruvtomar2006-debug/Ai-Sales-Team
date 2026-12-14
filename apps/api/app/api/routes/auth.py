"""Authentication, Supabase GoTrue integration, HttpOnly cookie + refresh sessions, and tenant registration."""

import re
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
import jwt
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db, set_login_user_context, set_tenant_context
from app.core.dependencies import (
    AUTH_COOKIE_NAME,
    AUTH_REFRESH_COOKIE_NAME,
    AuthContext,
    bearer_scheme,
    decode_request_claims,
    extract_bearer_or_cookie_token,
    get_auth_context,
    get_tenant_db,
    require_owner,
)
from app.core.rate_limit import rate_limit_auth
from app.core.security import (
    create_access_token,
    create_local_refresh_token,
    decode_local_refresh_token,
    hash_password,
    revoke_token,
    verify_password,
)
from app.core.supabase_auth import SupabaseAuthClient, SupabaseAuthError
from app.models import AuditLog, Tenant, TenantMembership, TenantSetting, User
from app.schemas.auth import (
    AddTenantMemberRequest,
    BootstrapWorkspaceRequest,
    LoginRequest,
    RegisterRequest,
    SessionSyncRequest,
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


def _set_auth_cookies(response: Response, access_token: str, refresh_token: Optional[str] = None) -> None:
    settings = get_settings()
    secure = settings.APP_ENV.strip().lower() == "production"
    domain = settings.AUTH_COOKIE_DOMAIN.strip() or None
    session_age = settings.AUTH_REFRESH_TOKEN_EXPIRE_DAYS * 86400

    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=access_token,
        httponly=True,
        samesite="lax",
        secure=secure,
        domain=domain,
        max_age=session_age,
        path="/",
    )
    if refresh_token:
        response.set_cookie(
            key=AUTH_REFRESH_COOKIE_NAME,
            value=refresh_token,
            httponly=True,
            samesite="lax",
            secure=secure,
            domain=domain,
            max_age=session_age,
            path="/api/v1/auth",
        )


def _clear_auth_cookies(response: Response) -> None:
    domain = get_settings().AUTH_COOKIE_DOMAIN.strip() or None
    response.delete_cookie(key=AUTH_COOKIE_NAME, domain=domain, path="/")
    response.delete_cookie(key=AUTH_REFRESH_COOKIE_NAME, domain=domain, path="/api/v1/auth")


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit_auth)])
def register_owner(payload: RegisterRequest, response: Response, db: Session = Depends(get_db)):
    """Create a new owner user, isolated tenant, default safe settings, and HttpOnly session cookies."""
    settings = get_settings()
    settings.validate_auth_configuration()
    provider = settings.AUTH_PROVIDER.strip().lower()

    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Email is already registered.")

    auth_user_id = None
    password_hash = None
    supabase_token = None
    supabase_refresh = None

    if provider == "supabase":
        sb = SupabaseAuthClient()
        try:
            sb.admin_create_user(payload.email, payload.password, payload.full_name)
            sb_session = sb.sign_in_with_password(payload.email, payload.password)
        except SupabaseAuthError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        auth_user_id = sb_session["user"]["id"]
        supabase_token = sb_session["access_token"]
        supabase_refresh = sb_session.get("refresh_token")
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

    if provider == "supabase":
        token = supabase_token
        refresh_tok = supabase_refresh
    else:
        token = create_access_token(subject=user.id, tenant_id=tenant.id, role="owner")
        refresh_tok = create_local_refresh_token(subject=user.id, tenant_id=tenant.id, role="owner")
    _set_auth_cookies(response, token, refresh_tok)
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
        refresh_tok = sb_session.get("refresh_token")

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
        _set_auth_cookies(response, token, refresh_tok)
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
    refresh_tok = create_local_refresh_token(subject=user.id, tenant_id=membership.tenant_id, role=membership.role)
    _set_auth_cookies(response, token, refresh_tok)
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
    payload: Optional[SessionSyncRequest] = Body(default=None),
    ctx: AuthContext = Depends(get_auth_context),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    """Bind HttpOnly access and refresh cookies for a validated Bearer token (e.g., Supabase client session)."""
    token = extract_bearer_or_cookie_token(request, credentials)
    if token:
        _set_auth_cookies(response, token, payload.refresh_token if payload else None)
    return {
        "user_id": ctx.user.id,
        "tenant_id": ctx.tenant_id,
        "role": ctx.role,
        "auth_provider": ctx.auth_mode,
    }


@router.post("/refresh")
def refresh_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """Rotate HttpOnly access & refresh cookies cleanly without re-login."""
    if request.headers.get("X-Requested-With") != "XMLHttpRequest":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF header required for cookie-based session refresh.",
        )
    refresh_tok = request.cookies.get(AUTH_REFRESH_COOKIE_NAME)
    if not refresh_tok:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session missing.")

    settings = get_settings()
    settings.validate_auth_configuration()
    provider = settings.AUTH_PROVIDER.strip().lower()
    old_access = request.cookies.get(AUTH_COOKIE_NAME)

    if provider == "supabase":
        try:
            sb_session = SupabaseAuthClient().refresh_session(refresh_tok)
        except SupabaseAuthError as exc:
            _clear_auth_cookies(response)
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        sb_sub = sb_session["user"]["id"]
        new_access = sb_session["access_token"]
        new_refresh = sb_session.get("refresh_token") or refresh_tok

        user = db.query(User).filter(User.auth_user_id == sb_sub, User.is_active.is_(True)).first()
        if user is None:
            _clear_auth_cookies(response)
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User session invalid.")
        set_login_user_context(db, user.id)
        membership = db.query(TenantMembership).filter(TenantMembership.user_id == user.id).first()
        if membership is None:
            _clear_auth_cookies(response)
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant membership missing.")
        revoke_token(old_access)
        _set_auth_cookies(response, new_access, new_refresh)
        return {
            "user_id": user.id,
            "tenant_id": membership.tenant_id,
            "role": membership.role,
            "auth_provider": "supabase",
            "refreshed": True,
        }

    try:
        claims = decode_local_refresh_token(refresh_tok)
    except (jwt.PyJWTError, RuntimeError) as exc:
        _clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token.") from exc

    user_id = claims.get("sub")
    tenant_id = claims.get("tenant_id")
    if not user_id or not tenant_id:
        _clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed refresh token.")

    set_tenant_context(db, tenant_id)
    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    membership = (
        db.query(TenantMembership)
        .filter(TenantMembership.user_id == user_id, TenantMembership.tenant_id == tenant_id)
        .first()
    )
    if user is None or membership is None:
        _clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session invalid.")

    # Single-use refresh rotation + immediate revocation of prior tokens
    revoke_token(refresh_tok)
    revoke_token(old_access)
    new_access = create_access_token(subject=user.id, tenant_id=tenant_id, role=membership.role)
    new_refresh = create_local_refresh_token(subject=user.id, tenant_id=tenant_id, role=membership.role)
    _set_auth_cookies(response, new_access, new_refresh)
    return {
        "user_id": user.id,
        "tenant_id": tenant_id,
        "role": membership.role,
        "auth_provider": "local_jwt",
        "refreshed": True,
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
        _set_auth_cookies(response, raw_token, payload.refresh_token)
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
    """Revoke tokens, clear HttpOnly access & refresh cookies, and sign out Supabase session."""
    settings = get_settings()
    raw_access = request.cookies.get(AUTH_COOKIE_NAME) or (credentials.credentials if credentials else None)
    raw_refresh = request.cookies.get(AUTH_REFRESH_COOKIE_NAME)
    revoke_token(raw_access)
    revoke_token(raw_refresh)
    _clear_auth_cookies(response)
    if settings.AUTH_PROVIDER.strip().lower() == "supabase" and raw_access:
        SupabaseAuthClient().sign_out(raw_access)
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
