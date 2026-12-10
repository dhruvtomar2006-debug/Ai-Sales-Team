"""Phase 1 foundation schema, PostgreSQL RLS policies, and non-privileged role.

Revision ID: 0001_phase1_foundation
Revises:
Create Date: 2026-12-10
"""

from typing import Sequence, Tuple, Union

from alembic import op
from sqlalchemy import text

from app.core.database import Base
import app.models  # noqa: F401

revision: str = "0001_phase1_foundation"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_SCOPED_TABLES: Tuple[str, ...] = (
    "tenant_memberships",
    "tenant_settings",
    "company_profiles",
    "knowledge_documents",
    "knowledge_chunks",
    "campaigns",
    "campaign_targets",
    "agent_runs",
    "agent_tasks",
    "companies",
    "contacts",
    "leads",
    "lead_contacts",
    "lead_events",
    "conversation_threads",
    "email_sequences",
    "email_messages",
    "calls",
    "messages",
    "meetings",
    "deals",
    "tasks",
    "suppression_list",
    "channel_consents",
    "consent_log",
    "approval_requests",
    "provider_credentials",
    "provider_health",
    "scheduled_actions",
    "webhook_events",
    "outbox_events",
    "daily_usage",
    "usage_metering",
    "sales_reports",
    "audit_logs",
)


def apply_postgresql_rls(bind) -> None:
    """Enable strict tenant RLS policies and grant least-privilege access to app_user."""
    bind.execute(
        text(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_user') THEN
                    CREATE ROLE app_user LOGIN PASSWORD 'app_password' NOSUPERUSER NOCREATEDB NOCREATEROLE;
                END IF;
            END
            $$;
            """
        )
    )
    bind.execute(text("GRANT USAGE ON SCHEMA public TO app_user;"))
    bind.execute(text("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO app_user;"))
    bind.execute(
        text("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_user;")
    )

    for table in TENANT_SCOPED_TABLES:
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


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    if bind.dialect.name == "postgresql":
        apply_postgresql_rls(bind)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in TENANT_SCOPED_TABLES:
            bind.execute(text(f"DROP POLICY IF EXISTS tenant_isolation_policy ON {table};"))
            bind.execute(text(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;"))
    Base.metadata.drop_all(bind=bind)
