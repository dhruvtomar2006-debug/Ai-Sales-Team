"""Authentication, password hashing, JWT tokens, and credential encryption."""

import base64
import hashlib
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import bcrypt
import jwt
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings
from app.core.supabase_auth import verify_supabase_token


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
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)).timestamp()),
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> Dict[str, Any]:
    """Decode and validate an access token using the configured auth provider.

    Never falls back from Supabase Auth to local JWT secrets.
    """
    settings = get_settings()
    settings.validate_auth_configuration()
    provider = settings.AUTH_PROVIDER.strip().lower()
    if provider == "supabase":
        claims = verify_supabase_token(token)
        claims["_auth_mode"] = "supabase"
        return claims

    claims = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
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
