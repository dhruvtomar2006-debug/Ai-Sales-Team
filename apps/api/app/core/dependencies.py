"""FastAPI auth, 4-role RBAC enforcement, and tenant-scoped DB dependencies."""

from dataclasses import dataclass
from typing import Callable, Generator, Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from app.core.database import get_session_factory, set_login_user_context, set_tenant_context
from app.core.security import decode_access_token
from app.core.supabase_auth import SupabaseAuthError
from app.models import TenantMembership, User

VALID_ROLES = ("owner", "manager", "human_sdr", "viewer")
AUTH_COOKIE_NAME = "ai_sales_access_token"
AUTH_REFRESH_COOKIE_NAME = "ai_sales_refresh_token"
_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    """Authenticated user + active tenant context."""

    user: User
    tenant_id: str
    role: str
    auth_mode: str = "local_jwt"


def extract_bearer_or_cookie_token(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = None,
) -> Optional[str]:
    """Read token from Bearer header or CSRF-protected HttpOnly session cookie."""
    if credentials and credentials.credentials:
        return credentials.credentials
    cookie_token = request.cookies.get(AUTH_COOKIE_NAME)
    if not cookie_token:
        return None
    if request.method.upper() in _UNSAFE_METHODS:
        if request.headers.get("X-Requested-With") != "XMLHttpRequest":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF header required for cookie-authenticated write operations.",
            )
    return cookie_token


def decode_request_claims(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict:
    """Validate Bearer/cookie token without requiring an existing tenant membership."""
    raw_token = extract_bearer_or_cookie_token(request, credentials)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    try:
        return decode_access_token(raw_token)
    except SupabaseAuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        ) from exc


def get_auth_context(
    request: Request,
    payload: dict = Depends(decode_request_claims),
) -> AuthContext:
    """Verify Supabase or local dev JWT and load active user & tenant membership."""
    auth_mode = payload.get("_auth_mode", "local_jwt")
    subject = payload.get("sub")
    if not subject:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token.")

    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        if auth_mode == "supabase":
            user = db.query(User).filter(User.auth_user_id == subject, User.is_active.is_(True)).first()
            if user is None and payload.get("email"):
                email_match = (
                    db.query(User)
                    .filter(User.email == str(payload["email"]).lower(), User.is_active.is_(True))
                    .first()
                )
                if email_match is not None and email_match.auth_user_id is None:
                    email_match.auth_user_id = subject
                    db.commit()
                    db.refresh(email_match)
                    user = email_match
            if user is None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Workspace membership not initialized for this Supabase account.",
                )

            requested_tenant = (
                payload.get("tenant_id")
                or (payload.get("app_metadata") or {}).get("tenant_id")
                or request.headers.get("X-Tenant-Id")
            )
            set_login_user_context(db, user.id)
            if requested_tenant:
                set_tenant_context(db, requested_tenant)
                membership = (
                    db.query(TenantMembership)
                    .filter(TenantMembership.user_id == user.id, TenantMembership.tenant_id == requested_tenant)
                    .first()
                )
            else:
                membership = db.query(TenantMembership).filter(TenantMembership.user_id == user.id).first()

            if membership is None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Tenant membership does not exist.",
                )
            set_tenant_context(db, membership.tenant_id)
            return AuthContext(user=user, tenant_id=membership.tenant_id, role=membership.role, auth_mode="supabase")

        tenant_id = payload.get("tenant_id")
        if not tenant_id:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token.")
        set_tenant_context(db, tenant_id)
        user = db.query(User).filter(User.id == subject, User.is_active.is_(True)).first()
        if user is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")
        membership = (
            db.query(TenantMembership)
            .filter(TenantMembership.user_id == subject, TenantMembership.tenant_id == tenant_id)
            .first()
        )
        if membership is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Tenant membership does not exist.",
            )
        return AuthContext(user=user, tenant_id=tenant_id, role=membership.role, auth_mode="local_jwt")
    finally:
        db.close()


def get_tenant_db(ctx: AuthContext = Depends(get_auth_context)) -> Generator[Session, None, None]:
    """Provide a DB session with PostgreSQL RLS tenant context enforced."""
    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        set_tenant_context(db, ctx.tenant_id)
        yield db
    finally:
        db.close()


def require_roles(*allowed_roles: str) -> Callable[[AuthContext], AuthContext]:
    """Least-privilege RBAC dependency factory for the 4 canonical roles."""

    def _checker(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if ctx.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{ctx.role}' is not permitted for this action. Required: {', '.join(allowed_roles)}.",
            )
        return ctx

    return _checker


require_owner = require_roles("owner")
require_manager_or_owner = require_roles("owner", "manager")
require_operator = require_roles("owner", "manager", "human_sdr")
