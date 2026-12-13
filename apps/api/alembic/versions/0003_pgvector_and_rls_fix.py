"""Enable pgvector extension + embedding column + login RLS lookup policy on tenant_memberships.

Revision ID: 0003_pgvector_and_rls_fix
Revises: 0002_spec_v2_alignment
Create Date: 2026-12-11
"""

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "0003_pgvector_and_rls_fix"
down_revision: Union[str, Sequence[str], None] = "0002_spec_v2_alignment"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        bind.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))
        bind.execute(text("ALTER TABLE knowledge_chunks ADD COLUMN IF NOT EXISTS embedding vector(384);"))
        bind.execute(text("DROP POLICY IF EXISTS tenant_isolation_policy ON tenant_memberships;"))
        bind.execute(
            text(
                """
                CREATE POLICY tenant_isolation_policy ON tenant_memberships
                USING (
                    tenant_id = current_setting('app.current_tenant_id', true)
                    OR user_id = current_setting('app.login_user_id', true)
                )
                WITH CHECK (tenant_id = current_setting('app.current_tenant_id', true));
                """
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        bind.execute(text("DROP POLICY IF EXISTS tenant_isolation_policy ON tenant_memberships;"))
        bind.execute(
            text(
                """
                CREATE POLICY tenant_isolation_policy ON tenant_memberships
                USING (tenant_id = current_setting('app.current_tenant_id', true))
                WITH CHECK (tenant_id = current_setting('app.current_tenant_id', true));
                """
            )
        )
        bind.execute(text("ALTER TABLE knowledge_chunks DROP COLUMN IF EXISTS embedding;"))
