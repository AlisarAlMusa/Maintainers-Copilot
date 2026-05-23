"""Add widget configuration table.

Revision ID: 0004_widgets
Revises: 0003_auth_chat_memory
Create Date: 2026-05-23
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_widgets"
down_revision = "0003_auth_chat_memory"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "widget",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("public_widget_id", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("greeting", sa.Text(), nullable=True),
        sa.Column("theme_color", sa.String(16), nullable=False, server_default="#2F81F7"),
        sa.Column("position", sa.String(16), nullable=False, server_default="bottom-right"),
        sa.Column(
            "allowed_origins",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
        sa.Column(
            "enabled_tools",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default='["classify_issue","extract_entities","rag_search"]',
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("idx_widget_public_id", "widget", ["public_widget_id"])
    op.create_index("idx_widget_created_by", "widget", ["created_by"])


def downgrade() -> None:
    op.drop_index("idx_widget_created_by", table_name="widget")
    op.drop_index("idx_widget_public_id", table_name="widget")
    op.drop_table("widget")
