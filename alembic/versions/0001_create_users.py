"""Create users with separate email and Google accounts.

Revision ID: 0001_create_users
Revises:
"""

from alembic import op
import sqlalchemy as sa


revision = "0001_create_users"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column("auth_provider", sa.String(length=16), nullable=False),
        sa.Column("firebase_uid", sa.String(length=128), nullable=True),
        sa.Column("role", sa.String(length=16), server_default="member", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("email", "auth_provider", name="uq_users_email_auth_provider"),
        sa.UniqueConstraint("firebase_uid", name="uq_users_firebase_uid"),
        sa.CheckConstraint("auth_provider IN ('email', 'google')", name="ck_users_auth_provider"),
        sa.CheckConstraint("role IN ('member', 'admin', 'subadmin')", name="ck_users_role"),
        sa.CheckConstraint("status IN ('active', 'disabled')", name="ck_users_status"),
        sa.CheckConstraint(
            "(auth_provider = 'email' AND password_hash IS NOT NULL AND firebase_uid IS NULL) "
            "OR (auth_provider = 'google' AND password_hash IS NULL AND firebase_uid IS NOT NULL)",
            name="ck_users_provider_credentials",
        ),
    )


def downgrade() -> None:
    op.drop_table("users")
