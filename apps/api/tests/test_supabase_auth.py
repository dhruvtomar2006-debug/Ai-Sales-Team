"""Tests for Supabase Auth verification, fail-closed prod rules, HttpOnly cookie + CSRF, and GoTrue provisioning."""

from datetime import datetime, timedelta, timezone
import json
import os
import uuid

import httpx
import jwt
import pytest

from app.agents.registry import sync_agent_registry_to_db
from app.core.config import get_settings
from app.core.database import Base, get_engine, get_session_factory, reset_db_globals
from app.core.rate_limit import auth_rate_limiter
from app.core.security import decode_access_token
from app.main import create_app
from app.models import User
from conftest import ASGISyncClient

TEST_SB_URL = "https://example-project.supabase.co"
TEST_SB_JWT_SECRET = "supabase-test-jwt-secret-at-least-32-chars-long"


def _mint_supabase_jwt(sub: str, email: str, secret: str = TEST_SB_JWT_SECRET, sb_url: str = TEST_SB_URL) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": sub,
            "email": email,
            "aud": "authenticated",
            "iss": f"{sb_url}/auth/v1",
            "role": "authenticated",
            "jti": str(uuid.uuid4()),
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=30)).timestamp()),
        },
        secret,
        algorithm="HS256",
    )


@pytest.fixture
def supabase_env_client():
    old_vals = {
        k: os.environ.get(k)
        for k in (
            "APP_ENV",
            "AUTH_PROVIDER",
            "SUPABASE_URL",
            "SUPABASE_ANON_KEY",
            "SUPABASE_SERVICE_ROLE_KEY",
            "SUPABASE_JWT_SECRET",
            "DATABASE_URL",
        )
    }
    os.environ["APP_ENV"] = "development"
    os.environ["AUTH_PROVIDER"] = "supabase"
    os.environ["SUPABASE_URL"] = TEST_SB_URL
    os.environ["SUPABASE_ANON_KEY"] = "test-anon-key"
    os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "test-service-role-key"
    os.environ["SUPABASE_JWT_SECRET"] = TEST_SB_JWT_SECRET
    os.environ["DATABASE_URL"] = "sqlite:///./test_supabase_auth.db"

    get_settings.cache_clear()
    auth_rate_limiter.reset()
    reset_db_globals()
    engine = get_engine()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = get_session_factory()()
    try:
        sync_agent_registry_to_db(db)
    finally:
        db.close()

    app = create_app()
    yield ASGISyncClient(app)

    Base.metadata.drop_all(bind=engine)
    reset_db_globals()
    if os.path.exists("./test_supabase_auth.db"):
        os.remove("./test_supabase_auth.db")
    for k, v in old_vals.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    get_settings.cache_clear()


def test_production_forbids_local_jwt_and_never_falls_back(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("AUTH_PROVIDER", "local_jwt")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="local_jwt.*forbidden"):
        get_settings().validate_auth_configuration()

    monkeypatch.setenv("AUTH_PROVIDER", "supabase")
    monkeypatch.setenv("SUPABASE_URL", "")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="requires SUPABASE_JWT_SECRET or SUPABASE_URL"):
        get_settings().validate_auth_configuration()
    get_settings.cache_clear()


