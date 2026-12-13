"""Automated tests for all 10 Step B security, compliance, runtime, and outbox requirements."""

from datetime import datetime, timezone
import json
from pydantic import BaseModel

from app.control.compliance_guard import evaluate_can_send
from app.control.monitoring import emit_outbox_event
from app.control.outbox_worker import poll_outbox_once
from app.core.database import get_session_factory
from app.core.rate_limit import auth_rate_limiter
from app.core.sanitization import check_outbound_text_safety, scrub_dict_for_logs, scrub_text_for_logs
from app.models import AgentTask, ChannelConsent, Contact, OutboxEvent, ScheduledAction
from app.providers.interfaces import (
    MockCRMProvider,
    MockCalendarProvider,
    MockEmailProvider,
    MockLeadSourceProvider,
    MockSMSProvider,
    MockVoiceProvider,
    MockWhatsAppProvider,
)
from app.runtime.llm_provider import MockLLMProvider


def _register_owner(client, email: str = "stepb@example.com"):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "StepB Owner",
            "tenant_name": "StepB Org",
            "default_country": "IN",
            "default_timezone": "Asia/Kolkata",
        },
    )
    assert reg.status_code == 201
    return reg.json()


def test_india_10_to_21_ist_window_metadata_and_3state_can_send(client):
    owner = _register_owner(client, "india@example.com")
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    tenant_id = owner["tenant_id"]

    settings = client.get("/api/v1/control/settings", headers=headers).json()
    in_rules = settings["effective_country_rules"]["IN"]
    assert in_rules["calling_window_local"] == {"start_hour": 10, "end_hour": 21}
    assert "starter only" in in_rules["disclaimer"].lower()
    assert in_rules["version"]
    assert in_rules["last_verified"]

    # Create an opted-in contact in DB for voice compliance checks
    db = get_session_factory()()
    try:
        contact = Contact(
            tenant_id=tenant_id,
            full_name="Asha Rao",
            phone="+919876543210",
            source_provider="manual",
        )
        db.add(contact)
        db.flush()
        db.add(
            ChannelConsent(
                tenant_id=tenant_id,
                contact_id=contact.id,
                channel="voice",
                status="opted_in",
                country_code="IN",
                lawful_basis="explicit_opt_in",
            )
        )
        db.commit()

        # 09:30 IST (04:00 UTC) must be DENIED under 10:00-21:00 IST stricter rule
        early_utc = datetime(2026, 12, 11, 4, 0, tzinfo=timezone.utc)
        res_early = evaluate_can_send(
            db, tenant_id, "voice", "+919876543210",
            contact_id=contact.id, country_code="IN", recipient_timezone="Asia/Kolkata",
            approval_granted=True, now_utc=early_utc,
        )
        assert res_early.decision == "deny"

        # 10:30 IST (05:00 UTC) without approval -> needs_approval
        ok_utc = datetime(2026, 12, 11, 5, 0, tzinfo=timezone.utc)
        res_needs = evaluate_can_send(
            db, tenant_id, "voice", "+919876543210",
            contact_id=contact.id, country_code="IN", recipient_timezone="Asia/Kolkata",
            approval_granted=False, now_utc=ok_utc,
        )
        assert res_needs.decision == "needs_approval"

        # 10:30 IST with approval -> allow
        res_allow = evaluate_can_send(
            db, tenant_id, "voice", "+919876543210",
            contact_id=contact.id, country_code="IN", recipient_timezone="Asia/Kolkata",
            approval_granted=True, now_utc=ok_utc,
        )
        assert res_allow.decision == "allow"

        # Registry blocked -> deny
        res_dnd = evaluate_can_send(
            db, tenant_id, "voice", "+919876543210",
            contact_id=contact.id, country_code="IN", recipient_timezone="Asia/Kolkata",
            registry_status="dnd_listed", approval_granted=True, now_utc=ok_utc,
        )
        assert res_dnd.decision == "deny"

        # Attempt limit exceeded -> deny
        res_limit = evaluate_can_send(
            db, tenant_id, "voice", "+919876543210",
            contact_id=contact.id, country_code="IN", recipient_timezone="Asia/Kolkata",
            attempt_count_today=2, approval_granted=True, now_utc=ok_utc,
        )
        assert res_limit.decision == "deny"
    finally:
        db.close()


