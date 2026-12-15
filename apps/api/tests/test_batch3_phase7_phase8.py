"""Batch 3 (Phase 7 + Phase 8) tests: Full CRM, Closing Approval, Handover, Tasks, Sync, Quality, Revenue, Alerts, Replay & DPDP Erasure."""

from datetime import datetime, timedelta, timezone

from app.core.database import get_session_factory
from app.models import AuditLog, OutboxEvent, SalesTask, SuppressionEntry
from app.services.crm_operations import escalate_overdue_tasks, sync_external_crm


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


def test_phase7_crm_pipeline_closing_approval_handover_tasks_and_revenue(client):
    t_a, _u_a, headers_a = _register(client, "p7_a@example.com", "Phase7 Tenant A")
    _t_b, _u_b, headers_b = _register(client, "p7_b@example.com", "Phase7 Tenant B")

    # Correlation ID header attached on every response (Phase 8)
    health_res = client.get("/api/v1/health", headers={"X-Correlation-ID": "corr-phase8-test-01"})
    assert health_res.status_code == 200
    assert health_res.headers.get("X-Correlation-ID") == "corr-phase8-test-01"
    assert health_res.headers.get("X-Frame-Options") == "DENY"

    # Import a lead so we can attach deal & inspect handover
    csv_bytes = "company_name,domain,industry,country,full_name,title,email\nFinEdge,finedge.io,FinTech,IN,Karan Mehta,CEO,karan@finedge.io\n".encode("utf-8")
    imp = client.post(
        "/api/v1/leads/import-csv",
        headers=headers_a,
        files={"file": ("finedge.csv", csv_bytes, "text/csv")},
    )
    assert imp.status_code == 201
    lead_id = imp.json()["lead_ids"][0]

    # Direct Won deal creation is blocked (403)
    bad_won = client.post(
        "/api/v1/deals",
        headers=headers_a,
        json={"title": "Direct Won Block", "lead_id": lead_id, "stage": "Won", "value_usd": 5000.0},
    )
    assert bad_won.status_code == 403

    # Create valid real deal + mock deal to verify revenue separation
    real_deal = client.post(
        "/api/v1/deals",
        headers=headers_a,
        json={"title": "FinEdge Enterprise Deal", "lead_id": lead_id, "stage": "Negotiation", "value_usd": 12000.0, "is_mock": False},
    )
    assert real_deal.status_code == 201, real_deal.text
    deal_id = real_deal.json()["id"]

    mock_deal = client.post(
        "/api/v1/deals",
        headers=headers_a,
        json={"title": "Simulated Mock Deal", "stage": "Proposal Sent", "value_usd": 99999.0, "is_mock": True},
    )
    assert mock_deal.status_code == 201

    # Revenue intelligence separates actual vs labeled weighted forecast vs mock
    rev_before = client.get("/api/v1/revenue/intelligence", headers=headers_a)
    assert rev_before.status_code == 200
    rv = rev_before.json()
    assert rv["actual_metrics"]["actual_closed_revenue_usd"] == 0.0
    assert rv["labeled_forecast"]["real_weighted_forecast_usd"] == round(12000.0 * 0.85, 2)
    assert rv["mock_metrics"]["mock_deals_count"] == 1

    # Handover before Won returns 403
    assert client.get(f"/api/v1/deals/{deal_id}/handover", headers=headers_a).status_code == 403

    # Transitioning real deal to Won FIRST requests human approval (Sales Closing Agent #38)
    won_attempt = client.patch(
        f"/api/v1/deals/{deal_id}/stage",
        headers=headers_a,
        json={"target_stage": "Won", "outcome_reason": "Signed MSA"},
    )
    assert won_attempt.status_code == 200, won_attempt.text
    assert won_attempt.json()["status"] == "needs_approval"
    approval_id = won_attempt.json()["approval_request_id"]

    # Approve via Approval Center
    dec = client.post(
        f"/api/v1/control/approvals/{approval_id}/decide",
        headers=headers_a,
        json={"decision": "approve", "note": "Owner approved closing"},
    )
    assert dec.status_code == 200

    # Complete Won transition -> triggers Agent #50 Customer Handover packet + task
    won_final = client.patch(
        f"/api/v1/deals/{deal_id}/stage",
        headers=headers_a,
        json={"target_stage": "Won", "approval_request_id": approval_id, "outcome_reason": "Signed MSA"},
    )
    assert won_final.status_code == 200, won_final.text
    assert won_final.json()["status"] == "transitioned"
    assert won_final.json()["stage"] == "Won"
    assert won_final.json()["handover_packet"] is not None

    ho = client.get(f"/api/v1/deals/{deal_id}/handover", headers=headers_a)
    assert ho.status_code == 200
    assert ho.json()["value_usd"] == 12000.0

    # Actual closed revenue now reflects ONLY the $12,000 non-mock deal, excluding the $99,999 mock deal
    rev_after = client.get("/api/v1/revenue/intelligence", headers=headers_a).json()
    assert rev_after["actual_metrics"]["actual_closed_revenue_usd"] == 12000.0
    assert rev_after["mock_metrics"]["mock_closed_revenue_usd"] == 0.0

    # Reopening closed Won deal without reopen=true fails 400
    assert client.patch(f"/api/v1/deals/{deal_id}/stage", headers=headers_a, json={"target_stage": "Negotiation"}).status_code == 400

    # Add an incomplete deal missing value_usd, then run CRM Data Quality Audit (#47) + External CRM Sync (#39/#40)
    assert client.post("/api/v1/deals", headers=headers_a, json={"title": "Incomplete Deal", "stage": "Qualified"}).status_code == 201
    qual = client.post("/api/v1/crm/data-quality", headers=headers_a, json={"create_cleanup_tasks": True})
    assert qual.status_code == 200
    assert qual.json()["issue_count"] >= 1

    # Live external CRM sync fails closed without creds (403); mock succeeds; live with creds + mock transport succeeds
    assert client.post("/api/v1/crm/sync", headers=headers_a, json={"use_mock": False}).status_code == 403
    mock_sync = client.post("/api/v1/crm/sync", headers=headers_a, json={"use_mock": True})
    assert mock_sync.status_code == 200
    assert mock_sync.json()["is_mock"] is True
    assert mock_sync.json()["deals_synced"] >= 2

    assert (
        client.put(
            "/api/v1/providers/credentials",
            headers=headers_a,
            json={
                "provider_key": "crm",
                "category": "crm",
                "config": {"api_endpoint": "https://crm.example.com/sync", "api_key": "crm-secret"},
                "is_enabled": True,
            },
        ).status_code
        == 200
    )

    class _SyncResp:
        status_code = 200

        def json(self):
            return {"sync_id": "hubspot-sync-777"}

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        live_sync = sync_external_crm(db, t_a, use_mock=False, http_post_fn=lambda u, h, p: _SyncResp())
        assert live_sync["is_mock"] is False
        assert live_sync["sync_id"] == "hubspot-sync-777"

    # Task CRUD & overdue escalation (#45)
    past_due = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    tk = client.post(
        "/api/v1/tasks",
        headers=headers_a,
        json={"title": "Follow up contract", "lead_id": lead_id, "priority": "high", "due_at": past_due},
    )
    assert tk.status_code == 201
    tk_id = tk.json()["id"]

    esc = client.post("/api/v1/tasks/escalate-overdue", headers=headers_a)
    assert esc.status_code == 200
    assert tk_id in esc.json()["escalated_task_ids"]

    # Cross-tenant isolation -> 404
    assert client.patch(f"/api/v1/deals/{deal_id}/stage", headers=headers_b, json={"target_stage": "Lost"}).status_code == 404
    assert client.get(f"/api/v1/deals/{deal_id}/handover", headers=headers_b).status_code == 404
    assert client.patch(f"/api/v1/tasks/{tk_id}", headers=headers_b, json={"status": "completed"}).status_code == 404


