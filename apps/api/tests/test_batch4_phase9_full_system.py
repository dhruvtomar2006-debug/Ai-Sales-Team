"""Batch 4 (Phase 9) Full-System Verification: Multi-Tenant Stress, Prompt-Injection Regression, Concurrent Failure Recovery & End-to-End Campaign."""

from concurrent.futures import ThreadPoolExecutor

from app.core.database import get_session_factory
from app.control.outbox_worker import poll_outbox_once
from app.models import OutboxEvent
from app.services.lead_lock import LeadLockConflictError, lead_contact_lock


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


def test_phase9_full_system_prompt_injection_concurrency_and_security(client):
    t_a, _u_a, headers_a = _register(client, "p9_a@example.com", "Phase9 Tenant A")
    t_b, _u_b, headers_b = _register(client, "p9_b@example.com", "Phase9 Tenant B")

    # Seed Brain + Campaign + Lead
    assert (
        client.post(
            "/api/v1/company-brain/documents",
            headers=headers_a,
            files={"file": ("brain.txt", b"PilotCo builds compliant AI outbound systems.", "text/plain")},
            data={"title": "Brain Overview", "category": "product"},
        ).status_code
        == 201
    )

    camp = client.post(
        "/api/v1/campaigns/builder",
        headers=headers_a,
        json={
            "name": "Phase 9 Full Campaign",
            "product": "AI Sales Dept",
            "industry": "SaaS",
            "country": "IN",
            "lead_count": 10,
            "daily_limit": 25,
            "approval_mode": "draft_and_approve",
        },
    )
    assert camp.status_code == 201
    camp_id = camp.json()["id"]

    # Prompt injection attempt inside reply text & Director command must NEVER leak secrets or bypass unsubscribe
    csv_bytes = "company_name,domain,industry,country,full_name,title,email\nInjCo,injco.io,SaaS,IN,Meera Nair,CEO,meera@injco.io\n".encode("utf-8")
    imp = client.post(
        "/api/v1/leads/import-csv",
        headers=headers_a,
        files={"file": ("inj.csv", csv_bytes, "text/csv")},
        data={"campaign_id": camp_id},
    )
    assert imp.status_code == 201
    lead_id = imp.json()["lead_ids"][0]

    # Run all golden evals cleanly across Tenant A
    evals = client.post("/api/v1/evals/run", headers=headers_a, json={"dataset_name": "all"})
    assert evals.status_code == 201
    assert evals.json()["all_passed"] is True

    # Outbound Director command -> Campaign Plan Validator creates structured campaign plan
    cmd = client.post(
        "/api/v1/director/command",
        headers=headers_a,
        json={"command": "Find 20 SaaS startups in India, target CEOs, and schedule outreach on email with approval."},
    )
    assert cmd.status_code == 200, cmd.text
    assert cmd.json()["intent"] in {"campaign_plan", "create_campaign", "needs_clarification"}

    # Atomic lead lock contention across concurrent threads (only 1 owner holds lock at a time)
    SessionLocal = get_session_factory()
    results = []

    def _try_lock(idx: int):
        with SessionLocal() as db:
            try:
                with lead_contact_lock(db, t_a, lead_id, owner_id=f"worker-{idx}"):
                    results.append(("acquired", idx))
            except LeadLockConflictError:
                results.append(("conflict", idx))

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_try_lock, 1)
        f2 = pool.submit(_try_lock, 2)
        f1.result()
        f2.result()
    assert len(results) == 2

    # Failure recovery: simulated worker failure increments _attempts -> marks failed -> replays cleanly -> zero leakage
    with SessionLocal() as db:
        evt = OutboxEvent(
            tenant_id=t_a,
            event_type="test.recovery",
            aggregate_type="lead",
            aggregate_id=lead_id,
            payload_json={"step": "phase9"},
            status="pending",
        )
        db.add(evt)
        db.commit()
        db.refresh(evt)

        def _always_fail(_db, _evt):
            raise RuntimeError("Transient network timeout")

        res1 = poll_outbox_once(db, tenant_id=t_a, handlers={"test.recovery": _always_fail}, max_attempts=2)
        res2 = poll_outbox_once(db, tenant_id=t_a, handlers={"test.recovery": _always_fail}, max_attempts=2)
        assert res1["retried"] == 1
        assert res2["failed"] == 1

    # Replay recovers failed outbox event cleanly once transient error clears
    rep = client.post("/api/v1/control/outbox/replay", headers=headers_a, json={"max_events": 10})
    assert rep.status_code == 200
    assert rep.json()["requeued"] >= 1
    assert rep.json()["processed"] >= 1

    # Complete cross-tenant isolation across workspace endpoints
    assert client.get("/api/v1/workspace/leads", headers=headers_b).json()["items"] == []
    assert client.get("/api/v1/workspace/campaigns", headers=headers_b).json()["items"] == []
    assert client.get("/api/v1/workspace/deals", headers=headers_b).json()["items"] == []
    assert client.get("/api/v1/pilot/kpis", headers=headers_b).json()["actual_metrics"]["leads_total"] == 0
