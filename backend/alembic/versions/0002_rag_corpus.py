"""rag corpus: documents and chunks tables

Revision ID: 0002_rag_corpus
Revises: 0001_baseline
Create Date: 2026-05-21
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002_rag_corpus"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("repo", sa.String(length=255), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("metadata", JSONB(), nullable=False, server_default="{}"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("source_url", name="uq_documents_source_url"),
    )

    op.create_table(
        "chunks",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "document_id",
            sa.BigInteger(),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("chunk_type", sa.String(length=32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        # content_tsv is a generated column — created via raw DDL below
        sa.Column("embedding", sa.Text(), nullable=True),  # placeholder, replaced below
        sa.Column("metadata", JSONB(), nullable=False, server_default="{}"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    # Replace placeholder embedding column with proper VECTOR(1536)
    op.execute("ALTER TABLE chunks DROP COLUMN embedding")
    op.execute("ALTER TABLE chunks ADD COLUMN embedding vector(1536)")

    # Add generated tsvector column for BM25-style sparse retrieval
    op.execute(
        "ALTER TABLE chunks ADD COLUMN content_tsv tsvector "
        "GENERATED ALWAYS AS (to_tsvector('english', content)) STORED"
    )

    # HNSW index for fast approximate nearest-neighbour search
    op.execute(
        "CREATE INDEX idx_chunks_embedding_hnsw ON chunks "
        "USING hnsw (embedding vector_cosine_ops) "
        "WITH (m = 16, ef_construction = 64)"
    )

    # GIN index for full-text (sparse) search
    op.execute(
        "CREATE INDEX idx_chunks_content_tsv ON chunks USING GIN (content_tsv)"
    )

    # B-tree indexes for common filter predicates
    op.create_index("idx_chunks_document_id", "chunks", ["document_id"])
    op.create_index("idx_chunks_chunk_type", "chunks", ["chunk_type"])

    # Prevent duplicate chunks on re-ingestion
    op.create_unique_constraint("uq_chunks_document_chunk_type", "chunks", ["document_id", "chunk_type"])

    # GIN index for JSONB metadata filtering (repo, label, source_type, etc.)
    op.execute(
        "CREATE INDEX idx_chunks_metadata ON chunks USING GIN (metadata jsonb_path_ops)"
    )
    op.execute(
        "CREATE INDEX idx_documents_source_type ON documents (source_type)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_documents_source_type")
    op.execute("DROP INDEX IF EXISTS idx_chunks_metadata")
    op.drop_index("idx_chunks_chunk_type", table_name="chunks")
    op.drop_index("idx_chunks_document_id", table_name="chunks")
    op.execute("DROP INDEX IF EXISTS idx_chunks_content_tsv")
    op.execute("DROP INDEX IF EXISTS idx_chunks_embedding_hnsw")
    op.drop_table("chunks")
    op.drop_table("documents")
