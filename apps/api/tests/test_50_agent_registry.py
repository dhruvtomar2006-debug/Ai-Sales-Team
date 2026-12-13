"""Verify exact 50-agent registry, 4 Department Managers, Spec v2 §3 statuses, and prompt-injection tool boundaries."""

from app.agents.registry import ALL_50_AGENTS, DEPARTMENT_MANAGERS, DEPARTMENTS


def test_exact_department_managers_and_agent_counts():
    assert len(DEPARTMENTS) == 4
    assert len(DEPARTMENT_MANAGERS) == 4
    assert all(m["counted_in_50"] is False for m in DEPARTMENT_MANAGERS)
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


def test_unique_numbers_and_spec_v2_fields_and_statuses():
    numbers = [a.agent_number for a in ALL_50_AGENTS]
    ids = [a.id for a in ALL_50_AGENTS]
    assert numbers == list(range(1, 51))
    assert len(set(ids)) == 50

    status_counts = {}
    for a in ALL_50_AGENTS:
        assert a.responsibilities
        assert a.instructions
        assert "[Department Policy v1.0.0]" in a.instructions
        assert isinstance(a.input_schema, dict)
        assert isinstance(a.output_schema, dict)
        assert isinstance(a.allowed_tools, list)
        assert isinstance(a.emitted_events, list)
        assert a.model
        assert isinstance(a.rate_limit, dict)
        assert a.prompt_version == "v1.0.0"
        assert isinstance(a.usage_counters, dict)
        assert a.status in {"ACTIVE", "MOCK-ONLY", "NEEDS-PROVIDER", "DISABLED-BY-POLICY"}
        assert a.implementation_status in {"registered", "disabled_by_policy"}
        assert a.test_status in {"untested", "blocked"}
        assert a.implementation_status != "implemented"
        status_counts[a.status] = status_counts.get(a.status, 0) + 1

    assert status_counts == {
        "ACTIVE": 32,
        "MOCK-ONLY": 6,
        "NEEDS-PROVIDER": 7,
        "DISABLED-BY-POLICY": 5,
    }


def test_disabled_by_policy_and_lead_reader_tool_restrictions():
    policy_disabled = {a.id for a in ALL_50_AGENTS if a.status == "DISABLED-BY-POLICY"}
    assert policy_disabled == {
        "linkedin_research",
        "instagram_research",
        "facebook_research",
        "linkedin_outreach",
        "social_engagement",
    }
    for agent_id in policy_disabled:
        a = next(x for x in ALL_50_AGENTS if x.id == agent_id)
        assert a.implementation_status == "disabled_by_policy"
        assert a.test_status == "blocked"

    # Spec §5: Agents reading untrusted lead content must have zero send/export/admin tools
    forbidden_prefixes = ("email.send", "whatsapp.", "sms.", "voice.initiate", "export.", "admin.")
    for reader_id in ("company_enrichment", "personalization", "reply_classification"):
        reader = next(x for x in ALL_50_AGENTS if x.id == reader_id)
        for tool in reader.allowed_tools:
            assert not tool.startswith(forbidden_prefixes), f"{reader_id} must not have tool {tool}"


def test_agents_api_returns_all_50_and_4_managers(client):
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
    assert depts.json()["total_department_managers"] == 4
    assert depts.json()["total_agents"] == 50

    agents = client.get("/api/v1/agents", headers=headers)
    assert agents.status_code == 200
    assert agents.json()["total"] == 50

    disabled = client.get("/api/v1/agents?status=DISABLED-BY-POLICY", headers=headers)
    assert disabled.status_code == 200
    assert disabled.json()["total"] == 5
