"""email alerts, LinkedIn expiry warning, link in first comment

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-04 12:00:00.000000
"""
import sqlalchemy as sa

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("email_alerts", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("linkedin_connections", sa.Column("expiry_warned_for", sa.DateTime(timezone=True), nullable=True))
    op.add_column("profiles", sa.Column("link_in_comment", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("profiles", "link_in_comment")
    op.drop_column("linkedin_connections", "expiry_warned_for")
    op.drop_column("users", "email_alerts")