def test_supabase_mode_rejects_local_jwt_and_isolates_tenants(supabase_env_client):
    # Mint a fake custom local JWT signed with JWT_SECRET_KEY -> MUST FAIL CLOSED with 401
    fake_local_token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "tenant_id": str(uuid.uuid4()),
            "role": "owner",
            "exp": int((datetime.now(timezone.utc) + timedelta(minutes=15)).timestamp()),
        },
        os.environ["JWT_SECRET_KEY"],
        algorithm="HS256",
    )
    rejected = supabase_env_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {fake_local_token}"})
    assert rejected.status_code == 401

    # Valid Supabase JWT -> bootstrap Tenant A & verify session
    sub_a = str(uuid.uuid4())
    tok_a = _mint_supabase_jwt(sub_a, "owner_a@supabase-test.com")
    boot_a = supabase_env_client.post(
        "/api/v1/auth/bootstrap-workspace",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"tenant_name": "Supabase Tenant A", "full_name": "Owner A"},
    )
    assert boot_a.status_code == 201, boot_a.text
    assert boot_a.json()["auth_provider"] == "supabase"
    cookie_val = boot_a.cookies.get("ai_sales_access_token")
    assert cookie_val == tok_a

    # Verify DB user has auth_user_id set and NO local password hash
    db = get_session_factory()()
    try:
        user_a = db.query(User).filter(User.auth_user_id == sub_a).first()
        assert user_a is not None
        assert user_a.password_hash is None
    finally:
        db.close()

    # Cookie-only GET works, cookie-only POST without X-Requested-With blocked (CSRF), with header succeeds
    me_res = supabase_env_client.get("/api/v1/auth/me", cookies={"ai_sales_access_token": cookie_val})
    assert me_res.status_code == 200
    assert me_res.json()["auth_provider"] == "supabase"
    assert me_res.json()["tenant_name"] == "Supabase Tenant A"

    csrf_fail = supabase_env_client.post(
        "/api/v1/control/suppression",
        cookies={"ai_sales_access_token": cookie_val},
        json={"channel": "email", "identifier": "blocked@example.com", "reason": "opt_out"},
    )
    assert csrf_fail.status_code == 403

    csrf_ok = supabase_env_client.post(
        "/api/v1/control/suppression",
        cookies={"ai_sales_access_token": cookie_val},
        headers={"X-Requested-With": "XMLHttpRequest"},
        json={"channel": "email", "identifier": "blocked@example.com", "reason": "opt_out"},
    )
    assert csrf_ok.status_code == 201

    # Tenant B via Supabase JWT cannot read Tenant A data
    sub_b = str(uuid.uuid4())
    tok_b = _mint_supabase_jwt(sub_b, "owner_b@supabase-test.com")
    boot_b = supabase_env_client.post(
        "/api/v1/auth/bootstrap-workspace",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"tenant_name": "Supabase Tenant B", "full_name": "Owner B"},
    )
    assert boot_b.status_code == 201
    supp_b = supabase_env_client.get("/api/v1/control/suppression", headers={"Authorization": f"Bearer {tok_b}"})
    assert supp_b.status_code == 200
    assert supp_b.json()["items"] == []

    # Decode verification returns _auth_mode == "supabase"
    claims = decode_access_token(tok_a)
    assert claims["_auth_mode"] == "supabase"


