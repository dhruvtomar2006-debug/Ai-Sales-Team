"""Add auth_user_id and nullable password_hash on users for Supabase Auth identity mapping.

Revision ID: 0004_supabase_auth_user_id
Revises: 0003_pgvector_and_rls_fix
Create Date: 2026-12-13
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text

revision: str = "0004_supabase_auth_user_id"
down_revision: Union[str, Sequence[str], None] = "0003_pgvector_and_rls_fix"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("users")}

    with op.batch_alter_table("users") as batch_op:
        if "auth_user_id" not in cols:
            batch_op.add_column(sa.Column("auth_user_id", sa.String(length=64), nullable=True))
            batch_op.create_index("ix_users_auth_user_id", ["auth_user_id"], unique=True)
        batch_op.alter_column("password_hash", existing_type=sa.String(length=255), nullable=True)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("users")}
    bind.execute(text("UPDATE users SET password_hash = '' WHERE password_hash IS NULL"))

    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column("password_hash", existing_type=sa.String(length=255), nullable=False)
        if "auth_user_id" in cols:
            batch_op.drop_index("ix_users_auth_user_id")
            batch_op.drop_column("auth_user_id")
