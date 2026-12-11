"""Verify exact 50-agent registry, 4 departments, and honest capability statuses."""

from app.agents.registry import ALL_50_AGENTS, DEPARTMENTS


def test_exact_department_and_agent_counts():
    assert len(DEPARTMENTS) == 4
    assert len(ALL_50_AGENTS) == 50

    counts = {}
    for a in ALL_50_AGENTS:
        counts[a.department] = counts.get(a.department, 0) + 1

    assert counts == {
        "lead_generation": 13,
        "outreach": 13,
        "sales_calling": 12,
        "crm_operations": 12,
    }


def test_unique_numbers_and_ids_and_required_fields():
    numbers = [a.agent_number for a in ALL_50_AGENTS]
    ids = [a.id for a in ALL_50_AGENTS]
    assert numbers == list(range(1, 51))
    assert len(set(ids)) == 50

    for a in ALL_50_AGENTS:
        assert a.responsibilities
        assert a.instructions
        assert isinstance(a.input_schema, dict)
        assert isinstance(a.output_schema, dict)
        assert isinstance(a.allowed_tools, list)
        assert a.implementation_status in {"registered", "disabled_by_policy"}
        assert a.test_status in {"untested", "blocked"}
        assert a.implementation_status != "implemented"


def test_linkedin_research_marked_disabled_by_policy():
    linkedin = next(a for a in ALL_50_AGENTS if a.id == "linkedin_research")
    assert linkedin.implementation_status == "disabled_by_policy"
    assert linkedin.provider_status == "disabled_by_policy"


def test_agents_api_returns_all_50(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "owner@example.com",
            "password": "StrongPassword123!",
            "full_name": "Owner One",
            "tenant_name": "Acme AI",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    depts = client.get("/api/v1/departments", headers=headers)
    assert depts.status_code == 200
    assert depts.json()["total_departments"] == 4
    assert depts.json()["total_agents"] == 50

    agents = client.get("/api/v1/agents", headers=headers)
    assert agents.status_code == 200
    assert agents.json()["total"] == 50
