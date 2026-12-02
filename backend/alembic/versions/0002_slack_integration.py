"""slack integration columns

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-02 17:30:00.000000
"""
import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("slack_bot_token_enc", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("slack_signing_secret_enc", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("slack_user_id", sa.String(length=32), nullable=True))
    op.add_column("users", sa.Column("slack_webhook_token", sa.String(length=64), nullable=True))
    op.create_unique_constraint("uq_users_slack_webhook_token", "users", ["slack_webhook_token"])

    op.add_column("posts", sa.Column("slack_channel", sa.String(length=64), nullable=True))
    op.add_column("posts", sa.Column("slack_ts", sa.String(length=32), nullable=True))
    op.create_index("ix_posts_user_slack", "posts", ["user_id", "slack_channel", "slack_ts"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_posts_user_slack", table_name="posts")
    op.drop_column("posts", "slack_ts")
    op.drop_column("posts", "slack_channel")

    op.drop_constraint("uq_users_slack_webhook_token", "users", type_="unique")
    op.drop_column("users", "slack_webhook_token")
    op.drop_column("users", "slack_user_id")
    op.drop_column("users", "slack_signing_secret_enc")
    op.drop_column("users", "slack_bot_token_enc")
