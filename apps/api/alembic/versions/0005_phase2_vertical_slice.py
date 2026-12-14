"""Phase 2 vertical slice: atomic lead lock, idempotency, draft approval tracking, mock flags, calendar conflict guard.

Revision ID: 0005_phase2_vertical_slice
Revises: 0004_supabase_auth_user_id
Create Date: 2026-12-14
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text

revision: str = "0005_phase2_vertical_slice"
down_revision: Union[str, Sequence[str], None] = "0004_supabase_auth_user_id"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _cols(inspector, table: str) -> set[str]:
    return {c["name"] for c in inspector.get_columns(table)}


def _indexes(inspector, table: str) -> set[str]:
    return {idx["name"] for idx in inspector.get_indexes(table) if idx.get("name")}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)

    # 1. leads: CSV import idempotency + atomic contact lock
    lead_cols = _cols(inspector, "leads")
    with op.batch_alter_table("leads") as batch_op:
        if "import_idempotency_key" not in lead_cols:
            batch_op.add_column(sa.Column("import_idempotency_key", sa.String(length=180), nullable=True))
        if "contact_lock_owner" not in lead_cols:
            batch_op.add_column(sa.Column("contact_lock_owner", sa.String(length=80), nullable=True))
        if "contact_locked_at" not in lead_cols:
            batch_op.add_column(sa.Column("contact_locked_at", sa.DateTime(timezone=True), nullable=True))

    # 2. email_messages: lead FK, mock flag, idempotency, draft approval invalidation versioning, reply classification
    email_cols = _cols(inspector, "email_messages")
    with op.batch_alter_table("email_messages") as batch_op:
        if "lead_id" not in email_cols:
            batch_op.add_column(sa.Column("lead_id", sa.String(length=36), nullable=True))
            batch_op.create_foreign_key(
                "fk_email_messages_lead_id",
                "leads",
                ["lead_id"],
                ["id"],
                ondelete="SET NULL",
            )
            batch_op.create_index("ix_email_messages_lead_id", ["lead_id"])
        if "is_mock" not in email_cols:
            batch_op.add_column(sa.Column("is_mock", sa.Boolean(), server_default=sa.false(), nullable=False))
        if "idempotency_key" not in email_cols:
            batch_op.add_column(sa.Column("idempotency_key", sa.String(length=180), nullable=True))
        if "draft_version" not in email_cols:
            batch_op.add_column(sa.Column("draft_version", sa.Integer(), server_default="1", nullable=False))
        if "approved_draft_version" not in email_cols:
            batch_op.add_column(sa.Column("approved_draft_version", sa.Integer(), nullable=True))
        if "content_sha256" not in email_cols:
            batch_op.add_column(sa.Column("content_sha256", sa.String(length=64), nullable=True))
        if "reply_classification" not in email_cols:
            batch_op.add_column(sa.Column("reply_classification", sa.String(length=50), nullable=True))

    # 3. meetings: mock marker + active calendar slot conflict prevention
    meeting_cols = _cols(inspector, "meetings")
    with op.batch_alter_table("meetings") as batch_op:
        if "is_mock" not in meeting_cols:
            batch_op.add_column(sa.Column("is_mock", sa.Boolean(), server_default=sa.false(), nullable=False))
        if "calendar_slot_key" not in meeting_cols:
            batch_op.add_column(sa.Column("calendar_slot_key", sa.String(length=120), nullable=True))

    # 4. deals: mock marker + idempotency key
    deal_cols = _cols(inspector, "deals")
    with op.batch_alter_table("deals") as batch_op:
        if "is_mock" not in deal_cols:
            batch_op.add_column(sa.Column("is_mock", sa.Boolean(), server_default=sa.false(), nullable=False))
        if "idempotency_key" not in deal_cols:
            batch_op.add_column(sa.Column("idempotency_key", sa.String(length=180), nullable=True))

    # 5. sales_reports: explicit mock_metrics separation from actual_metrics
    report_cols = _cols(inspector, "sales_reports")
    with op.batch_alter_table("sales_reports") as batch_op:
        if "mock_metrics" not in report_cols:
            batch_op.add_column(sa.Column("mock_metrics", sa.JSON(), server_default=sa.text("'{}'"), nullable=False))

    # 6. Tenant-scoped partial unique indexes (PostgreSQL + SQLite) preventing duplicate records/sends/meetings
    inspector = inspect(bind)
    if "uq_companies_tenant_domain_not_null" not in _indexes(inspector, "companies"):
        op.create_index(
            "uq_companies_tenant_domain_not_null",
            "companies",
            ["tenant_id", "domain"],
            unique=True,
            postgresql_where=sa.text("domain IS NOT NULL"),
            sqlite_where=sa.text("domain IS NOT NULL"),
        )
    if "uq_contacts_tenant_email_not_null" not in _indexes(inspector, "contacts"):
        op.create_index(
            "uq_contacts_tenant_email_not_null",
            "contacts",
            ["tenant_id", "email"],
            unique=True,
            postgresql_where=sa.text("email IS NOT NULL"),
            sqlite_where=sa.text("email IS NOT NULL"),
        )
    if "uq_leads_tenant_import_key_not_null" not in _indexes(inspector, "leads"):
        op.create_index(
            "uq_leads_tenant_import_key_not_null",
            "leads",
            ["tenant_id", "import_idempotency_key"],
            unique=True,
            postgresql_where=sa.text("import_idempotency_key IS NOT NULL"),
            sqlite_where=sa.text("import_idempotency_key IS NOT NULL"),
        )
    if "uq_email_messages_tenant_idemp_not_null" not in _indexes(inspector, "email_messages"):
        op.create_index(
            "uq_email_messages_tenant_idemp_not_null",
            "email_messages",
            ["tenant_id", "idempotency_key"],
            unique=True,
            postgresql_where=sa.text("idempotency_key IS NOT NULL"),
            sqlite_where=sa.text("idempotency_key IS NOT NULL"),
        )
    if "uq_meetings_tenant_slot_active" not in _indexes(inspector, "meetings"):
        op.create_index(
            "uq_meetings_tenant_slot_active",
            "meetings",
            ["tenant_id", "calendar_slot_key"],
            unique=True,
            postgresql_where=sa.text("calendar_slot_key IS NOT NULL AND status <> 'cancelled'"),
            sqlite_where=sa.text("calendar_slot_key IS NOT NULL AND status <> 'cancelled'"),
        )
    if "uq_deals_tenant_idemp_not_null" not in _indexes(inspector, "deals"):
        op.create_index(
            "uq_deals_tenant_idemp_not_null",
            "deals",
            ["tenant_id", "idempotency_key"],
            unique=True,
            postgresql_where=sa.text("idempotency_key IS NOT NULL"),
            sqlite_where=sa.text("idempotency_key IS NOT NULL"),
        )

    # Preserve ENABLE and FORCE ROW LEVEL SECURITY explicitly on modified tenant tables
    if bind.dialect.name == "postgresql":
        for tbl in ("companies", "contacts", "leads", "email_messages", "meetings", "deals", "sales_reports"):
            bind.execute(text(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;"))
            bind.execute(text(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;"))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)

    for idx_name, table_name in (
        ("uq_deals_tenant_idemp_not_null", "deals"),
        ("uq_meetings_tenant_slot_active", "meetings"),
        ("uq_email_messages_tenant_idemp_not_null", "email_messages"),
        ("uq_leads_tenant_import_key_not_null", "leads"),
        ("uq_contacts_tenant_email_not_null", "contacts"),
        ("uq_companies_tenant_domain_not_null", "companies"),
    ):
        if idx_name in _indexes(inspector, table_name):
            op.drop_index(idx_name, table_name=table_name)

    report_cols = _cols(inspector, "sales_reports")
    if "mock_metrics" in report_cols:
        with op.batch_alter_table("sales_reports") as batch_op:
            batch_op.drop_column("mock_metrics")

    deal_cols = _cols(inspector, "deals")
    with op.batch_alter_table("deals") as batch_op:
        if "idempotency_key" in deal_cols:
            batch_op.drop_column("idempotency_key")
        if "is_mock" in deal_cols:
            batch_op.drop_column("is_mock")

    meeting_cols = _cols(inspector, "meetings")
    with op.batch_alter_table("meetings") as batch_op:
        if "calendar_slot_key" in meeting_cols:
            batch_op.drop_column("calendar_slot_key")
        if "is_mock" in meeting_cols:
            batch_op.drop_column("is_mock")

    email_cols = _cols(inspector, "email_messages")
    email_idxs = _indexes(inspector, "email_messages")
    with op.batch_alter_table("email_messages") as batch_op:
        for col in ("reply_classification", "content_sha256", "approved_draft_version", "draft_version", "idempotency_key", "is_mock"):
            if col in email_cols:
                batch_op.drop_column(col)
        if "lead_id" in email_cols:
            if "ix_email_messages_lead_id" in email_idxs:
                batch_op.drop_index("ix_email_messages_lead_id")
            if bind.dialect.name == "postgresql":
                batch_op.drop_constraint("fk_email_messages_lead_id", type_="foreignkey")
            batch_op.drop_column("lead_id")

    lead_cols = _cols(inspector, "leads")
    with op.batch_alter_table("leads") as batch_op:
        for col in ("contact_locked_at", "contact_lock_owner", "import_idempotency_key"):
            if col in lead_cols:
                batch_op.drop_column(col)
