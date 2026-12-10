"""Compliance Guard (can_send, kill switch, country rules), Approval Gate & Budget Governor tests."""


def _setup_owner(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "ctrl@example.com",
            "password": "StrongPassword123!",
            "full_name": "Control Owner",
            "tenant_name": "Control Co",
            "default_country": "IN",
            "default_timezone": "Asia/Kolkata",
        },
    )
    assert reg.status_code == 201
    return {"Authorization": f"Bearer {reg.json()['access_token']}"}


def test_can_send_kill_switch_suppression_and_country_rules(client):
    headers = _setup_owner(client)

    # Default mode is draft_and_approve -> email with unsubscribe allowed
    ok_check = client.post(
        "/api/v1/control/can-send",
        headers=headers,
        json={
            "channel": "email",
            "recipient_identifier": "ceo@target.com",
            "country_code": "IN",
            "has_unsubscribe_mechanism": True,
        },
    )
    assert ok_check.status_code == 200
    assert ok_check.json()["allowed"] is True

    # Email without unsubscribe must fail
    no_unsub = client.post(
        "/api/v1/control/can-send",
        headers=headers,
        json={
            "channel": "email",
            "recipient_identifier": "ceo@target.com",
            "has_unsubscribe_mechanism": False,
        },
    )
    assert no_unsub.json()["allowed"] is False

    # Suppressed recipient must be blocked
    sup = client.post(
        "/api/v1/control/suppression",
        headers=headers,
        json={"channel": "all", "identifier": "blocked@target.com", "reason": "Unsubscribed"},
    )
    assert sup.status_code == 201
    sup_check = client.post(
        "/api/v1/control/can-send",
        headers=headers,
        json={"channel": "email", "recipient_identifier": "blocked@target.com"},
    )
    assert sup_check.json()["allowed"] is False

    # Global emergency kill switch blocks all outbound checks
    ks = client.patch("/api/v1/control/settings", headers=headers, json={"global_kill_switch": True})
    assert ks.status_code == 200
    ks_check = client.post(
        "/api/v1/control/can-send",
        headers=headers,
        json={"channel": "email", "recipient_identifier": "ceo@target.com"},
    )
    assert ks_check.json()["allowed"] is False
    assert any("kill switch" in r.lower() for r in ks_check.json()["reasons"])


def test_approval_gate_workflow(client):
    headers = _setup_owner(client)
    camp = client.post(
        "/api/v1/workspace/campaigns",
        headers=headers,
        json={"name": "India SaaS", "instruction_text": "Find 50 SaaS companies in India"},
    )
    assert camp.status_code == 201
    approval_id = camp.json()["approval_request_id"]

    decided = client.post(
        f"/api/v1/control/approvals/{approval_id}/decide",
        headers=headers,
        json={"decision": "approve", "note": "Approved for Phase 1 test"},
    )
    assert decided.status_code == 200
    assert decided.json()["status"] == "approved"