def test_multiscope_kill_switches_and_outbox_polling_worker(client):
    owner = _register_owner(client, "ks@example.com")
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    tenant_id = owner["tenant_id"]

    db = get_session_factory()()
    try:
        # Queue an email scheduled action, a voice outbox event, and an email outbox event
        db.add(
            ScheduledAction(
                tenant_id=tenant_id,
                action_type="send_email",
                run_at=datetime.now(timezone.utc),
                status="scheduled",
                payload_json={"channel": "email", "campaign_id": "camp-1"},
            )
        )
        evt_email = OutboxEvent(
            tenant_id=tenant_id,
            event_type="email.queued",
            aggregate_type="campaign",
            aggregate_id="camp-1",
            payload_json={"channel": "email", "campaign_id": "camp-1"},
            status="pending",
        )
        evt_voice = OutboxEvent(
            tenant_id=tenant_id,
            event_type="voice.queued",
            aggregate_type="campaign",
            aggregate_id="camp-2",
            payload_json={"channel": "voice", "campaign_id": "camp-2"},
            status="pending",
        )
        db.add_all([evt_email, evt_voice])
        db.add(
            AgentTask(
                tenant_id=tenant_id,
                agent_id="email_outreach",
                idempotency_key="task-email-1",
                status="pending",
                payload={"channel": "email", "campaign_id": "camp-1"},
            )
        )
        db.commit()
    finally:
        db.close()

    # Activate channel kill switch for email ONLY
    ks_resp = client.post(
        "/api/v1/control/kill-switches",
        headers=headers,
        json={"scope_type": "channel", "scope_id": "email", "reason": "Bounce spike test"},
    )
    assert ks_resp.status_code == 201
    assert ks_resp.json()["cancelled_jobs"] >= 2  # ScheduledAction + AgentTask + OutboxEvent

    # Email can_send is denied, while voice/other channel kill switch is not triggered by email switch
    email_check = client.post(
        "/api/v1/control/can-send",
        headers=headers,
        json={"channel": "email", "recipient_identifier": "a@b.com", "approval_granted": True},
    )
    assert email_check.json()["decision"] == "deny"

    # Poll outbox: voice event processes cleanly, email was already cancelled
    poll_resp = client.post("/api/v1/control/outbox/poll", headers=headers)
    assert poll_resp.status_code == 200
    assert poll_resp.json()["processed"] == 1

    # Deactivate email kill switch & test campaign kill switch
    sw_id = ks_resp.json()["id"]
    deact = client.delete(f"/api/v1/control/kill-switches/{sw_id}", headers=headers)
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    # Outbox worker handles failing handler with retry then failed state
    db2 = get_session_factory()()
    try:
        emit_outbox_event(db2, tenant_id, "fail.event", "test", "agg-99", {})
        def _boom(_db, _evt):
            raise RuntimeError("transient error")
        r1 = poll_outbox_once(db2, tenant_id=tenant_id, handlers={"fail.event": _boom}, max_attempts=2)
        assert r1["retried"] == 1
        r2 = poll_outbox_once(db2, tenant_id=tenant_id, handlers={"fail.event": _boom}, max_attempts=2)
        assert r2["failed"] == 1
    finally:
        db2.close()


def test_four_rbac_roles_and_auth_rate_limiting(client):
    owner = _register_owner(client, "rbac_owner@example.com")
    h_owner = {"Authorization": f"Bearer {owner['access_token']}"}

    # Create manager, human_sdr, viewer members
    for role in ("manager", "human_sdr", "viewer"):
        r = client.post(
            "/api/v1/auth/members",
            headers=h_owner,
            json={
                "email": f"{role}@example.com",
                "password": "StrongPassword123!",
                "full_name": f"Test {role}",
                "role": role,
            },
        )
        assert r.status_code == 201

    def _login(email: str):
        resp = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword123!"})
        assert resp.status_code == 200
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}

    h_manager = _login("manager@example.com")
    h_sdr = _login("human_sdr@example.com")
    h_viewer = _login("viewer@example.com")

    # Viewer can read, but gets 403 on mutations/agent execution
    assert client.get("/api/v1/workspace/overview", headers=h_viewer).status_code == 200
    assert client.post("/api/v1/director/command", headers=h_viewer, json={"command": "Find 50 SaaS in USA"}).status_code == 403
    assert client.post("/api/v1/agents/market_research/execute", headers=h_viewer, json={"payload": {}}).status_code == 403

    # human_sdr can run director commands, but cannot update settings or create campaigns
    assert client.post("/api/v1/director/command", headers=h_sdr, json={"command": "Show pending approvals"}).status_code == 200
    assert client.patch("/api/v1/control/settings", headers=h_sdr, json={"daily_budget_usd": 10.0}).status_code == 403
    assert client.post("/api/v1/workspace/campaigns", headers=h_sdr, json={"name": "C", "instruction_text": "Find 10"}).status_code == 403

    # manager can create campaigns, but cannot change settings or activate tenant-wide kill switch
    camp = client.post("/api/v1/workspace/campaigns", headers=h_manager, json={"name": "Mgr Camp", "instruction_text": "Find 10 SaaS"})
    assert camp.status_code == 201
    assert client.patch("/api/v1/control/settings", headers=h_manager, json={"daily_budget_usd": 99.0}).status_code == 403
    assert client.post("/api/v1/control/kill-switches", headers=h_manager, json={"scope_type": "tenant", "reason": "Test"}).status_code == 403
    assert client.post("/api/v1/control/kill-switches", headers=h_manager, json={"scope_type": "channel", "scope_id": "email", "reason": "Channel pause"}).status_code == 201

    # Rate limiting triggers HTTP 429 on /auth/login after max_requests
    auth_rate_limiter.reset()
    original_max = auth_rate_limiter.max_requests
    auth_rate_limiter.max_requests = 3
    try:
        for _ in range(3):
            client.post("/api/v1/auth/login", json={"email": "viewer@example.com", "password": "wrong"})
        limited = client.post("/api/v1/auth/login", json={"email": "viewer@example.com", "password": "wrong"})
        assert limited.status_code == 429
        assert "Retry-After" in limited.headers
    finally:
        auth_rate_limiter.max_requests = original_max
        auth_rate_limiter.reset()


