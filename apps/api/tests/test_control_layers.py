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

    # Default mode is draft_and_approve -> without approval returns needs_approval
    needs_app = client.post(
        "/api/v1/control/can-send",
        headers=headers,
        json={
            "channel": "email",
            "recipient_identifier": "ceo@target.com",
            "country_code": "IN",
            "has_unsubscribe_mechanism": True,
        },
    )
    assert needs_app.status_code == 200
    assert needs_app.json()["decision"] == "needs_approval"
    assert needs_app.json()["allowed"] is False

    # With explicit approval_granted=True, decision is allow
    ok_check = client.post(
        "/api/v1/control/can-send",
        headers=headers,
        json={
            "channel": "email",
            "recipient_identifier": "ceo@target.com",
            "country_code": "IN",
            "has_unsubscribe_mechanism": True,
            "approval_granted": True,
        },
    )
    assert ok_check.status_code == 200
    assert ok_check.json()["decision"] == "allow"
    assert ok_check.json()["allowed"] is True

    # Email without unsubscribe must fail with deny
    no_unsub = client.post(
        "/api/v1/control/can-send",
        headers=headers,
        json={
            "channel": "email",
            "recipient_identifier": "ceo@target.com",
            "has_unsubscribe_mechanism": False,
            "approval_granted": True,
        },
    )
    assert no_unsub.json()["decision"] == "deny"
    assert no_unsub.json()["allowed"] is False

    # Suppressed recipient must be denied
    sup = client.post(
        "/api/v1/control/suppression",
        headers=headers,
        json={"channel": "all", "identifier": "blocked@target.com", "reason": "Unsubscribed"},
    )
    assert sup.status_code == 201
    sup_check = client.post(
        "/api/v1/control/can-send",
        headers=headers,
        json={"channel": "email", "recipient_identifier": "blocked@target.com", "approval_granted": True},
    )
    assert sup_check.json()["decision"] == "deny"
    assert sup_check.json()["allowed"] is False

    # Global emergency kill switch blocks all outbound checks with deny
    ks = client.patch("/api/v1/control/settings", headers=headers, json={"global_kill_switch": True})
    assert ks.status_code == 200
    ks_check = client.post(
        "/api/v1/control/can-send",
        headers=headers,
        json={"channel": "email", "recipient_identifier": "ceo@target.com", "approval_granted": True},
    )
    assert ks_check.json()["decision"] == "deny"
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


def test_whatsapp_without_contact_optin_and_duplicate_suppression_and_budget_cap(client):
    headers = _setup_owner(client)

    # WhatsApp without contact_id must be blocked
    wa_check = client.post(
        "/api/v1/control/can-send",
        headers=headers,
        json={"channel": "whatsapp", "recipient_identifier": "+919876543210", "has_approved_template": True},
    )
    assert wa_check.status_code == 200
    assert wa_check.json()["allowed"] is False

    # Duplicate suppression returns 409 instead of 500
    s1 = client.post(
        "/api/v1/control/suppression",
        headers=headers,
        json={"channel": "email", "identifier": "dup@target.com", "reason": "Opt-out"},
    )
    assert s1.status_code == 201
    s2 = client.post(
        "/api/v1/control/suppression",
        headers=headers,
        json={"channel": "email", "identifier": "dup@target.com", "reason": "Opt-out"},
    )
    assert s2.status_code == 409

    # Paid provider without confirm_paid_tier=true must be rejected
    paid = client.put(
        "/api/v1/providers/credentials",
        headers=headers,
        json={
            "provider_key": "voice",
            "category": "sales_calling",
            "config": {"sid": "x"},
            "is_enabled": True,
            "is_paid_tier": True,
            "confirm_paid_tier": False,
        },
    )
    assert paid.status_code == 400

    # Budget limit check blocks when daily_budget_usd is 0
    zero_budget = client.patch("/api/v1/control/settings", headers=headers, json={"daily_budget_usd": 0.0})
    assert zero_budget.status_code == 200
    from app.control.budget_governor import check_budget_allowance
    from app.core.database import get_session_factory
    me = client.get("/api/v1/auth/me", headers=headers).json()
    db = get_session_factory()()
    try:
        res = check_budget_allowance(db, me["tenant_id"], estimated_additional_usd=0.01)
        assert res.allowed is False
    finally:
        db.close()
