"""Authentication, password hashing, JWT tokens, revocation store, and credential encryption."""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
from threading import Lock
from typing import Any, Dict, Optional

import uuid

import bcrypt
import jwt
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings
from app.core.supabase_auth import verify_supabase_token


class _TokenRevocationStore:
    """Thread-safe in-memory revocation denylist keyed by SHA-256 token digest until exp."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._revoked: Dict[str, int] = {}

    def _digest(self, token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def _prune_unlocked(self, now_ts: int) -> None:
        expired = [k for k, exp_ts in self._revoked.items() if exp_ts <= now_ts]
        for k in expired:
            self._revoked.pop(k, None)

    def revoke(self, token: str, exp_ts: Optional[int] = None) -> None:
        if not token:
            return
        now_ts = int(datetime.now(timezone.utc).timestamp())
        ttl_end = exp_ts if exp_ts and exp_ts > now_ts else now_ts + 86400
        digest = self._digest(token)
        with self._lock:
            self._prune_unlocked(now_ts)
            self._revoked[digest] = ttl_end

    def is_revoked(self, token: str) -> bool:
        if not token:
            return False
        now_ts = int(datetime.now(timezone.utc).timestamp())
        digest = self._digest(token)
        with self._lock:
            self._prune_unlocked(now_ts)
            return digest in self._revoked

    def reset(self) -> None:
        with self._lock:
            self._revoked.clear()


token_revocation_store = _TokenRevocationStore()


def revoke_token(token: Optional[str]) -> None:
    """Revoke an access or refresh token immediately until its expiration."""
    if not token:
        return
    exp_ts: Optional[int] = None
    try:
        unverified = jwt.decode(token, options={"verify_signature": False, "verify_exp": False})
        raw_exp = unverified.get("exp")
        if isinstance(raw_exp, (int, float)):
            exp_ts = int(raw_exp)
    except Exception:
        exp_ts = None
    token_revocation_store.revoke(token, exp_ts)


def hash_password(password: str) -> str:
    """Hash a plaintext password with bcrypt."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: Optional[str]) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(subject: str, tenant_id: str, role: str, extra: Optional[Dict[str, Any]] = None) -> str:
    """Mint a local development/test-only HS256 JWT.

    Strictly forbidden when AUTH_PROVIDER != 'local_jwt' or APP_ENV == 'production'.
    """
    settings = get_settings()
    settings.validate_auth_configuration()
    if settings.AUTH_PROVIDER.strip().lower() != "local_jwt":
        raise RuntimeError("Local JWT issuance is disabled when AUTH_PROVIDER is not 'local_jwt'.")

    now = datetime.now(timezone.utc)
    payload: Dict[str, Any] = {
        "sub": subject,
        "tenant_id": tenant_id,
        "role": role,
        "typ": "access",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)).timestamp()),
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_local_refresh_token(subject: str, tenant_id: str, role: str) -> str:
    """Mint a dev/test-only HS256 refresh token strictly isolated to AUTH_PROVIDER='local_jwt'."""
    settings = get_settings()
    settings.validate_auth_configuration()
    if settings.AUTH_PROVIDER.strip().lower() != "local_jwt":
        raise RuntimeError("Local refresh token issuance is disabled outside 'local_jwt'.")

    now = datetime.now(timezone.utc)
    payload: Dict[str, Any] = {
        "sub": subject,
        "tenant_id": tenant_id,
        "role": role,
        "typ": "dev_refresh",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=settings.AUTH_REFRESH_TOKEN_EXPIRE_DAYS)).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_local_refresh_token(token: str) -> Dict[str, Any]:
    """Validate a dev/test-only refresh token and reject revoked/wrong-type tokens."""
    settings = get_settings()
    settings.validate_auth_configuration()
    if settings.AUTH_PROVIDER.strip().lower() != "local_jwt":
        raise RuntimeError("Local refresh validation is disabled outside 'local_jwt'.")
    if token_revocation_store.is_revoked(token):
        raise jwt.InvalidTokenError("Refresh token has been revoked.")
    claims = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    if claims.get("typ") != "dev_refresh":
        raise jwt.InvalidTokenError("Token is not a refresh token.")
    return claims


def decode_access_token(token: str) -> Dict[str, Any]:
    """Decode and validate an access token using the configured auth provider.

    Never falls back from Supabase Auth to local JWT secrets.
    """
    settings = get_settings()
    settings.validate_auth_configuration()
    if token_revocation_store.is_revoked(token):
        raise jwt.InvalidTokenError("Authentication token has been revoked.")

    provider = settings.AUTH_PROVIDER.strip().lower()
    if provider == "supabase":
        claims = verify_supabase_token(token)
        claims["_auth_mode"] = "supabase"
        return claims

    claims = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    if claims.get("typ") == "dev_refresh":
        raise jwt.InvalidTokenError("Refresh token cannot be used as an access token.")
    claims["_auth_mode"] = "local_jwt"
    return claims


def _get_fernet() -> Fernet:
    """Derive a valid 32-byte url-safe Fernet key from configured secret."""
    raw = get_settings().CREDENTIALS_ENCRYPTION_KEY.encode("utf-8")
    digest = hashlib.sha256(raw).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plaintext: str) -> str:
    """Encrypt sensitive provider credentials before persisting to DB."""
    if not plaintext:
        return ""
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt stored provider credentials for authorized runtime execution."""
    if not ciphertext:
        return ""
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt stored credential with current key.") from exc
