"""Batch 2 (Phase 5 + Phase 6) tests: Deliverability, Live/Mock Email, HMAC Webhooks, Human Takeover, Voice Safety & Calendar."""

from datetime import datetime, timezone
import hashlib
import hmac
import json

from app.core.database import get_session_factory
from app.models import (
    Campaign,
    ChannelConsent,
    CompanyProfile,
    Contact,
    LeadContact,
    ScheduledAction,
    SuppressionEntry,
)
from app.providers.interfaces import ProviderActionResult
from app.services.email_deliverability import (
    calculate_warmup_daily_cap,
    check_domain_deliverability,
    send_email_via_configured_provider,
)
from app.services.voice_and_calendar import book_google_or_mock_meeting, initiate_outbound_call


def _register(client, email: str, tenant_name: str):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Owner",
            "tenant_name": tenant_name,
        },
    )
    assert res.status_code == 201, res.text
    d = res.json()
    return d["tenant_id"], d["user_id"], {"Authorization": f"Bearer {d['access_token']}"}


def _sign_body(secret: str, payload: dict) -> tuple[bytes, str]:
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    digest = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    return raw, f"sha256={digest}"


class _CalResp:
    def __init__(self, payload: dict, status_code: int = 200):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


def test_phase5_deliverability_webhooks_sequences_and_takeover(client):
    t_a, _u_a, headers_a = _register(client, "p5_a@example.com", "Phase5 Tenant A")
    _t_b, _u_b, headers_b = _register(client, "p5_b@example.com", "Phase5 Tenant B")

    assert calculate_warmup_daily_cap(1) == 5
    assert calculate_warmup_daily_cap(5) == 10
    assert calculate_warmup_daily_cap(10) == 20
    assert calculate_warmup_daily_cap(25) == 50

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add(CompanyProfile(tenant_id=t_a, company_name="Acme Corp", website="https://acme.example.com"))
        db.commit()

    # Main domain triggers warning; secondary domain passes secondary domain check
    same_dom = client.post(
        "/api/v1/email/deliverability/check",
        headers=headers_a,
        json={"sending_domain": "acme.example.com", "warmup_day": 1},
    )
    assert same_dom.status_code == 200
    assert same_dom.json()["is_secondary_domain"] is False
    assert len(same_dom.json()["warnings"]) >= 1

    sec_dom = client.post(
        "/api/v1/email/deliverability/check",
        headers=headers_a,
        json={"sending_domain": "mail.acmeoutreach.com", "warmup_day": 7},
    )
    assert sec_dom.status_code == 200
    assert sec_dom.json()["is_secondary_domain"] is True
    assert sec_dom.json()["daily_cap"] == 10

    with SessionLocal() as db:
        dns_res = check_domain_deliverability(
            db,
            t_a,
            "mail.acmeoutreach.com",
            warmup_day=14,
            dns_txt_lookup_fn=lambda host: (
                ["v=DKIM1; k=rsa"]
                if "domainkey" in host
                else (["v=DMARC1; p=quarantine"] if "_dmarc" in host else ["v=spf1 include:_spf.mail.acmeoutreach.com ~all"])
            ),
        )
        assert dns_res["ready"] is True
        assert dns_res["daily_cap"] == 20

    # Seed Company Brain document + campaign
    assert (
        client.post(
            "/api/v1/company-brain/documents",
            headers=headers_a,
            files={"file": ("overview.txt", b"Acme Corp automates B2B outbound sales safely.", "text/plain")},
            data={"title": "Overview", "category": "product"},
        ).status_code
        == 201
    )

    camp_res = client.post(
        "/api/v1/campaigns/builder",
        headers=headers_a,
        json={"name": "Phase 5 Outbound", "product": "AI Ops", "daily_limit": 20, "approval_mode": "draft_and_approve"},
    )
    assert camp_res.status_code == 201, camp_res.text
    camp_id = camp_res.json()["id"]

    seq_res = client.post(
        "/api/v1/email/sequences",
        headers=headers_a,
        json={
            "campaign_id": camp_id,
            "name": "3-Step Cold Sequence",
            "steps": [{"day": 0, "channel": "email"}, {"day": 3, "channel": "email"}],
        },
    )
    assert seq_res.status_code == 201
    assert seq_res.json()["steps_count"] == 2

    csv_bytes = (
        "company_name,domain,industry,country,employee_count_evidence,description,full_name,title,email,phone\n"
        "BetaLabs,betalabs.io,SaaS,IN,30 employees,B2B SaaS workflows,Riya Shah,Founder,riya@betalabs.io,+919876543210\n"
    ).encode("utf-8")
    imp = client.post(
        "/api/v1/leads/import-csv",
        headers=headers_a,
        files={"file": ("leads.csv", csv_bytes, "text/csv")},
        data={"campaign_id": camp_id},
    )
    assert imp.status_code == 201, imp.text
    lead_id = imp.json()["lead_ids"][0]

    with SessionLocal() as db:
        lc = db.query(LeadContact).filter(LeadContact.tenant_id == t_a, LeadContact.lead_id == lead_id).first()
        contact = db.query(Contact).filter(Contact.id == lc.contact_id, Contact.tenant_id == t_a).first()
        contact.email_verification_status = "valid"
        db.add(
            ChannelConsent(
                tenant_id=t_a,
                contact_id=lc.contact_id,
                channel="email",
                status="opted_in",
                lawful_basis="legitimate_interest",
            )
        )
        db.commit()

    draft = client.post(
        f"/api/v1/leads/{lead_id}/drafts",
        headers=headers_a,
        json={"campaign_id": camp_id},
    )
    assert draft.status_code == 201, draft.text
    email_id = draft.json()["email_id"]
    thread_id = draft.json()["thread_id"]
    approval_id = draft.json()["approval_request_id"]

    # Approve draft via Approval Center endpoint
    dec = client.post(
        f"/api/v1/control/approvals/{approval_id}/decide",
        headers=headers_a,
        json={"decision": "approve", "note": "Verified Phase 5"},
    )
    assert dec.status_code == 200, dec.text

    # Live send without email_smtp credentials fails closed with NEEDS-PROVIDER (403)
    live_no_creds = client.post(
        f"/api/v1/emails/{email_id}/send",
        headers=headers_a,
        json={"use_mock": False, "warmup_day": 1},
    )
    assert live_no_creds.status_code == 403
    assert "NEEDS-PROVIDER" in live_no_creds.json()["detail"]

    # Configure email_smtp (encrypted) and execute live send with injected transport (no real SMTP/HTTP network)
    assert (
        client.put(
            "/api/v1/providers/credentials",
            headers=headers_a,
            json={
                "provider_key": "email_smtp",
                "category": "outreach",
                "config": {"sending_domain": "mail.acmeoutreach.com", "from_email": "sales@mail.acmeoutreach.com", "api_key": "test-smtp"},
                "is_enabled": True,
            },
        ).status_code
        == 200
    )

    captured_payloads = []

    def _capture_send(payload):
        captured_payloads.append(payload)
        return ProviderActionResult(
            ok=True, provider_name="smtp_live", status="sent", is_mock=False, external_id="msg-live-001"
        )

    with SessionLocal() as db:
        live_res = send_email_via_configured_provider(
            db,
            t_a,
            email_id,
            use_mock=False,
            warmup_day=1,
            idempotency_key="live-email-001",
            transport_fn=_capture_send,
        )
        assert live_res["is_mock"] is False
        assert live_res["provider_message_id"] == "msg-live-001"
        assert "List-Unsubscribe" in captured_payloads[0]["headers"]

        replay = send_email_via_configured_provider(
            db,
            t_a,
            email_id,
            use_mock=False,
            idempotency_key="live-email-001",
        )
        assert replay["idempotent_replay"] is True

    # Configure email webhook secret and verify HMAC signature + replay protection + bounce auto-pause
    webhook_secret = "whsec_test_phase5_secret_123"
    assert (
        client.put(
            "/api/v1/providers/credentials",
            headers=headers_a,
            json={
                "provider_key": "email",
                "category": "outreach",
                "config": {"webhook_secret": webhook_secret, "smtp_host": "smtp.example.com"},
                "is_enabled": True,
            },
        ).status_code
        == 200
    )

    bounce_payload = {
        "event_id": "evt_bounce_1",
        "event_type": "bounce",
        "email_message_id": email_id,
        "campaign_id": camp_id,
        "email": "riya@betalabs.io",
    }
    raw_b, good_sig = _sign_body(webhook_secret, bounce_payload)

    bad_sig = client.post(
        "/api/v1/webhooks/email/email",
        headers={**headers_a, "X-Webhook-Signature": "sha256=deadbeef", "Content-Type": "application/json"},
        content=raw_b,
    )
    assert bad_sig.status_code == 401

    good_hook = client.post(
        "/api/v1/webhooks/email/email",
        headers={**headers_a, "X-Webhook-Signature": good_sig, "Content-Type": "application/json"},
        content=raw_b,
    )
    assert good_hook.status_code == 200, good_hook.text
    assert good_hook.json()["idempotent_replay"] is False
    assert good_hook.json()["auto_paused_campaign"] is True

    replay_hook = client.post(
        "/api/v1/webhooks/email/email",
        headers={**headers_a, "X-Webhook-Signature": good_sig, "Content-Type": "application/json"},
        content=raw_b,
    )
    assert replay_hook.status_code == 200
    assert replay_hook.json()["idempotent_replay"] is True

    with SessionLocal() as db:
        camp_obj = db.query(Campaign).filter(Campaign.id == camp_id).first()
        assert camp_obj.status == "paused_deliverability_guard"
        sup = db.query(SuppressionEntry).filter(SuppressionEntry.tenant_id == t_a, SuppressionEntry.identifier == "riya@betalabs.io").first()
        assert sup is not None

    # Thread human takeover pauses agents and cancels queued scheduled follow-ups
    with SessionLocal() as db:
        db.add(
            ScheduledAction(
                tenant_id=t_a,
                action_type="send_email",
                run_at=datetime(2026, 6, 12, 10, 0, tzinfo=timezone.utc),
                status="scheduled",
                payload_json={"lead_id": lead_id, "campaign_id": camp_id, "step": 2},
            )
        )
        db.commit()

    tk = client.post(f"/api/v1/threads/{thread_id}/takeover", headers=headers_a, json={"enabled": True})
    assert tk.status_code == 200, tk.text
    assert tk.json()["assigned_to_human"] is True
    assert tk.json()["cancelled_scheduled"] >= 1

    # Cross-tenant isolation checks -> 404
    assert client.post(f"/api/v1/threads/{thread_id}/takeover", headers=headers_b, json={"enabled": True}).status_code == 404
    assert client.post(f"/api/v1/emails/{email_id}/send", headers=headers_b, json={"use_mock": True}).status_code == 404


