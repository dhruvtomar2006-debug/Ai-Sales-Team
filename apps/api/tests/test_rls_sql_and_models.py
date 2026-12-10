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