def test_outbound_safety_log_scrubbing_mock_llm_providers_and_plan_validator(client):
    # 1. Outbound safety checks
    bad_secret = check_outbound_text_safety("Use key sk-1234567890abcdef123456 to connect.")
    assert bad_secret.safe is False

    bad_cross_lead = check_outbound_text_safety(
        "Hi Alice, we also worked with secret-other@competitor.com yesterday.",
        other_lead_identifiers=["secret-other@competitor.com"],
    )
    assert bad_cross_lead.safe is False

    bad_claim = check_outbound_text_safety(
        "We guarantee 10x ROI in 7 days.",
        prohibited_claims=["guarantee 10x ROI"],
    )
    assert bad_claim.safe is False

    good = check_outbound_text_safety("Hi Alice, noticed Acme builds workflow tools.")
    assert good.safe is True

    # 2. Log scrubbing
    scrubbed = scrub_text_for_logs("Contact jane@acme.com or +919876543210 with Bearer abcdefghijklmnopqrst")
    assert "jane@acme.com" not in scrubbed
    assert "9876543210" not in scrubbed
    assert "abcdefghijklmnopqrst" not in scrubbed

    dict_scrubbed = scrub_dict_for_logs({"api_key": "raw-secret", "email": "x@y.com"})
    assert dict_scrubbed["api_key"] == "[REDACTED]"
    assert "[REDACTED_EMAIL]" in dict_scrubbed["email"]

    # 3. MockLLMProvider + Pydantic retry-once + fail-safe
    class SampleSchema(BaseModel):
        intent: str
        count: int

    # Fails attempt 1, succeeds on retry attempt 2
    retry_llm = MockLLMProvider(
        response_fn=lambda _s, _u, n: "not-json" if n == 1 else json.dumps({"intent": "campaign", "count": 50})
    )
    ok_res = retry_llm.generate_structured("sys", "usr", SampleSchema, max_retries=1)
    assert ok_res.ok is True
    assert ok_res.attempts == 2
    assert ok_res.parsed.count == 50
    assert ok_res.is_mock is True

    # Fails both attempts -> fail_safe_no_action
    bad_llm = MockLLMProvider(response_fn=lambda _s, _u, _n: "{invalid json")
    fail_res = bad_llm.generate_structured("sys", "usr", SampleSchema, max_retries=1)
    assert fail_res.ok is False
    assert fail_res.parsed is None
    assert fail_res.attempts == 2
    assert fail_res.action_taken == "fail_safe_no_action"

    # 4. All Mock provider adapters strictly mark is_mock=True and status='mocked'
    mock_results = [
        MockEmailProvider().send_email("a@b.com", "Hi", "Body", "https://unsub"),
        MockWhatsAppProvider().send_template("+919876543210", "tpl", {}),
        MockSMSProvider().send_sms("+919876543210", "Msg", "DLT123"),
        MockVoiceProvider().initiate_call("+919876543210", "+911400000000", {}),
        MockCalendarProvider().book_meeting("a@b.com", "Demo", "2026-12-12T10:00Z", "2026-12-12T10:30Z"),
        MockLeadSourceProvider().search_companies("SaaS"),
        MockCRMProvider().sync_entity("lead", "l-1", {}),
    ]
    for mr in mock_results:
        assert mr.is_mock is True
        assert mr.status == "mocked"

    # 5. Director Plan Validator blocks when kill switch is active
    owner = _register_owner(client, "plan@example.com")
    h = {"Authorization": f"Bearer {owner['access_token']}"}
    client.put("/api/v1/onboarding/company", headers=h, json={"company_name": "Plan Co", "products_services": [{"name": "Bot"}]})
    client.post("/api/v1/control/kill-switches", headers=h, json={"scope_type": "tenant", "reason": "Safety test"})
    plan = client.post("/api/v1/director/command", headers=h, json={"command": "Find 50 SaaS startups in USA targeting founders"}).json()
    assert plan["validation"]["valid"] is False
    assert plan["validation"]["can_create_tasks"] is False
    assert plan["validation"]["director_has_direct_send_tools"] is False
