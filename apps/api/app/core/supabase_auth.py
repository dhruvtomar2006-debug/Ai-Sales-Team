"""Supabase GoTrue authentication verification and REST client."""

from functools import lru_cache
from typing import Any, Dict, Optional

import httpx
import jwt

from app.core.config import get_settings


class SupabaseAuthError(Exception):
    """Raised when Supabase Auth validation or API request fails."""

    def __init__(self, detail: str, status_code: int = 401) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


@lru_cache(maxsize=4)
def _get_jwk_client(jwks_url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(jwks_url)


def verify_supabase_token(token: str) -> Dict[str, Any]:
    """Verify a Supabase Auth JWT via configured SUPABASE_JWT_SECRET or JWKS.

    Never falls back to local JWT secrets.
    """
    settings = get_settings()
    if settings.AUTH_PROVIDER.strip().lower() != "supabase":
        raise SupabaseAuthError("Supabase token verification called outside supabase mode.", status_code=500)

    supabase_url = settings.SUPABASE_URL.strip().rstrip("/")
    jwt_secret = settings.SUPABASE_JWT_SECRET.strip()
    if not jwt_secret and not supabase_url:
        raise SupabaseAuthError("Supabase Auth is not configured on the server.", status_code=503)

    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise SupabaseAuthError("Malformed Supabase authentication token.") from exc

    alg = str(header.get("alg") or "").upper()
    decode_kwargs: Dict[str, Any] = {
        "audience": "authenticated",
        "options": {"require": ["sub", "exp", "aud"]},
    }
    if supabase_url:
        decode_kwargs["issuer"] = f"{supabase_url}/auth/v1"

    try:
        if alg.startswith("HS"):
            if not jwt_secret:
                raise SupabaseAuthError("SUPABASE_JWT_SECRET is required to verify HS256 Supabase tokens.", status_code=503)
            return jwt.decode(token, jwt_secret, algorithms=[alg], **decode_kwargs)

        if alg.startswith(("RS", "ES", "PS")):
            if not supabase_url:
                raise SupabaseAuthError("SUPABASE_URL is required to verify asymmetric Supabase JWKS tokens.", status_code=503)
            jwk_client = _get_jwk_client(f"{supabase_url}/auth/v1/.well-known/jwks.json")
            signing_key = jwk_client.get_signing_key_from_jwt(token).key
            return jwt.decode(token, signing_key, algorithms=[alg], **decode_kwargs)

        raise SupabaseAuthError(f"Unsupported Supabase token algorithm '{alg}'.")
    except SupabaseAuthError:
        raise
    except jwt.PyJWTError as exc:
        raise SupabaseAuthError("Invalid or expired Supabase authentication token.") from exc
    except Exception as exc:
        raise SupabaseAuthError("Unable to verify Supabase token.") from exc


class SupabaseAuthClient:
    """Minimal GoTrue HTTP adapter keeping service-role credentials strictly server-side."""

    def __init__(self, timeout: float = 15.0) -> None:
        settings = get_settings()
        self.base_url = settings.SUPABASE_URL.strip().rstrip("/")
        self.anon_key = settings.SUPABASE_ANON_KEY.strip()
        self.service_role_key = settings.SUPABASE_SERVICE_ROLE_KEY.strip()
        self.timeout = timeout

    def _ensure_client_config(self, require_service_role: bool = False) -> None:
        if not self.base_url or not self.anon_key:
            raise SupabaseAuthError("SUPABASE_URL and SUPABASE_ANON_KEY must be configured.", status_code=503)
        if require_service_role and not self.service_role_key:
            raise SupabaseAuthError("SUPABASE_SERVICE_ROLE_KEY must be configured for server user provisioning.", status_code=503)

    def admin_create_user(self, email: str, password: str, full_name: str) -> Dict[str, Any]:
        """Create a confirmed GoTrue user using server-only SUPABASE_SERVICE_ROLE_KEY."""
        self._ensure_client_config(require_service_role=True)
        url = f"{self.base_url}/auth/v1/admin/users"
        headers = {
            "apikey": self.service_role_key,
            "Authorization": f"Bearer {self.service_role_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "email": email.lower(),
            "password": password,
            "email_confirm": True,
            "user_metadata": {"full_name": full_name},
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(url, headers=headers, json=payload)
        except httpx.HTTPError as exc:
            raise SupabaseAuthError("Unable to reach Supabase Auth service.", status_code=503) from exc

        if resp.status_code in (400, 409, 422):
            detail = resp.json().get("msg") or resp.json().get("message") or "Supabase user registration rejected."
            status_code = 409 if "already" in detail.lower() or "registered" in detail.lower() else 400
            raise SupabaseAuthError(detail, status_code=status_code)
        if resp.status_code >= 400:
            raise SupabaseAuthError("Supabase user provisioning failed.", status_code=502)
        return resp.json()

    def sign_in_with_password(self, email: str, password: str) -> Dict[str, Any]:
        """Authenticate email + password via Supabase GoTrue password grant."""
        self._ensure_client_config(require_service_role=False)
        url = f"{self.base_url}/auth/v1/token"
        headers = {
            "apikey": self.anon_key,
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    url,
                    params={"grant_type": "password"},
                    headers=headers,
                    json={"email": email.lower(), "password": password},
                )
        except httpx.HTTPError as exc:
            raise SupabaseAuthError("Unable to reach Supabase Auth service.", status_code=503) from exc

        if resp.status_code in (400, 401):
            raise SupabaseAuthError("Invalid email or password.", status_code=401)
        if resp.status_code >= 400:
            raise SupabaseAuthError("Supabase authentication failed.", status_code=502)
        data = resp.json()
        if not data.get("access_token") or not data.get("user", {}).get("id"):
            raise SupabaseAuthError("Incomplete session response from Supabase Auth.", status_code=502)
        return data

    def refresh_session(self, refresh_token: str) -> Dict[str, Any]:
        """Exchange a Supabase refresh_token for a rotated access + refresh token pair."""
        self._ensure_client_config(require_service_role=False)
        if not refresh_token:
            raise SupabaseAuthError("Refresh token is required.", status_code=401)
        url = f"{self.base_url}/auth/v1/token"
        headers = {
            "apikey": self.anon_key,
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    url,
                    params={"grant_type": "refresh_token"},
                    headers=headers,
                    json={"refresh_token": refresh_token},
                )
        except httpx.HTTPError as exc:
            raise SupabaseAuthError("Unable to reach Supabase Auth service.", status_code=503) from exc

        if resp.status_code in (400, 401):
            raise SupabaseAuthError("Session expired or refresh token revoked.", status_code=401)
        if resp.status_code >= 400:
            raise SupabaseAuthError("Supabase session refresh failed.", status_code=502)
        data = resp.json()
        if not data.get("access_token") or not data.get("user", {}).get("id"):
            raise SupabaseAuthError("Incomplete refresh response from Supabase Auth.", status_code=502)
        return data

    def sign_out(self, access_token: Optional[str]) -> None:
        """Revoke active Supabase user session when an access token is present."""
        if not access_token or not self.base_url or not self.anon_key:
            return
        url = f"{self.base_url}/auth/v1/logout"
        headers = {
            "apikey": self.anon_key,
            "Authorization": f"Bearer {access_token}",
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                client.post(url, headers=headers)
        except httpx.HTTPError:
            return
