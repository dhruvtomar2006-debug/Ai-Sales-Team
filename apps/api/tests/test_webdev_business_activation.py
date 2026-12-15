"""Step 5 First Campaign Simulation: Web Development Services (Hyderabad -> India) using clearly labeled [TEST / MOCK] data."""

from app.core.database import get_session_factory
from app.models import ChannelConsent, Company
from app.services.webdev_activation import audit_company_website_gaps


def _register(client, email: str, tenant_name: str):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Agency Owner",
            "tenant_name": tenant_name,
        },
    )
    assert res.status_code == 201, res.text
    d = res.json()
    return d["tenant_id"], d["user_id"], {"Authorization": f"Bearer {d['access_token']}"}


def test_first_webdev_business_activation_and_hyderabad_simulation(client):
    t_a, _u_a, headers_a = _register(client, "webdev_owner@example.com", "Hyderabad Web Studio [TEST]")
    _t_b, _u_b, headers_b = _register(client, "other_tenant@example.com", "Other Studio")

    # 1. Initial service config never fabricates pricing, delivery timelines, or portfolio samples
    cfg0 = client.get("/api/v1/business/webdev-config", headers=headers_a)
    assert cfg0.status_code == 200
    d0 = cfg0.json()
    assert len(d0["unfilled_owner_fields"]) == 3
    assert d0["catalog"]["portfolio_samples"] == []
    assert d0["catalog"]["testimonials"] == []

    # 2. Load Web Development Business & Hyderabad draft campaign preset
    preset = client.post(
        "/api/v1/business/webdev-preset",
        headers=headers_a,
        json={"company_name": "Deccan Webcraft [TEST]"},
    )
    assert preset.status_code == 201, preset.text
    pj = preset.json()
    camp_id = pj["campaign"]["id"]
    launch_approval_id = pj["campaign"]["approval_request_id"]
    assert pj["campaign"]["status"] == "draft"
    assert launch_approval_id is not None
    assert pj["campaign"]["operating_mode"] == "draft_and_approve"
    assert pj["brain_document"]["chunk_count"] >= 1

    # 3. Owner edits Service Catalog with genuine pricing/timeline/portfolio link -> persists & isolates cleanly
    updated = client.put(
        "/api/v1/business/webdev-config",
        headers=headers_a,
        json={
            "company_name": "Deccan Webcraft [TEST]",
            "website": "https://deccanwebcraft.example.in",
            "pricing_notes": "Owner-approved starter scope starts only after discovery review.",
            "brand_voice": "Consultative, evidence-led, concise",
            "catalog": {
                **d0["catalog"],
                "packages": [
                    {
                        **d0["catalog"]["packages"][0],
                        "pricing_notes": "INR 25,000+ based on scope (owner verified)",
                        "delivery_timeline": "3-4 weeks after content sign-off",
                    },
                    *d0["catalog"]["packages"][1:],
                ],
                "portfolio_samples": ["https://verified-sample-hyd.example.in"],
            },
        },
    )
    assert updated.status_code == 200
    assert updated.json()["unfilled_owner_fields"] == []
    assert client.get("/api/v1/business/webdev-config", headers=headers_b).json()["configured"] is False

    # 4. Import clearly labeled [TEST] Hyderabad prospect businesses (includes duplicate & HTTP/missing-mobile/missing-form gaps)
    csv_bytes = (
        "company_name,domain,industry,country,employee_count_evidence,description,full_name,title,email,phone\n"
        "Charminar Dental Care [TEST],charminardental-test.example.in,Healthcare Clinic,IN,12 staff,Hyderabad dental clinic needing online booking,Dr. Sameer Rao [TEST],Founder,founder@charminardental-test.example.in,+919849000001\n"
        "Charminar Dental Care [TEST],https://www.charminardental-test.example.in,Healthcare Clinic,IN,12 staff,,Dr. Sameer Rao [TEST],Founder,FOUNDER@charminardental-test.example.in,+919849000001\n"
        "Golconda Interiors [TEST],golcondainteriors-test.example.in,Interior Design,IN,18 staff,Hyderabad showroom without WhatsApp inquiry CTA,Kavita Reddy [TEST],Managing Director,kavita@golcondainteriors-test.example.in,+919849000002\n"
    ).encode("utf-8")
    imp = client.post(
        "/api/v1/leads/import-csv",
        headers=headers_a,
        files={"file": ("hyderabad_webdev_test_leads.csv", csv_bytes, "text/csv")},
        data={"campaign_id": camp_id},
    )
    assert imp.status_code == 201, imp.text
    assert imp.json()["created_leads"] == 2
    assert imp.json()["deduplicated_rows"] == 1
    lead_1, lead_2 = imp.json()["lead_ids"]

    # 5. Verifiable Website Gap Audit on company_1 (injected HTTP HTML w/ outdated year & missing mobile viewport/form)
    companies = client.get("/api/v1/workspace/companies", headers=headers_a).json()["items"]
    comp_1_id = companies[0]["id"]
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        comp_1 = db.query(Company).filter(Company.id == comp_1_id, Company.tenant_id == t_a).first()
        comp_1.website = "http://charminardental-test.example.in"
        db.commit()

        gap_res = audit_company_website_gaps(
            db,
            t_a,
            comp_1_id,
            use_mock=False,
            robots_txt_override="User-agent: *\nAllow: /\n",
            html_fetcher=lambda _u: "<html><head><title>Clinic</title></head><body><h1>Welcome</h1><footer>Copyright 2021</footer></body></html>",
        )
        assert "not_using_https" in gap_res["gaps"]
        assert "missing_mobile_viewport" in gap_res["gaps"]
        assert "missing_lead_generation_form" in gap_res["gaps"]
        assert "outdated_footer_year_2021" in gap_res["gaps"]

    # Mock gap audit via API works & cross-tenant fails 404
    api_gap = client.post(f"/api/v1/companies/{companies[1]['id']}/website-gaps", headers=headers_a, json={"use_mock": True})
    assert api_gap.status_code == 200
    assert api_gap.json()["evidence"]["is_mock"] is True
    assert client.post(f"/api/v1/companies/{comp_1_id}/website-gaps", headers=headers_b, json={"use_mock": True}).status_code == 404

    # 6. Qualify campaign leads & build Daily Sales Plan with Day-3 follow-up coverage
    qual = client.post(f"/api/v1/campaigns/{camp_id}/qualify", headers=headers_a, json={"min_score": 40.0})
    assert qual.status_code == 200
    assert qual.json()["qualified_count"] >= 1

    # Opt-in consent for test contact + generate personalized proposal draft grounded in Brain
    contacts = client.get("/api/v1/workspace/contacts", headers=headers_a).json()["items"]
    with SessionLocal() as db:
        for ct in contacts:
            db.add(ChannelConsent(tenant_id=t_a, contact_id=ct["id"], channel="email", status="opted_in", lawful_basis="legitimate_interest"))
        db.commit()

    draft = client.post(f"/api/v1/leads/{lead_1}/drafts", headers=headers_a, json={"campaign_id": camp_id})
    assert draft.status_code == 201, draft.text
    email_id = draft.json()["email_id"]
    thread_id = draft.json()["thread_id"]
    approval_id = draft.json()["approval_request_id"]
    assert draft.json()["is_mock"] is True
    assert draft.json()["brain_citations"]

    # Approve -> MOCK Send -> Simulate Interested Reply -> Book MOCK Meeting -> Verify Deal & Daily Report Separation
    assert client.post(f"/api/v1/control/approvals/{approval_id}/decide", headers=headers_a, json={"decision": "approve"}).status_code == 200
    mock_send = client.post(f"/api/v1/emails/{email_id}/mock-send", headers=headers_a)
    assert mock_send.status_code == 200
    assert mock_send.json()["is_mock"] is True

    sim_reply = client.post(
        f"/api/v1/threads/{thread_id}/simulate-reply",
        headers=headers_a,
        json={"reply_text": "Yes, our clinic needs a mobile redesign and inquiry form. Let's schedule a discovery call this week."},
    )
    assert sim_reply.status_code == 200
    assert sim_reply.json()["category"] in {"Interested", "Positive", "Meeting requested"}

    # Approve campaign launch first (Spec §12 gate) -> activate -> generate daily plan queuing follow-ups
    assert client.post(f"/api/v1/campaigns/{camp_id}/state", headers=headers_a, json={"action": "activate"}).status_code == 403
    assert client.post(f"/api/v1/control/approvals/{launch_approval_id}/decide", headers=headers_a, json={"decision": "approve"}).status_code == 200
    assert client.post(f"/api/v1/campaigns/{camp_id}/state", headers=headers_a, json={"action": "activate"}).status_code == 200
    plan = client.post("/api/v1/planner/daily/generate", headers=headers_a, json={"enqueue_tasks": True})
    assert plan.status_code == 201
    assert len(plan.json()["created_task_ids"]) >= 1

    book = client.post(
        "/api/v1/meetings/book",
        headers=headers_a,
        json={
            "lead_id": lead_1,
            "title": "[TEST] Website Redesign Walkthrough — Charminar Dental Care",
            "start_iso": "2026-12-29T10:00:00Z",
            "end_iso": "2026-12-29T10:30:00Z",
            "use_mock": True,
        },
    )
    assert book.status_code == 201, book.text
    assert book.json()["is_mock"] is True

    rep = client.post("/api/v1/reports/daily/generate", headers=headers_a)
    assert rep.status_code == 201, rep.text
    rj = rep.json()
    assert rj["mock_metrics"]["mock_emails_sent"] >= 1
    assert rj["mock_metrics"]["mock_meetings_booked"] >= 1
    assert rj["mock_metrics"]["mock_deals_created"] >= 1
    assert rj["actual_metrics"]["real_emails_sent"] == 0
    assert rj["actual_metrics"]["real_meetings_booked"] == 0
