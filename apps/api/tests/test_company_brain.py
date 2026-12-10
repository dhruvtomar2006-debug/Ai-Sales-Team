"""Company Brain ingestion, citation, and tenant isolation tests."""


def test_company_brain_upload_search_and_isolation(client):
    r1 = client.post(
        "/api/v1/auth/register",
        json={
            "email": "brain1@example.com",
            "password": "StrongPassword123!",
            "full_name": "Brain One",
            "tenant_name": "Brain One Co",
        },
    )
    r2 = client.post(
        "/api/v1/auth/register",
        json={
            "email": "brain2@example.com",
            "password": "StrongPassword123!",
            "full_name": "Brain Two",
            "tenant_name": "Brain Two Co",
        },
    )
    h1 = {"Authorization": f"Bearer {r1.json()['access_token']}"}
    h2 = {"Authorization": f"Bearer {r2.json()['access_token']}"}

    upload = client.post(
        "/api/v1/company-brain/documents",
        headers=h1,
        data={"title": "Product Pricing & FAQ", "category": "pricing"},
        files={"file": ("pricing.txt", b"Our AI Automation Suite costs $499/month with 24/7 support.", "text/plain")},
    )
    assert upload.status_code == 201
    assert upload.json()["chunk_count"] >= 1

    search1 = client.post(
        "/api/v1/company-brain/search",
        headers=h1,
        json={"query": "Automation Suite costs"},
    )
    assert search1.status_code == 200
    assert len(search1.json()["results"]) == 1
    assert "company_brain://" in search1.json()["results"][0]["source_reference"]

    # Tenant 2 search must return 0 results
    search2 = client.post(
        "/api/v1/company-brain/search",
        headers=h2,
        json={"query": "Automation Suite costs"},
    )
    assert search2.status_code == 200
    assert search2.json()["results"] == []
