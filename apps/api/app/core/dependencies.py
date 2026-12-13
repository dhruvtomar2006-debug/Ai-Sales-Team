"""FastAPI auth, 4-role RBAC enforcement, and tenant-scoped DB dependencies."""

from dataclasses import dataclass
from typing import Callable, Generator

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from app.core.database import get_session_factory, set_tenant_context
from app.core.security import decode_access_token
from app.models import TenantMembership, User

VALID_ROLES = ("owner", "manager", "human_sdr", "viewer")

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    """Authenticated user + active tenant context."""

    user: User
    tenant_id: str
    role: str


def get_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AuthContext:
    """Verify JWT bearer token and load active user & membership."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        ) from exc

    user_id = payload.get("sub")
    tenant_id = payload.get("tenant_id")
    if not user_id or not tenant_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token.")

    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        set_tenant_context(db, tenant_id)
        user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
        if user is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")
        membership = (
            db.query(TenantMembership)
            .filter(TenantMembership.user_id == user_id, TenantMembership.tenant_id == tenant_id)
            .first()
        )
        if membership is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Tenant membership does not exist.",
            )
        return AuthContext(user=user, tenant_id=tenant_id, role=membership.role)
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
