"""Verify all 42 tables, 39 tenant-scoped RLS tables, and incremental 0001+0002 Alembic migrations."""

import importlib.util
import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.core.config import get_settings
from app.core.database import Base
import app.models  # noqa: F401


def _load_migration(filename: str):
    mig_path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / filename
    spec = importlib.util.spec_from_file_location(filename.replace(".py", ""), mig_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_all_tenant_scoped_tables_have_rls_coverage():
    mig1 = _load_migration("0001_phase1_foundation.py")
    mig2 = _load_migration("0002_spec_v2_alignment.py")
    rls_tables = set(mig1.TENANT_SCOPED_TABLES) | set(mig2.NEW_TENANT_SCOPED_TABLES)
    model_tenant_tables = {
        table.name
        for table in Base.metadata.tables.values()
        if "tenant_id" in table.c
    }
    assert model_tenant_tables == rls_tables
    assert len(Base.metadata.tables) == 42
    assert len(rls_tables) == 39


def test_alembic_upgrade_and_downgrade_sqlite(tmp_path):
    db_file = tmp_path / "alembic_verify.db"
    url = f"sqlite:///{db_file.as_posix()}"
    api_dir = Path(__file__).resolve().parents[1]

    cfg = Config(str(api_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(api_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)

    old_url = os.environ.get("DATABASE_URL")
    old_admin = os.environ.get("DATABASE_ADMIN_URL")
    os.environ["DATABASE_URL"] = url
    os.environ["DATABASE_ADMIN_URL"] = url
    get_settings.cache_clear()
    try:
        command.upgrade(cfg, "head")
        eng = create_engine(url)
        tables = set(inspect(eng).get_table_names())
        for required in ("tenants", "agent_definitions", "audit_logs", "cost_ledger", "prompt_versions", "eval_runs", "kill_switches"):
            assert required in tables
        agent_cols = {c["name"] for c in inspect(eng).get_columns("agent_definitions")}
        for col in ("emitted_events", "model", "rate_limit", "status", "prompt_version", "usage_counters"):
            assert col in agent_cols
        user_cols = {c["name"] for c in inspect(eng).get_columns("users")}
        assert "auth_user_id" in user_cols
        lead_cols = {c["name"] for c in inspect(eng).get_columns("leads")}
        for col in ("import_idempotency_key", "contact_lock_owner", "contact_locked_at"):
            assert col in lead_cols
        email_cols = {c["name"] for c in inspect(eng).get_columns("email_messages")}
        for col in ("lead_id", "is_mock", "idempotency_key", "draft_version", "approved_draft_version", "content_sha256", "reply_classification"):
            assert col in email_cols
        meeting_cols = {c["name"] for c in inspect(eng).get_columns("meetings")}
        assert {"is_mock", "calendar_slot_key"}.issubset(meeting_cols)
        deal_cols = {c["name"] for c in inspect(eng).get_columns("deals")}
        assert {"is_mock", "idempotency_key"}.issubset(deal_cols)
        report_cols = {c["name"] for c in inspect(eng).get_columns("sales_reports")}
        assert "mock_metrics" in report_cols
        eng.dispose()

        command.downgrade(cfg, "base")
        eng2 = create_engine(url)
        tables_after = set(inspect(eng2).get_table_names())
        assert "tenants" not in tables_after
        assert "kill_switches" not in tables_after
        eng2.dispose()
    finally:
        if old_url is not None:
            os.environ["DATABASE_URL"] = old_url
        if old_admin is not None:
            os.environ["DATABASE_ADMIN_URL"] = old_admin
        else:
            os.environ.pop("DATABASE_ADMIN_URL", None)
        get_settings.cache_clear()