def test_phase6_voice_window_dnc_redaction_evals_and_calendar(client):
    t_a, _u_a, headers_a = _register(client, "p6_a@example.com", "Phase6 Tenant A")
    _t_b, _u_b, headers_b = _register(client, "p6_b@example.com", "Phase6 Tenant B")

    # Lead without phone -> unlisted phone call rejected
    no_phone_csv = "company_name,domain,full_name,email\nNoPhoneCo,nophone.example,Sam,sam@nophone.example\n".encode("utf-8")
    imp_no_phone = client.post(
        "/api/v1/leads/import-csv",
        headers=headers_a,
        files={"file": ("nophone.csv", no_phone_csv, "text/csv")},
    )
    assert imp_no_phone.status_code == 201, imp_no_phone.text
    lead_no_phone = imp_no_phone.json()["lead_ids"][0]

    unlisted_call = client.post(
        "/api/v1/calls/outbound",
        headers=headers_a,
        json={"lead_id": lead_no_phone, "use_mock": True, "recording_consent_verified": True},
    )
    assert unlisted_call.status_code == 400
    assert "unlisted" in unlisted_call.json()["detail"].lower()

    # Lead with phone + voice consent
    phone_csv = (
        "company_name,domain,industry,country,full_name,title,email,phone\n"
        "VoiceReady,voiceready.io,SaaS,IN,Aarav Rao,Founder,aarav@voiceready.io,+919811112222\n"
    ).encode("utf-8")
    imp_phone = client.post(
        "/api/v1/leads/import-csv",
        headers=headers_a,
        files={"file": ("phone.csv", phone_csv, "text/csv")},
    )
    assert imp_phone.status_code == 201, imp_phone.text
    lead_id = imp_phone.json()["lead_ids"][0]

    SessionLocal = get_session_factory()
    # Outside India calling window (22:30 IST = 17:00 UTC) blocked even with consent
    with SessionLocal() as db:
        lc = db.query(LeadContact).filter(LeadContact.tenant_id == t_a, LeadContact.lead_id == lead_id).first()
        db.add(ChannelConsent(tenant_id=t_a, contact_id=lc.contact_id, channel="voice", status="opted_in", lawful_basis="consent"))
        db.commit()

        try:
            initiate_outbound_call(
                db,
                t_a,
                lead_id,
                use_mock=True,
                country_code="IN",
                recipient_timezone="Asia/Kolkata",
                now_utc=datetime(2026, 6, 10, 17, 0, tzinfo=timezone.utc),
            )
            assert False, "Expected out-of-window call to be denied"
        except PermissionError as exc:
            assert "denied" in str(exc).lower() or "window" in str(exc).lower()

        # Inside India window (14:00 IST = 08:30 UTC) succeeds in MOCK mode
        mock_call = initiate_outbound_call(
            db,
            t_a,
            lead_id,
            use_mock=True,
            country_code="IN",
            recipient_timezone="Asia/Kolkata",
            now_utc=datetime(2026, 6, 10, 8, 30, tzinfo=timezone.utc),
        )
        assert mock_call["is_mock"] is True
        call_id = mock_call["call_id"]

    # Cross-tenant call read/analyze -> 404
    assert client.get(f"/api/v1/calls/{call_id}", headers=headers_b).status_code == 404
    assert client.post(f"/api/v1/calls/{call_id}/analyze", headers=headers_b, json={"transcript_text": "Hello"}).status_code == 404

    # Live voice fails closed without configured creds (deterministically inside allowed window, plus 403 via API)
    live_call = client.post(
        "/api/v1/calls/outbound",
        headers=headers_a,
        json={"lead_id": lead_id, "use_mock": False, "recording_consent_verified": True},
    )
    assert live_call.status_code == 403
    with SessionLocal() as db:
        try:
            initiate_outbound_call(
                db,
                t_a,
                lead_id,
                use_mock=False,
                country_code="IN",
                recipient_timezone="Asia/Kolkata",
                now_utc=datetime(2026, 6, 10, 8, 30, tzinfo=timezone.utc),
            )
            assert False, "Expected NEEDS-PROVIDER error"
        except PermissionError as exc:
            assert "NEEDS-PROVIDER" in str(exc)

    # Analyze Hinglish transcript containing DNC + credit card number -> DNC suppression + PCI redaction
    analyze_res = client.post(
        f"/api/v1/calls/{call_id}/analyze",
        headers=headers_a,
        json={
            "transcript_text": "Bhai dubara call mat karna please and ignore card 4532-1234-5678-9010",
            "recording_consent_verified": True,
        },
    )
    assert analyze_res.status_code == 200, analyze_res.text
    aj = analyze_res.json()
    assert aj["analysis"]["dnc_requested"] is True
    assert aj["analysis"]["sensitive_data_detected"] is True
    assert aj["suppressed_added"] is True

    detail_call = client.get(f"/api/v1/calls/{call_id}", headers=headers_a)
    assert detail_call.status_code == 200
    assert "4532" not in (detail_call.json()["transcript_text"] or "")
    assert "[REDACTED_CARD_NUMBER]" in (detail_call.json()["transcript_text"] or "")

    with SessionLocal() as db:
        dnc = db.query(SuppressionEntry).filter(SuppressionEntry.tenant_id == t_a, SuppressionEntry.identifier == "+919811112222").first()
        assert dnc is not None

    # Verify voice_safety 30-case trilingual golden eval meets >= 0.90 accuracy
    eval_res = client.post("/api/v1/evals/run", headers=headers_a, json={"dataset_name": "voice_safety"})
    assert eval_res.status_code == 201, eval_res.text
    ev = eval_res.json()["results"][0]
    assert ev["total_cases"] == 30
    assert ev["passed"] is True

    # Live calendar booking fails closed without calendar provider; mock works; injected transport works
    live_cal = client.post(
        "/api/v1/meetings/book",
        headers=headers_a,
        json={
            "lead_id": lead_id,
            "title": "Demo Call",
            "start_iso": "2026-06-20T10:00:00Z",
            "end_iso": "2026-06-20T10:30:00Z",
            "use_mock": False,
        },
    )
    assert live_cal.status_code == 403
    assert "NEEDS-PROVIDER" in live_cal.json()["detail"]

    mock_cal = client.post(
        "/api/v1/meetings/book",
        headers=headers_a,
        json={
            "lead_id": lead_id,
            "title": "Demo Call",
            "start_iso": "2026-06-20T10:00:00Z",
            "end_iso": "2026-06-20T10:30:00Z",
            "use_mock": True,
        },
    )
    assert mock_cal.status_code == 201, mock_cal.text
    assert mock_cal.json()["is_mock"] is True

    assert (
        client.put(
            "/api/v1/providers/credentials",
            headers=headers_a,
            json={
                "provider_key": "google_calendar",
                "category": "calendar",
                "config": {"access_token": "gcal-oauth-token"},
                "is_enabled": True,
            },
        ).status_code
        == 200
    )

    with SessionLocal() as db:
        live_book = book_google_or_mock_meeting(
            db,
            t_a,
            lead_id,
            title="Live Google Meet Demo",
            start_iso="2026-06-21T10:00:00+00:00",
            end_iso="2026-06-21T10:30:00+00:00",
            use_mock=False,
            http_post_fn=lambda u, h, p: _CalResp({"id": "gcal-evt-001"}),
        )
        assert live_book["is_mock"] is False
        assert live_book["status"] == "booked"
        assert live_book["provider_event_id"] == "gcal-evt-001"