def test_phase8_alerts_dead_letter_replay_and_dpdp_gdpr_erasure(client):
    t_a, _u_a, headers_a = _register(client, "p8_a@example.com", "Phase8 Tenant A")
    _t_b, _u_b, headers_b = _register(client, "p8_b@example.com", "Phase8 Tenant B")

    csv_bytes = "company_name,domain,industry,country,full_name,title,email,phone\nPrivacyCo,privacyco.in,SaaS,IN,Neha Verma,CTO,neha@privacyco.in,+919822223333\n".encode("utf-8")
    imp = client.post(
        "/api/v1/leads/import-csv",
        headers=headers_a,
        files={"file": ("privacy.csv", csv_bytes, "text/csv")},
    )
    assert imp.status_code == 201
    lead_id = imp.json()["lead_ids"][0]

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add(
            OutboxEvent(
                tenant_id=t_a,
                event_type="lead.qualified",
                aggregate_type="lead",
                aggregate_id=lead_id,
                payload_json={"_attempts": 3, "_last_error": "Transient error"},
                status="failed",
            )
        )
        db.commit()

    alerts = client.get("/api/v1/control/alerts", headers=headers_a)
    assert alerts.status_code == 200
    assert any(a["category"] == "outbox_dead_letter" for a in alerts.json()["alerts"])

    replay = client.post("/api/v1/control/outbox/replay", headers=headers_a, json={"max_events": 10})
    assert replay.status_code == 200, replay.text
    assert replay.json()["requeued"] >= 1
    assert replay.json()["processed"] >= 1

    # DPDP / GDPR Subject Access Export + Cross-tenant 404
    assert client.get(f"/api/v1/leads/{lead_id}/export", headers=headers_b).status_code == 404
    exp = client.get(f"/api/v1/leads/{lead_id}/export", headers=headers_a)
    assert exp.status_code == 200, exp.text
    assert exp.json()["contacts"][0]["email"] == "neha@privacyco.in"

    # DPDP / GDPR Erasure anonymizes PII + suppresses identifiers + logs AuditLog
    assert client.delete(f"/api/v1/leads/{lead_id}/erase", headers=headers_b).status_code == 404
    er = client.delete(f"/api/v1/leads/{lead_id}/erase", headers=headers_a)
    assert er.status_code == 200, er.text
    assert er.json()["status"] == "erased"
    assert er.json()["erased_contacts"] == 1

    exp_after = client.get(f"/api/v1/leads/{lead_id}/export", headers=headers_a)
    assert exp_after.status_code == 200
    assert exp_after.json()["contacts"][0]["email"] is None
    assert "Erased Subject" in exp_after.json()["contacts"][0]["full_name"]

    with SessionLocal() as db:
        sup = db.query(SuppressionEntry).filter(SuppressionEntry.tenant_id == t_a, SuppressionEntry.identifier == "neha@privacyco.in").first()
        assert sup is not None
        audit = db.query(AuditLog).filter(AuditLog.tenant_id == t_a, AuditLog.action == "lead_erased_dpdp_gdpr").first()
        assert audit is not None
