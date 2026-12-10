"""Authentication, credential encryption, and cross-tenant isolation tests."""

from app.core.security import decrypt_secret, encrypt_secret


def _register(client, email: str, tenant_name: str):
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Test Owner",
            "tenant_name": tenant_name,
        },
    )
    assert resp.status_code == 201
    return resp.json()


def test_auth_flow_and_cross_tenant_isolation(client):
    t1 = _register(client, "alpha@example.com", "Alpha Corp")
    t2 = _register(client, "beta@example.com", "Beta Corp")

    h1 = {"Authorization": f"Bearer {t1['access_token']}"}
    h2 = {"Authorization": f"Bearer {t2['access_token']}"}

    # Tenant 1 updates company profile and creates a campaign draft
    up = client.put(
        "/api/v1/onboarding/company",
        headers=h1,
        json={"company_name": "Alpha Corp", "industry": "SaaS", "products_services": [{"name": "AlphaBot"}]},
    )
    assert up.status_code == 200

    camp = client.post(
        "/api/v1/workspace/campaigns",
        headers=h1,
        json={"name": "Alpha US SaaS", "instruction_text": "Find 50 SaaS founders in USA"},
    )
    assert camp.status_code == 201

    # Tenant 2 must NOT see Tenant 1's company profile, campaigns, or approvals
    t2_profile = client.get("/api/v1/onboarding/company", headers=h2).json()
    assert t2_profile["onboarded"] is False

    t2_campaigns = client.get("/api/v1/workspace/campaigns", headers=h2).json()
    assert t2_campaigns["items"] == []

    t2_approvals = client.get("/api/v1/control/approvals", headers=h2).json()
    assert t2_approvals["items"] == []

    # Unauthenticated requests must fail
    assert client.get("/api/v1/workspace/overview").status_code == 401


def test_credential_encryption_roundtrip_and_never_exposed(client):
    secret = '{"api_key": "super-secret-apollo-key"}'
    cipher = encrypt_secret(secret)
    assert "super-secret-apollo-key" not in cipher
    assert decrypt_secret(cipher) == secret

    t1 = _register(client, "sec@example.com", "Secure Co")
    h1 = {"Authorization": f"Bearer {t1['access_token']}"}

    saved = client.put(
        "/api/v1/providers/credentials",
        headers=h1,
        json={
            "provider_key": "apollo",
            "category": "lead_generation",
            "config": {"api_key": "secret-123"},
            "is_enabled": True,
            "is_paid_tier": False,
        },
    )
    assert saved.status_code == 200
    listed = client.get("/api/v1/providers", headers=h1).text
    assert "secret-123" not in listed
