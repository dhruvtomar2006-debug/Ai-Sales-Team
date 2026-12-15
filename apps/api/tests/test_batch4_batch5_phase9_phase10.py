"""Batch 4 & 5 tests: Phase 9 Full-System Pilot Telemetry + Phase 10+ WhatsApp/SMS DLT, Billing & White-Label."""

from app.core.database import get_session_factory
from app.models import ChannelConsent, LeadContact
from app.providers.interfaces import ProviderActionResult
from app.services.phase10_channels_billing import send_whatsapp_or_sms_message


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


def test_phase10_whatsapp_sms_dlt_billing_whitelabel_and_phase9_pilot_kpis(client):
    t_a, _u_a, headers_a = _register(client, "p10_a@example.com", "Phase10 Tenant A")
    _t_b, _u_b, headers_b = _register(client, "p10_b@example.com", "Phase10 Tenant B")

    # Import a lead with phone to obtain contact_id
    csv_bytes = "company_name,domain,industry,country,full_name,title,email,phone\nChannelCo,channelco.in,SaaS,IN,Dev Kapoor,CEO,dev@channelco.in,+919833334444\n".encode("utf-8")
    imp = client.post(
        "/api/v1/leads/import-csv",
        headers=headers_a,
        files={"file": ("channel.csv", csv_bytes, "text/csv")},
    )
    assert imp.status_code == 201
    lead_id = imp.json()["lead_ids"][0]
    contact_id = client.get("/api/v1/workspace/contacts", headers=headers_a).json()["items"][0]["id"]

    # India SMS without DLT template/sender ID fails closed (403)
    no_dlt = client.post(
        "/api/v1/messaging/send",
        headers=headers_a,
        json={
            "contact_id": contact_id,
            "channel": "sms",
            "template_name": "intro_sms",
            "body_text": "Hello from ChannelCo",
            "country_code": "IN",
            "use_mock": True,
        },
    )
    assert no_dlt.status_code == 403
    assert "dlt" in no_dlt.json()["detail"].lower()

    # WhatsApp without explicit contact opt-in fails closed via compliance guard (403)
    no_optin = client.post(
        "/api/v1/messaging/send",
        headers=headers_a,
        json={
            "contact_id": contact_id,
            "channel": "whatsapp",
            "template_name": "discovery_intro_v1",
            "body_text": "Hi Dev, quick intro.",
            "country_code": "IN",
            "use_mock": True,
        },
    )
    assert no_optin.status_code == 403

    # Grant explicit WhatsApp + SMS opt-in consent
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add(ChannelConsent(tenant_id=t_a, contact_id=contact_id, channel="whatsapp", status="opted_in", lawful_basis="consent"))
        db.add(ChannelConsent(tenant_id=t_a, contact_id=contact_id, channel="sms", status="opted_in", lawful_basis="consent"))
        db.commit()

    # Deterministic inside-window (14:00 IST = 08:30 UTC) MOCK WhatsApp & India DLT SMS succeed cleanly
    in_window_utc = __import__("datetime").datetime(2026, 6, 10, 8, 30, tzinfo=__import__("datetime").timezone.utc)
    with SessionLocal() as db:
        wa_mock = send_whatsapp_or_sms_message(
            db,
            t_a,
            contact_id,
            channel="whatsapp",
            template_name="discovery_intro_v1",
            body_text="Hi Dev, quick intro.",
            country_code="IN",
            use_mock=True,
            now_utc=in_window_utc,
        )
        assert wa_mock["is_mock"] is True
        assert wa_mock["status"] == "mock_sent"

        sms_mock = send_whatsapp_or_sms_message(
            db,
            t_a,
            contact_id,
            channel="sms",
            template_name="dlt_intro",
            body_text="Hi Dev, schedule your demo.",
            dlt_template_id="1707169000011122233",
            dlt_sender_id="AISALE",
            country_code="IN",
            use_mock=True,
            now_utc=in_window_utc,
        )
        assert sms_mock["is_mock"] is True

    assert len(client.get("/api/v1/messaging/messages", headers=headers_a).json()["items"]) >= 2

    # Live WhatsApp without creds fails closed (either NEEDS-PROVIDER or outside calling window 403)
    wa_live_no_key = client.post(
        "/api/v1/messaging/send",
        headers=headers_a,
        json={
            "contact_id": contact_id,
            "channel": "whatsapp",
            "template_name": "discovery_intro_v1",
            "body_text": "Hi Dev",
            "country_code": "IN",
            "use_mock": False,
        },
    )
    assert wa_live_no_key.status_code == 403
    with SessionLocal() as db:
        try:
            send_whatsapp_or_sms_message(
                db,
                t_a,
                contact_id,
                channel="whatsapp",
                template_name="discovery_intro_v1",
                body_text="Hi Dev",
                country_code="IN",
                use_mock=False,
                now_utc=in_window_utc,
            )
            assert False, "Expected NEEDS-PROVIDER error"
        except PermissionError as exc:
            assert "NEEDS-PROVIDER" in str(exc)

    # Configured encrypted WhatsApp provider + injected transport sends non-mock
    assert (
        client.put(
            "/api/v1/providers/credentials",
            headers=headers_a,
            json={
                "provider_key": "whatsapp",
                "category": "messaging",
                "config": {"api_endpoint": "https://graph.facebook.com/v19.0/123/messages", "api_key": "wa-token"},
                "is_enabled": True,
            },
        ).status_code
        == 200
    )

    with SessionLocal() as db:
        live_wa = send_whatsapp_or_sms_message(
            db,
            t_a,
            contact_id,
            channel="whatsapp",
            template_name="discovery_intro_v1",
            body_text="Live approved template message.",
            use_mock=False,
            now_utc=__import__("datetime").datetime(2026, 6, 10, 8, 30, tzinfo=__import__("datetime").timezone.utc),
            transport_fn=lambda p: ProviderActionResult(
                ok=True, provider_name="whatsapp_live", status="sent", is_mock=False, external_id="wamid.999"
            ),
        )
        assert live_wa["is_mock"] is False
        assert live_wa["provider_message_id"] == "wamid.999"

    # Cross-tenant isolation: Tenant B sees 0 messages from Tenant A & gets 404 targeting Tenant A contact
    assert client.get("/api/v1/messaging/messages", headers=headers_b).json()["items"] == []
    assert (
        client.post(
            "/api/v1/messaging/send",
            headers=headers_b,
            json={
                "contact_id": contact_id,
                "channel": "whatsapp",
                "template_name": "intro",
                "body_text": "Hello",
                "use_mock": True,
            },
        ).status_code
        == 404
    )

    # Plan & White-Label Branding foundations
    pb_init = client.get("/api/v1/tenant/plan-branding", headers=headers_a)
    assert pb_init.status_code == 200
    assert pb_init.json()["plan_key"] == "free"

    # Paid upgrade without confirm_paid_upgrade rejected (403)
    assert client.patch("/api/v1/tenant/plan", headers=headers_a, json={"plan_key": "starter_pilot", "confirm_paid_upgrade": False}).status_code == 403
    ok_plan = client.patch("/api/v1/tenant/plan", headers=headers_a, json={"plan_key": "starter_pilot", "confirm_paid_upgrade": True})
    assert ok_plan.status_code == 200
    assert ok_plan.json()["plan_key"] == "starter_pilot"

    # White-label branding update scoped strictly to Tenant A
    br = client.patch(
        "/api/v1/tenant/branding",
        headers=headers_a,
        json={"brand_name": "Acme RevOps AI", "primary_color": "#1e293b", "custom_domain": "sales.acme.io", "white_label_enabled": True},
    )
    assert br.status_code == 200
    assert br.json()["branding"]["brand_name"] == "Acme RevOps AI"
    assert client.get("/api/v1/tenant/plan-branding", headers=headers_b).json()["branding"]["white_label_enabled"] is False

    # Phase 9 Spec §18 Pilot KPIs endpoint separates real vs mock + reports cost_per_real_meeting unavailable honestly
    kpi = client.get("/api/v1/pilot/kpis", headers=headers_a)
    assert kpi.status_code == 200, kpi.text
    kd = kpi.json()
    assert kd["actual_metrics"]["leads_total"] == 1
    assert kd["actual_metrics"]["real_meetings_booked"] == 0
    assert kd["actual_metrics"]["cost_per_real_meeting_usd"] is None
    assert kd["deliverability_health"]["within_bounce_target_lt_3pct"] is True
    assert kd["unavailable_metrics"]
