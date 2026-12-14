"""Live PostgreSQL, pgvector, non-superuser app_user, and FORCE ROW LEVEL SECURITY verification.

Reads PostgreSQL connection settings from environment variables or local gitignored .env.
Never falls back to SQLite and never fabricates results when PostgreSQL is unavailable.
"""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import threading
import uuid

from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from app.agents.registry import sync_agent_registry_to_db
from app.control.company_brain import ingest_knowledge_document, retrieve_company_knowledge
from app.control.monitoring import emit_outbox_event
from app.control.outbox_worker import poll_outbox_once
from app.core.config import get_settings
from app.core.database import Base, get_session_factory, reset_db_globals, set_tenant_context
from app.core.rate_limit import auth_rate_limiter
from app.main import create_app
from app.models import Company, Deal, EmailMessage, Lead, Meeting, OutboxEvent, SalesReport
from app.services.lead_lock import acquire_lead_lock, release_lead_lock
from conftest import ASGISyncClient

_ROOT_ENV = dotenv_values(Path(__file__).resolve().parents[3] / ".env")


def _resolve_pg_url(primary_env: str, fallback_env: str) -> str:
    for candidate in (
        os.getenv(primary_env),
        _ROOT_ENV.get(primary_env),
        _ROOT_ENV.get(fallback_env),
        os.getenv(fallback_env),
    ):
        if candidate and candidate.startswith("postgresql"):
            return candidate
    return ""


ADMIN_URL = _resolve_pg_url("POSTGRES_TEST_ADMIN_URL", "DATABASE_ADMIN_URL")
APP_URL = _resolve_pg_url("POSTGRES_TEST_APP_URL", "DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not (ADMIN_URL and APP_URL),
    reason="Live PostgreSQL verification skipped: configure PostgreSQL URLs in local .env.",
)


