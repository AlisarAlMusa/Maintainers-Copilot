"""auth, conversation, message, and memory tables

Revision ID: 0003_auth_chat_memory
Revises: 0002_rag_corpus
Create Date: 2026-05-22
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0003_auth_chat_memory"
down_revision = "0002_rag_corpus"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── users ────────────────────────────────────────────────────────────────
    op.create_table(
        "user",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("hashed_password", sa.String(length=1024), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("is_superuser", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("role", sa.String(length=32), nullable=False, server_default="maintainer"),
        sa.UniqueConstraint("email", name="uq_user_email"),
    )
    op.create_index("ix_user_email", "user", ["email"], unique=True)

    # ── conversations ─────────────────────────────────────────────────────────
    op.create_table(
        "conversation",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_id",
            UUID(as_uuid=True),
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.Text(), nullable=True),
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
    op.create_index("ix_conversation_owner_id", "conversation", ["owner_id"])

    # ── messages ─────────────────────────────────────────────────────────────
    op.create_table(
        "message",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "conversation_id",
            UUID(as_uuid=True),
            sa.ForeignKey("conversation.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # role: 'user' | 'assistant' | 'tool'
        sa.Column("role", sa.String(length=16), nullable=False),
        # content stored after redaction
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        # serialised list of tool_call objects from the OpenAI response
        sa.Column("tool_calls", JSONB(), nullable=True),
        # matches tool_calls[i].id for tool-role messages
        sa.Column("tool_call_id", sa.String(length=64), nullable=True),
        # OpenTelemetry trace id for this message's turn
        sa.Column("trace_id", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_message_conversation_id", "message", ["conversation_id"])

    # ── memories ─────────────────────────────────────────────────────────────
    op.create_table(
        "memory",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_id",
            UUID(as_uuid=True),
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("memory_type", sa.String(length=32), nullable=False, server_default="semantic"),
        # content stored after redaction
        sa.Column("content", sa.Text(), nullable=False),
        # embedding placeholder — replaced with vector(1536) below
        sa.Column("embedding", sa.Text(), nullable=True),
        sa.Column(
            "source_conversation_id",
            UUID(as_uuid=True),
            sa.ForeignKey("conversation.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )

    # Replace placeholder embedding column with proper VECTOR(1536)
    op.execute("ALTER TABLE memory DROP COLUMN embedding")
    op.execute("ALTER TABLE memory ADD COLUMN embedding vector(1536)")

    # HNSW index for semantic memory search
    op.execute(
        "CREATE INDEX idx_memory_embedding_hnsw ON memory "
        "USING hnsw (embedding vector_cosine_ops) "
        "WITH (m = 16, ef_construction = 64)"
    )

    op.create_index("ix_memory_owner_id", "memory", ["owner_id"])


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_memory_embedding_hnsw")
    op.drop_table("memory")
    op.drop_table("message")
    op.drop_table("conversation")
    op.drop_index("ix_user_email", table_name="user")
    op.drop_table("user")
