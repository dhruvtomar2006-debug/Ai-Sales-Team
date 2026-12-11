"""Verify every tenant-owned table has tenant_id and is covered by PostgreSQL RLS policies."""

import importlib.util
from pathlib import Path

from app.core.database import Base
import app.models  # noqa: F401


def _load_migration_module():
    mig_path = (
        Path(__file__).resolve().parents[1]
        / "alembic"
        / "versions"
        / "0001_phase1_foundation.py"
    )
    spec = importlib.util.spec_from_file_location("mig_0001", mig_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_all_tenant_scoped_tables_have_rls_coverage():
    mig = _load_migration_module()
    rls_tables = set(mig.TENANT_SCOPED_TABLES)
    model_tenant_tables = {
        table.name
        for table in Base.metadata.tables.values()
        if "tenant_id" in table.c
    }
    assert model_tenant_tables == rls_tables
    assert len(Base.metadata.tables) == 38


def test_alembic_upgrade_and_downgrade_sqlite(tmp_path):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect

    db_file = tmp_path / "alembic_verify.db"
    url = f"sqlite:///{db_file.as_posix()}"
    api_dir = Path(__file__).resolve().parents[1]

    cfg = Config(str(api_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(api_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)

    # Clear env DATABASE_ADMIN_URL fallback if set
    import os
    old_url = os.environ.get("DATABASE_URL")
    old_admin = os.environ.get("DATABASE_ADMIN_URL")
    os.environ["DATABASE_URL"] = url
    os.environ["DATABASE_ADMIN_URL"] = url
    from app.core.config import get_settings
    get_settings.cache_clear()
    try:
        command.upgrade(cfg, "head")
        eng = create_engine(url)
        tables = set(inspect(eng).get_table_names())
        assert "tenants" in tables
        assert "agent_definitions" in tables
        assert "audit_logs" in tables
        eng.dispose()

        command.downgrade(cfg, "base")
        eng2 = create_engine(url)
        tables_after = set(inspect(eng2).get_table_names())
        assert "tenants" not in tables_after
        eng2.dispose()
    finally:
        if old_url is not None:
            os.environ["DATABASE_URL"] = old_url
        if old_admin is not None:
            os.environ["DATABASE_ADMIN_URL"] = old_admin
        else:
            os.environ.pop("DATABASE_ADMIN_URL", None)
        get_settings.cache_clear()
