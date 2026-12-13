"""Align schema with Master Spec v2 (cost_ledger, prompt_versions, eval_runs, kill_switches, agent/run/consent fields).

Revision ID: 0002_spec_v2_alignment
Revises: 0001_phase1_foundation
Create Date: 2026-12-11
"""

from typing import Sequence, Tuple, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text

revision: str = "0002_spec_v2_alignment"
down_revision: Union[str, Sequence[str], None] = "0001_phase1_foundation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_TENANT_SCOPED_TABLES: Tuple[str, ...] = (
    "cost_ledger",
    "prompt_versions",
    "eval_runs",
    "kill_switches",
)


def _apply_rls(bind, table: str) -> None:
    bind.execute(text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO app_user;"))
    bind.execute(text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;"))
    bind.execute(text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;"))
    bind.execute(text(f"DROP POLICY IF EXISTS tenant_isolation_policy ON {table};"))
    bind.execute(
        text(
            f"""
            CREATE POLICY tenant_isolation_policy ON {table}
            USING (tenant_id = current_setting('app.current_tenant_id', true))
            WITH CHECK (tenant_id = current_setting('app.current_tenant_id', true));
            """
        )
    )


def _add_column_if_missing(inspector, table: str, column: sa.Column) -> None:
    existing = {c["name"] for c in inspector.get_columns(table)}
    if column.name not in existing:
        op.add_column(table, column)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. Incremental columns on existing tables (safe both on existing 0001 DBs and fresh 0001 create_all DBs)
    if "agent_definitions" in existing_tables:
        _add_column_if_missing(inspector, "agent_definitions", sa.Column("emitted_events", sa.JSON(), nullable=False, server_default="[]"))
        _add_column_if_missing(inspector, "agent_definitions", sa.Column("model", sa.String(length=80), nullable=False, server_default="gemini-2.0-flash"))
        _add_column_if_missing(inspector, "agent_definitions", sa.Column("rate_limit", sa.JSON(), nullable=False, server_default="{}"))
        _add_column_if_missing(inspector, "agent_definitions", sa.Column("status", sa.String(length=40), nullable=False, server_default="ACTIVE"))
        _add_column_if_missing(inspector, "agent_definitions", sa.Column("prompt_version", sa.String(length=40), nullable=False, server_default="v1.0.0"))
        _add_column_if_missing(inspector, "agent_definitions", sa.Column("usage_counters", sa.JSON(), nullable=False, server_default="{}"))

    if "agent_runs" in existing_tables:
        _add_column_if_missing(inspector, "agent_runs", sa.Column("correlation_id", sa.String(length=80), nullable=True))
        _add_column_if_missing(inspector, "agent_runs", sa.Column("prompt_version", sa.String(length=40), nullable=True))
        _add_column_if_missing(inspector, "agent_runs", sa.Column("tokens_used", sa.Integer(), nullable=False, server_default="0"))
        _add_column_if_missing(inspector, "agent_runs", sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"))
        _add_column_if_missing(inspector, "agent_runs", sa.Column("tool_calls_json", sa.JSON(), nullable=False, server_default="[]"))
        existing_indexes = {idx["name"] for idx in inspector.get_indexes("agent_runs")}
        if "ix_agent_runs_correlation_id" not in existing_indexes:
            op.create_index("ix_agent_runs_correlation_id", "agent_runs", ["correlation_id"])

    if "channel_consents" in existing_tables:
        _add_column_if_missing(inspector, "channel_consents", sa.Column("lawful_basis", sa.String(length=80), nullable=True))

    # 2. New Master Spec v2 core tables
    if "cost_ledger" not in existing_tables:
        op.create_table(
            "cost_ledger",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("provider_key", sa.String(length=80), nullable=False, index=True),
            sa.Column("model", sa.String(length=80), nullable=True),
            sa.Column("agent_id", sa.String(length=80), nullable=True, index=True),
            sa.Column("agent_run_id", sa.String(length=36), sa.ForeignKey("agent_runs.id", ondelete="SET NULL"), nullable=True, index=True),
            sa.Column("operation", sa.String(length=100), nullable=False),
            sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("units", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
            sa.Column("is_mock", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("is_measured", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("correlation_id", sa.String(length=80), nullable=True, index=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "prompt_versions" not in existing_tables:
        op.create_table(
            "prompt_versions",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("agent_id", sa.String(length=80), sa.ForeignKey("agent_definitions.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("version", sa.String(length=40), nullable=False),
            sa.Column("file_path", sa.String(length=300), nullable=False),
            sa.Column("checksum_sha256", sa.String(length=64), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("tenant_id", "agent_id", "version", name="uq_prompt_version"),
        )

    if "eval_runs" not in existing_tables:
        op.create_table(
            "eval_runs",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("dataset_name", sa.String(length=120), nullable=False, index=True),
            sa.Column("agent_id", sa.String(length=80), nullable=True, index=True),
            sa.Column("prompt_version", sa.String(length=40), nullable=True),
            sa.Column("total_cases", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("passed_cases", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("score", sa.Float(), nullable=False, server_default="0"),
            sa.Column("threshold", sa.Float(), nullable=False, server_default="0.9"),
            sa.Column("passed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("details_json", sa.JSON(), nullable=False, server_default="{}"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "kill_switches" not in existing_tables:
        op.create_table(
            "kill_switches",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("tenant_id", sa.String(length=36), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("scope_type", sa.String(length=30), nullable=False, index=True),
            sa.Column("scope_id", sa.String(length=120), nullable=True, index=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true"), index=True),
            sa.Column("reason", sa.Text(), nullable=False),
            sa.Column("activated_by_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if bind.dialect.name == "postgresql":
        for tbl in NEW_TENANT_SCOPED_TABLES:
            _apply_rls(bind, tbl)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if bind.dialect.name == "postgresql":
        for tbl in NEW_TENANT_SCOPED_TABLES:
            if tbl in existing_tables:
                bind.execute(text(f"DROP POLICY IF EXISTS tenant_isolation_policy ON {tbl};"))
                bind.execute(text(f"ALTER TABLE {tbl} DISABLE ROW LEVEL SECURITY;"))

    for tbl in ("kill_switches", "eval_runs", "prompt_versions", "cost_ledger"):
        if tbl in existing_tables:
            op.drop_table(tbl)

    if "channel_consents" in existing_tables:
        cols = {c["name"] for c in inspector.get_columns("channel_consents")}
        if "lawful_basis" in cols:
            with op.batch_alter_table("channel_consents") as batch_op:
                batch_op.drop_column("lawful_basis")

    if "agent_runs" in existing_tables:
        cols = {c["name"] for c in inspector.get_columns("agent_runs")}
        idxs = {idx["name"] for idx in inspector.get_indexes("agent_runs")}
        if "ix_agent_runs_correlation_id" in idxs:
            op.drop_index("ix_agent_runs_correlation_id", table_name="agent_runs")
        drop_cols = [c for c in ("tool_calls_json", "cost_usd", "tokens_used", "prompt_version", "correlation_id") if c in cols]
        if drop_cols:
            with op.batch_alter_table("agent_runs") as batch_op:
                for c in drop_cols:
                    batch_op.drop_column(c)

    if "agent_definitions" in existing_tables:
        cols = {c["name"] for c in inspector.get_columns("agent_definitions")}
        drop_cols = [c for c in ("usage_counters", "prompt_version", "status", "rate_limit", "model", "emitted_events") if c in cols]
        if drop_cols:
            with op.batch_alter_table("agent_definitions") as batch_op:
                for c in drop_cols:
                    batch_op.drop_column(c)
