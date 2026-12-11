"""Verify FastAPI startup lifespan, /health, /auth/login, daily-plan, budget metering, and monitoring."""

import io
import os
from docx import Document as DocxDocument

from app.agents.registry import ALL_50_AGENTS
from app.control.budget_governor import check_budget_allowance, record_usage
from app.control.company_brain import extract_text_from_bytes
from app.control.monitoring import emit_outbox_event
from app.core.database import get_session_factory
from app.models import OutboxEvent


def test_health_login_daily_plan_and_monitoring(client):
    # Health endpoint & DB SELECT 1
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["database"] == "connected"

    # Register & Login flow
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "ops@example.com",
            "password": "StrongPassword123!",
            "full_name": "Ops Owner",
            "tenant_name": "Ops Co",
        },
    )
    assert reg.status_code == 201

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "ops@example.com", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    tenant_id = login.json()["tenant_id"]
    headers = {"Authorization": f"Bearer {token}"}

    # Daily plan returns truthful DB counts (0 active campaigns, 0 leads, etc.)
    plan = client.get("/api/v1/director/daily-plan", headers=headers)
    assert plan.status_code == 200
    assert plan.json()["snapshot"]["active_campaigns"] == 0
    assert len(plan.json()["schedule_blocks"]) == 5

    # Usage metering + outbox persistence
    db = get_session_factory()()
    try:
        record_usage(db, tenant_id, "gemini_llm", "test_op", units=10, cost_usd=1.25)
        budget = check_budget_allowance(db, tenant_id, estimated_additional_usd=0.0)
        assert budget.daily_spent_usd == 1.25
        assert budget.allowed is True

        evt = emit_outbox_event(db, tenant_id, "test.event", "test", "id-1", {"k": "v"})
        assert db.query(OutboxEvent).filter(OutboxEvent.id == evt.id).count() == 1
    finally:
        db.close()

    usage_resp = client.get("/api/v1/control/usage", headers=headers)
    assert usage_resp.status_code == 200
    assert usage_resp.json()["budget"]["daily_spent_usd"] == 1.25
    assert len(usage_resp.json()["recent_metering"]) == 1

    # Overview returns honest real counts and 50 registered agents
    overview = client.get("/api/v1/workspace/overview", headers=headers)
    assert overview.status_code == 200
    assert overview.json()["agents_registered"] == len(ALL_50_AGENTS)
    assert overview.json()["counts"]["leads"] == 0


def test_company_brain_docx_extraction():
    doc = DocxDocument()
    doc.add_paragraph("Phase 1 Company Brain DOCX verification text.")
    buf = io.BytesIO()
    doc.save(buf)
    extracted, ext = extract_text_from_bytes("brief.docx", buf.getvalue())
    assert ext == "docx"
    assert "DOCX verification text" in extracted


def test_lifespan_startup_syncs_50_agents(tmp_path):
    import asyncio
    from app.core.config import get_settings
    from app.core.database import Base, get_engine, reset_db_globals
    from app.main import create_app
    from app.models import AgentDefinitionRecord

    db_file = tmp_path / "lifespan.db"
    old_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    get_settings.cache_clear()
    reset_db_globals()

    async def _run():
        app = create_app()
        async with app.router.lifespan_context(app):
            db = get_session_factory()()
            try:
                assert db.query(AgentDefinitionRecord).count() == 50
            finally:
                db.close()

    try:
        asyncio.run(_run())
    finally:
        reset_db_globals()
        if old_url is not None:
            os.environ["DATABASE_URL"] = old_url
        get_settings.cache_clear()
