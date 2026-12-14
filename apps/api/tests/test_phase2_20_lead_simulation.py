"""Spec v2 §16 & §17 exit test: Full 20-lead Phase 2 end-to-end mock simulation."""


def test_phase2_20_mock_leads_full_simulation(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "sim20_owner@example.com",
            "password": "StrongPassword123!",
            "full_name": "Sim Owner",
            "tenant_name": "Sim20 Corp",
        },
    )
    assert reg.status_code == 201, reg.text
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # 1. Onboarding + Company Brain
    assert (
        client.put(
            "/api/v1/onboarding/company",
            headers=headers,
            json={
                "company_name": "Sim20 AI",
                "industry": "AI Automation",
                "value_propositions": ["Automated B2B workflow orchestration"],
                "prohibited_claims": ["guaranteed overnight millions"],
            },
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/company-brain/documents",
            headers=headers,
            files={"file": ("sim_brain.txt", b"Sim20 AI automates compliant B2B outreach.", "text/plain")},
            data={"title": "Sim20 Overview", "category": "product"},
        ).status_code
        == 201
    )

    # 2. Create Campaign & Approve
    camp = client.post(
        "/api/v1/workspace/campaigns",
        headers=headers,
        json={
            "name": "20-Lead Mock Simulation",
            "instruction_text": "Run 20-lead mock vertical slice simulation in India",
            "target_lead_count": 20,
            "channels": ["email"],
        },
    )
    assert camp.status_code == 201
    camp_id = camp.json()["id"]

    # 3. Import 20 mock leads via CSV (mix of complete ICP leads + sparse leads + 1 opt-out target)
    csv_lines = [
        "company_name,domain,industry,country,employee_count_evidence,description,full_name,title,email"
    ]
    for i in range(1, 16):
        csv_lines.append(
            f"MockSaaS{i},mocksaas{i}.io,AI Automation SaaS,IN,30 employees,Needs AI automation,Founder {i},Founder,founder{i}@mocksaas{i}.io"
        )
    for i in range(16, 21):
        csv_lines.append(
            f"SparseCo{i},sparse{i}.in,,IN,,,,Contact {i},contact{i}@sparse{i}.in"
        )
    csv_bytes = ("\n".join(csv_lines) + "\n").encode("utf-8")

    imp = client.post(
        "/api/v1/leads/import-csv",
        headers=headers,
        files={"file": ("twenty_leads.csv", csv_bytes, "text/csv")},
        data={"campaign_id": camp_id},
    )
    assert imp.status_code == 201, imp.text
    imp_data = imp.json()
    assert imp_data["total_rows"] == 20
    assert imp_data["created_leads"] == 20
    assert len(imp_data["lead_ids"]) == 20

    # 4. Qualify all 20 campaign leads
    qual = client.post(
        f"/api/v1/campaigns/{camp_id}/qualify",
        headers=headers,
        json={"min_score": 50.0},
    )
    assert qual.status_code == 200, qual.text
    assert qual.json()["total_evaluated"] == 20
    assert qual.json()["qualified_count"] == 15

    qualified_ids = [r["lead_id"] for r in qual.json()["results"] if r["qualified"]]

    # 5. Draft + Approve + Mock Send for first 4 qualified leads
    threads = []
    for lead_id in qualified_ids[:4]:
        d = client.post(f"/api/v1/leads/{lead_id}/drafts", headers=headers, json={"campaign_id": camp_id})
        assert d.status_code == 201, d.text
        draft_data = d.json()
        app = client.post(
            f"/api/v1/control/approvals/{draft_data['approval_request_id']}/decide",
            headers=headers,
            json={"decision": "approve", "execute_mock": True},
        )
        assert app.status_code == 200, app.text
        assert app.json()["mock_execution"]["status"] == "mock_sent"
        threads.append((lead_id, draft_data["thread_id"]))

    # 6. Simulate replies across leads: 1 meeting request, 1 interested, 1 objection, 1 unsubscribe
    r1 = client.post(
        f"/api/v1/threads/{threads[0][1]}/simulate-reply",
        headers=headers,
        json={"reply_text": "Yes, please schedule a demo call Tuesday!"},
    )
    assert r1.status_code == 200 and r1.json()["category"] == "Meeting requested"

    r2 = client.post(
        f"/api/v1/threads/{threads[1][1]}/simulate-reply",
        headers=headers,
        json={"reply_text": "Interested, tell me more about your automation workflow."},
    )
    assert r2.status_code == 200 and r2.json()["category"] == "Interested"

    r3 = client.post(
        f"/api/v1/threads/{threads[2][1]}/simulate-reply",
        headers=headers,
        json={"reply_text": "Looks interesting but currently too expensive for our budget."},
    )
    assert r3.status_code == 200 and r3.json()["category"] == "Objection"

    r4 = client.post(
        f"/api/v1/threads/{threads[3][1]}/simulate-reply",
        headers=headers,
        json={"reply_text": "Please unsubscribe me immediately."},
    )
    assert r4.status_code == 200 and r4.json()["category"] == "Unsubscribe" and r4.json()["suppressed_added"] is True

    # 7. Mock Meeting Booking & CRM update
    book = client.post(
        "/api/v1/meetings/mock-book",
        headers=headers,
        json={
            "lead_id": threads[0][0],
            "title": "[MOCK] Sim20 Discovery Call",
            "start_iso": "2026-12-29T10:00:00Z",
            "end_iso": "2026-12-29T10:30:00Z",
        },
    )
    assert book.status_code == 201, book.text
    assert book.json()["is_mock"] is True

    # 8. Daily Report & CRM Timeline
    rep = client.post("/api/v1/reports/daily/generate", headers=headers)
    assert rep.status_code == 201, rep.text
    rep_data = rep.json()
    assert rep_data["actual_metrics"]["total_leads_in_crm"] == 20
    assert rep_data["actual_metrics"]["suppressed_contacts"] == 1
    assert rep_data["actual_metrics"]["real_emails_sent"] == 0
    assert rep_data["actual_metrics"]["real_meetings_booked"] == 0
    assert rep_data["mock_metrics"]["mock_emails_sent"] == 4
    assert rep_data["mock_metrics"]["mock_replies_received"] == 4
    assert rep_data["mock_metrics"]["mock_meetings_booked"] == 1
    assert rep_data["mock_metrics"]["mock_deals_created"] == 1

    tl = client.get(f"/api/v1/leads/{threads[0][0]}/timeline", headers=headers)
    assert tl.status_code == 200 and tl.json()["lead"]["status"] == "Meeting Booked"