def test_supabase_gotrue_register_login_refresh_and_revocation(supabase_env_client, monkeypatch):
    created_users = {}
    active_refresh_tokens = {}

    class _MockResponse:
        def __init__(self, status_code: int, body: dict):
            self.status_code = status_code
            self._body = body

        def json(self):
            return self._body

    class _MockHttpxClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url, headers=None, params=None, json=None):
            if url.endswith("/auth/v1/admin/users"):
                assert headers["Authorization"] == "Bearer test-service-role-key"
                email = json["email"].lower()
                uid = str(uuid.uuid4())
                created_users[email] = {"id": uid, "email": email, "password": json["password"]}
                return _MockResponse(200, {"id": uid, "email": email})
            if url.endswith("/auth/v1/token") and params == {"grant_type": "password"}:
                assert headers["apikey"] == "test-anon-key"
                rec = created_users.get(json["email"].lower())
                if not rec or rec["password"] != json["password"]:
                    return _MockResponse(400, {"error": "invalid_grant"})
                tok = _mint_supabase_jwt(rec["id"], rec["email"])
                rtok = f"sb_refresh_{uuid.uuid4().hex}"
                active_refresh_tokens[rtok] = rec
                return _MockResponse(
                    200,
                    {"access_token": tok, "refresh_token": rtok, "user": {"id": rec["id"], "email": rec["email"]}},
                )
            if url.endswith("/auth/v1/token") and params == {"grant_type": "refresh_token"}:
                assert headers["apikey"] == "test-anon-key"
                rtok = json.get("refresh_token")
                rec = active_refresh_tokens.pop(rtok, None)
                if not rec:
                    return _MockResponse(400, {"error": "invalid_grant"})
                new_tok = _mint_supabase_jwt(rec["id"], rec["email"])
                new_rtok = f"sb_refresh_{uuid.uuid4().hex}"
                active_refresh_tokens[new_rtok] = rec
                return _MockResponse(
                    200,
                    {"access_token": new_tok, "refresh_token": new_rtok, "user": {"id": rec["id"], "email": rec["email"]}},
                )
            if url.endswith("/auth/v1/logout"):
                active_refresh_tokens.clear()
                return _MockResponse(204, {})
            raise AssertionError(f"Unexpected GoTrue URL: {url}")

    monkeypatch.setattr("app.core.supabase_auth.httpx.Client", _MockHttpxClient)

    reg = supabase_env_client.post(
        "/api/v1/auth/register",
        json={
            "email": "sb_owner@example.com",
            "password": "StrongPassword123!",
            "full_name": "SB Owner",
            "tenant_name": "SB Workspace",
        },
    )
    assert reg.status_code == 201, reg.text
    assert reg.json()["auth_provider"] == "supabase"
    token = reg.json()["access_token"]

    # Owner creates human_sdr member via Supabase admin endpoint
    member = supabase_env_client.post(
        "/api/v1/auth/members",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "email": "sb_sdr@example.com",
            "password": "StrongPassword123!",
            "full_name": "SB SDR",
            "role": "human_sdr",
        },
    )
    assert member.status_code == 201, member.text

    # Member logs in through GoTrue password grant -> receives HttpOnly access & refresh cookies
    sdr_login = supabase_env_client.post(
        "/api/v1/auth/login",
        json={"email": "sb_sdr@example.com", "password": "StrongPassword123!"},
    )
    assert sdr_login.status_code == 200
    assert sdr_login.json()["role"] == "human_sdr"
    assert sdr_login.json()["auth_provider"] == "supabase"
    old_access = sdr_login.cookies.get("ai_sales_access_token")
    old_refresh = sdr_login.cookies.get("ai_sales_refresh_token")
    assert old_access and old_refresh

    # CSRF header enforced on /refresh
    assert (
        supabase_env_client.post(
            "/api/v1/auth/refresh",
            cookies={"ai_sales_access_token": old_access, "ai_sales_refresh_token": old_refresh},
        ).status_code
        == 403
    )

    # Valid /refresh rotates both cookies and invalidates old refresh & access tokens
    ref = supabase_env_client.post(
        "/api/v1/auth/refresh",
        headers={"X-Requested-With": "XMLHttpRequest"},
        cookies={"ai_sales_access_token": old_access, "ai_sales_refresh_token": old_refresh},
    )
    assert ref.status_code == 200, ref.text
    assert ref.json()["refreshed"] is True
    new_access = ref.cookies.get("ai_sales_access_token")
    new_refresh = ref.cookies.get("ai_sales_refresh_token")
    assert new_access and new_refresh and new_refresh != old_refresh

    # Reusing rotated old refresh token fails closed with 401
    reused_refresh = supabase_env_client.post(
        "/api/v1/auth/refresh",
        headers={"X-Requested-With": "XMLHttpRequest"},
        cookies={"ai_sales_access_token": old_access, "ai_sales_refresh_token": old_refresh},
    )
    assert reused_refresh.status_code == 401

    # Reusing rotated/revoked old access token returns 401
    assert supabase_env_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old_access}"}).status_code == 401

    # Rotated access cookie works cleanly
    assert supabase_env_client.get("/api/v1/auth/me", cookies={"ai_sales_access_token": new_access}).status_code == 200

    # Logout clears session, calls GoTrue signOut, and revokes Bearer reuse immediately
    out = supabase_env_client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {new_access}"},
        cookies={"ai_sales_access_token": new_access, "ai_sales_refresh_token": new_refresh},
    )
    assert out.status_code == 200
    assert supabase_env_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_access}"}).status_code == 401