@pytest.fixture(scope="module")
def pg_migrated():
    api_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(api_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(api_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", ADMIN_URL)

    old_url = os.environ.get("DATABASE_URL")
    old_admin = os.environ.get("DATABASE_ADMIN_URL")
    os.environ["DATABASE_URL"] = APP_URL
    os.environ["DATABASE_ADMIN_URL"] = ADMIN_URL
    get_settings.cache_clear()
    reset_db_globals()

    command.upgrade(cfg, "head")
    db = get_session_factory()()
    try:
        sync_agent_registry_to_db(db)
    finally:
        db.close()

    yield

    reset_db_globals()
    if old_url is not None:
        os.environ["DATABASE_URL"] = old_url
    else:
        os.environ["DATABASE_URL"] = "sqlite:///./test_phase1.db"
    if old_admin is not None:
        os.environ["DATABASE_ADMIN_URL"] = old_admin
    else:
        os.environ.pop("DATABASE_ADMIN_URL", None)
    get_settings.cache_clear()


def test_app_user_is_non_superuser_non_bypassrls_and_cannot_disable_rls(pg_migrated):
    eng = create_engine(APP_URL)
    with eng.connect() as conn:
        row = conn.execute(
            text("SELECT current_user, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        ).fetchone()
        assert row is not None
        assert row[0] == "app_user"
        assert row[1] is False, "Application role must NOT be superuser."
        assert row[2] is False, "Application role must NOT have BYPASSRLS."

        with pytest.raises(ProgrammingError):
            conn.execute(text("ALTER TABLE companies DISABLE ROW LEVEL SECURITY"))
            conn.commit()
        conn.rollback()
    eng.dispose()


def test_all_39_tenant_tables_have_force_rls_and_policies(pg_migrated):
    expected_rls_tables = {
        t.name for t in Base.metadata.tables.values() if "tenant_id" in t.c
    }
    assert len(expected_rls_tables) == 39

    eng = create_engine(ADMIN_URL)
    with eng.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity, count(p.policyname)
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                LEFT JOIN pg_policies p ON p.schemaname = n.nspname AND p.tablename = c.relname
                WHERE n.nspname = 'public' AND c.relkind = 'r' AND c.relname = ANY(:tables)
                GROUP BY c.relname, c.relrowsecurity, c.relforcerowsecurity
                """
            ),
            {"tables": list(expected_rls_tables)},
        ).fetchall()
    eng.dispose()

    found = {r[0]: (r[1], r[2], r[3]) for r in rows}
    assert set(found.keys()) == expected_rls_tables
    for tbl, (rls_on, force_rls, policy_count) in found.items():
        assert rls_on is True, f"{tbl} missing ENABLE ROW LEVEL SECURITY"
        assert force_rls is True, f"{tbl} missing FORCE ROW LEVEL SECURITY"
        assert policy_count >= 1, f"{tbl} missing RLS policy"


def test_pgvector_extension_and_vector_operations(pg_migrated):
    eng = create_engine(ADMIN_URL)
    with eng.connect() as conn:
        ext = conn.execute(text("SELECT extname FROM pg_extension WHERE extname = 'vector'")).scalar()
        assert ext == "vector"
        col = conn.execute(
            text(
                "SELECT data_type FROM information_schema.columns "
                "WHERE table_name = 'knowledge_chunks' AND column_name = 'embedding'"
            )
        ).scalar()
        assert col == "USER-DEFINED"
        dist = conn.execute(text("SELECT '[1,0,0]'::vector <-> '[0,1,0]'::vector")).scalar()
        assert float(dist) > 1.0
    eng.dispose()


def test_live_postgres_cross_tenant_rls_select_insert_update_delete_and_api_worker_brain(pg_migrated):
    auth_rate_limiter.reset()
    app = create_app()
    client = ASGISyncClient(app)
    sfx = uuid.uuid4().hex[:8]

    r1 = client.post(
        "/api/v1/auth/register",
        json={"email": f"pg_t1_{sfx}@example.com", "password": "StrongPassword123!", "full_name": "PG1", "tenant_name": f"PG Tenant 1 {sfx}"},
    )
    r2 = client.post(
        "/api/v1/auth/register",
        json={"email": f"pg_t2_{sfx}@example.com", "password": "StrongPassword123!", "full_name": "PG2", "tenant_name": f"PG Tenant 2 {sfx}"},
    )
    assert r1.status_code == 201
    assert r2.status_code == 201
    t1_id = r1.json()["tenant_id"]
    t2_id = r2.json()["tenant_id"]
    h1 = {"Authorization": f"Bearer {r1.json()['access_token']}"}
    h2 = {"Authorization": f"Bearer {r2.json()['access_token']}"}

    # Login endpoint works under live PostgreSQL RLS
    l1 = client.post("/api/v1/auth/login", json={"email": f"pg_t1_{sfx}@example.com", "password": "StrongPassword123!"})
    assert l1.status_code == 200

    # Owner-only enforcement on live PostgreSQL
    m_add = client.post(
        "/api/v1/auth/members",
        headers=h1,
        json={"email": f"pg_viewer_{sfx}@example.com", "password": "StrongPassword123!", "full_name": "PG Viewer", "role": "viewer"},
    )
    assert m_add.status_code == 201
    v_login = client.post("/api/v1/auth/login", json={"email": f"pg_viewer_{sfx}@example.com", "password": "StrongPassword123!"})
    h_viewer = {"Authorization": f"Bearer {v_login.json()['access_token']}"}
    assert client.patch("/api/v1/control/settings", headers=h_viewer, json={"global_kill_switch": True}).status_code == 403

    # Company Brain + Outbox isolation across tenants
    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        set_tenant_context(db, t1_id)
        c1 = Company(tenant_id=t1_id, name="Tenant1 Secret Co", source_provider="manual")
        db.add(c1)
        db.commit()
        c1_id = c1.id

        ingest_knowledge_document(db, t1_id, "PG Secret Doc", "pricing", "t1.txt", b"Secret Tenant 1 pricing $999")
        emit_outbox_event(db, t1_id, "pg.test", "company", c1_id, {})

        # Switch session to Tenant 2 -> transaction context resets & blocks Tenant 1 rows
        set_tenant_context(db, t2_id)
        assert db.query(Company).filter(Company.id == c1_id).first() is None
        assert retrieve_company_knowledge(db, t2_id, "Secret Tenant 1 pricing") == []
        assert db.query(OutboxEvent).filter(OutboxEvent.tenant_id == t1_id).count() == 0

        # Unset tenant context -> RLS blocks read of Tenant 1 data
        db.commit()
        db.info.pop("tenant_id", None)
        assert db.execute(text("SELECT count(*) FROM companies WHERE id = :cid"), {"cid": c1_id}).scalar() == 0

        # Direct INSERT into Tenant 1 while app.current_tenant_id = Tenant 2 must raise RLS error
        set_tenant_context(db, t2_id)
        with pytest.raises(ProgrammingError):
            db.add(Company(tenant_id=t1_id, name="Cross-tenant Inject", source_provider="manual"))
            db.commit()
        db.rollback()

        # Direct UPDATE / DELETE across tenants affects 0 rows under RLS
        set_tenant_context(db, t2_id)
        updated = db.execute(text("UPDATE companies SET name = 'Hacked' WHERE id = :cid"), {"cid": c1_id}).rowcount
        deleted = db.execute(text("DELETE FROM companies WHERE id = :cid"), {"cid": c1_id}).rowcount
        assert updated == 0
        assert deleted == 0
        db.rollback()

        # Outbox worker processes Tenant 1 event only under Tenant 1 context
        set_tenant_context(db, t1_id)
        res = poll_outbox_once(db, tenant_id=t1_id)
        assert res["processed"] >= 1
    finally:
        db.close()

    # API route isolation
    assert len(client.get("/api/v1/workspace/companies", headers=h1).json()["items"]) >= 1
    assert client.get("/api/v1/workspace/companies", headers=h2).json()["items"] == []


def test_phase2_migration_0005_upgrade_downgrade_and_rls_constraints(pg_migrated):
    """Verify migration 0005 downgrade -> upgrade on live Postgres, RLS preservation, and tenant-scoped idempotency."""
    api_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(api_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(api_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", ADMIN_URL)

    # Test clean downgrade to 0004 and re-upgrade to 0005 on live PostgreSQL
    reset_db_globals()
    command.downgrade(cfg, "0004_supabase_auth_user_id")
    admin_eng = create_engine(ADMIN_URL)
    cols_down = {c["name"] for c in inspect(admin_eng).get_columns("leads")}
    assert "contact_lock_owner" not in cols_down
    admin_eng.dispose()

    command.upgrade(cfg, "head")
    admin_eng2 = create_engine(ADMIN_URL)
    for table, expected in (
        ("leads", {"import_idempotency_key", "contact_lock_owner", "contact_locked_at"}),
        ("email_messages", {"lead_id", "is_mock", "idempotency_key", "draft_version", "approved_draft_version", "content_sha256", "reply_classification"}),
        ("meetings", {"is_mock", "calendar_slot_key"}),
        ("deals", {"is_mock", "idempotency_key"}),
        ("sales_reports", {"mock_metrics"}),
    ):
        actual = {c["name"] for c in inspect(admin_eng2).get_columns(table)}
        assert expected.issubset(actual)
        row = admin_eng2.connect().execute(
            text("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = :tbl"),
            {"tbl": table},
        ).fetchone()
        assert row == (True, True), f"RLS disabled on {table}"
    admin_eng2.dispose()

    # Tenant-scoped idempotency, atomic lead-lock, and calendar slot conflict enforcement under app_user RLS
    auth_rate_limiter.reset()
    app = create_app()
    client = ASGISyncClient(app)
    sfx = uuid.uuid4().hex[:8]
    t1 = client.post(
        "/api/v1/auth/register",
        json={"email": f"p2_m5_a_{sfx}@example.com", "password": "StrongPassword123!", "full_name": "P2A", "tenant_name": f"P2A {sfx}"},
    ).json()["tenant_id"]
    t2 = client.post(
        "/api/v1/auth/register",
        json={"email": f"p2_m5_b_{sfx}@example.com", "password": "StrongPassword123!", "full_name": "P2B", "tenant_name": f"P2B {sfx}"},
    ).json()["tenant_id"]

    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        # Tenant 1 inserts mock lead, email, active meeting, deal, and report
        set_tenant_context(db, t1)
        l1 = Lead(
            tenant_id=t1,
            source_provider="csv_import",
            import_idempotency_key=f"csv-{sfx}-1",
            contact_lock_owner="email_outreach",
            contact_locked_at=now,
        )
        db.add(l1)
        db.flush()
        db.add(
            EmailMessage(
                tenant_id=t1,
                lead_id=l1.id,
                direction="outbound",
                subject="Draft",
                body_text="Hello",
                status="mock_sent",
                is_mock=True,
                idempotency_key=f"send-{sfx}",
                draft_version=1,
            )
        )
        m1 = Meeting(
            tenant_id=t1,
            lead_id=l1.id,
            title="Mock Discovery",
            scheduled_start=now + timedelta(days=1),
            scheduled_end=now + timedelta(days=1, minutes=30),
            status="booked",
            is_mock=True,
            calendar_slot_key=f"slot-{sfx}",
        )
        db.add(m1)
        db.add(Deal(tenant_id=t1, lead_id=l1.id, title="Mock Deal", is_mock=True, idempotency_key=f"deal-{sfx}"))
        db.add(
            SalesReport(
                tenant_id=t1,
                report_period="daily",
                period_start=now - timedelta(days=1),
                period_end=now,
                actual_metrics={"real_emails_sent": 0},
                mock_metrics={"mock_emails_sent": 1, "mock_meetings_booked": 1},
            )
        )
        db.commit()

        # Duplicate send idempotency key within Tenant 1 MUST fail
        set_tenant_context(db, t1)
        with pytest.raises(IntegrityError):
            db.add(
                EmailMessage(
                    tenant_id=t1,
                    lead_id=l1.id,
                    direction="outbound",
                    subject="Dup",
                    body_text="Dup",
                    is_mock=True,
                    idempotency_key=f"send-{sfx}",
                )
            )
            db.commit()
        db.rollback()

        # Double booking same active calendar slot within Tenant 1 MUST fail
        set_tenant_context(db, t1)
        with pytest.raises(IntegrityError):
            db.add(
                Meeting(
                    tenant_id=t1,
                    title="Double Book",
                    scheduled_start=now + timedelta(days=1),
                    scheduled_end=now + timedelta(days=1, minutes=30),
                    status="booked",
                    is_mock=True,
                    calendar_slot_key=f"slot-{sfx}",
                )
            )
            db.commit()
        db.rollback()

        # Cancelling Tenant 1 meeting frees slot for re-booking cleanly
        set_tenant_context(db, t1)
        db.execute(text("UPDATE meetings SET status = 'cancelled' WHERE id = :mid"), {"mid": m1.id})
        db.add(
            Meeting(
                tenant_id=t1,
                title="Rebooked",
                scheduled_start=now + timedelta(days=1),
                scheduled_end=now + timedelta(days=1, minutes=30),
                status="booked",
                is_mock=True,
                calendar_slot_key=f"slot-{sfx}",
            )
        )
        db.commit()

        # Tenant 2 CAN use the exact same idempotency_key & calendar_slot_key under its own tenant_id,
        # and CANNOT see Tenant 1's rows or mock_metrics
        set_tenant_context(db, t2)
        assert db.query(EmailMessage).filter(EmailMessage.idempotency_key == f"send-{sfx}").count() == 0
        assert db.query(SalesReport).filter(SalesReport.tenant_id == t1).count() == 0
        db.add(
            Meeting(
                tenant_id=t2,
                title="T2 Same Slot",
                scheduled_start=now + timedelta(days=1),
                scheduled_end=now + timedelta(days=1, minutes=30),
                status="booked",
                is_mock=True,
                calendar_slot_key=f"slot-{sfx}",
            )
        )
        db.commit()
    finally:
        db.close()


def test_postgres_concurrent_lead_lock_atomicity(pg_migrated):
    """Prove two concurrent PostgreSQL sessions cannot both acquire the atomic lead lock."""
    auth_rate_limiter.reset()
    app = create_app()
    client = ASGISyncClient(app)
    sfx = uuid.uuid4().hex[:8]
    t1 = client.post(
        "/api/v1/auth/register",
        json={"email": f"pg_lock_{sfx}@example.com", "password": "StrongPassword123!", "full_name": "PGL", "tenant_name": f"PGL {sfx}"},
    ).json()["tenant_id"]

    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        set_tenant_context(db, t1)
        lead = Lead(tenant_id=t1, source_provider="csv_import")
        db.add(lead)
        db.commit()
        lead_id = lead.id
    finally:
        db.close()

    outcomes = []
    barrier = threading.Barrier(2)

    def _compete(worker_name: str) -> None:
        wdb = SessionLocal()
        try:
            set_tenant_context(wdb, t1)
            barrier.wait(timeout=5)
            outcomes.append((worker_name, acquire_lead_lock(wdb, t1, lead_id, worker_name)))
        finally:
            wdb.close()

    th1 = threading.Thread(target=_compete, args=("pg-w1",))
    th2 = threading.Thread(target=_compete, args=("pg-w2",))
    th1.start()
    th2.start()
    th1.join(timeout=10)
    th2.join(timeout=10)

    winners = [w for w, ok in outcomes if ok]
    losers = [w for w, ok in outcomes if not ok]
    assert len(winners) == 1
    assert len(losers) == 1

    db2 = SessionLocal()
    try:
        set_tenant_context(db2, t1)
        assert release_lead_lock(db2, t1, lead_id, winners[0]) is True
    finally:
        db2.close()
