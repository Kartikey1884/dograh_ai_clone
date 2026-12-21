"""Add knowledge base documents and chunks tables.

Revision ID: 0002_knowledge_base
Revises: 0001_initial_schema
Create Date: 2026-12-21
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision: str = "0002_knowledge_base"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "knowledge_base_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("document_uuid", sa.String(), nullable=False),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_by",
            sa.Integer(),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("file_hash", sa.String(), nullable=False),
        sa.Column("mime_type", sa.String(), nullable=False),
        sa.Column("source_url", sa.String(), nullable=True),
        sa.Column("storage_key", sa.String(), nullable=False),
        sa.Column("storage_backend", sa.String(), nullable=False),
        sa.Column(
            "custom_metadata",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'::json"),
        ),
        sa.Column(
            "processing_status",
            sa.String(),
            nullable=False,
            server_default=sa.text("'pending'"),
        ),
        sa.Column("processing_error", sa.Text(), nullable=True),
        sa.Column(
            "retrieval_mode",
            sa.String(),
            nullable=False,
            server_default=sa.text("'chunked'"),
        ),
        sa.Column("full_text", sa.Text(), nullable=True),
        sa.Column(
            "total_chunks",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("embedding_model", sa.String(), nullable=True),
        sa.Column("embedding_dimension", sa.Integer(), nullable=True),
        sa.Column(
            "docling_metadata",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'::json"),
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_knowledge_base_documents_id", "knowledge_base_documents", ["id"]
    )
    op.create_index(
        "ix_knowledge_base_documents_document_uuid",
        "knowledge_base_documents",
        ["document_uuid"],
        unique=True,
    )
    op.create_index(
        "ix_knowledge_base_documents_file_hash",
        "knowledge_base_documents",
        ["file_hash"],
    )
    op.create_index(
        "ix_kb_documents_org_id", "knowledge_base_documents", ["organization_id"]
    )
    op.create_index(
        "ix_kb_documents_status", "knowledge_base_documents", ["processing_status"]
    )
    op.create_index(
        "ix_kb_documents_org_active",
        "knowledge_base_documents",
        ["organization_id", "is_active"],
    )

    op.create_table(
        "knowledge_base_chunks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "document_id",
            sa.Integer(),
            sa.ForeignKey("knowledge_base_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("chunk_text", sa.Text(), nullable=False),
        sa.Column(
            "token_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("embedding", Vector(1536), nullable=True),
        sa.Column(
            "chunk_metadata",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'::json"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_kb_chunks_id", "knowledge_base_chunks", ["id"])
    op.create_index("ix_kb_chunks_document_id", "knowledge_base_chunks", ["document_id"])
    op.create_index("ix_kb_chunks_org_id", "knowledge_base_chunks", ["organization_id"])

    op.execute(
        "CREATE INDEX ix_kb_chunks_fts ON knowledge_base_chunks "
        "USING gin (to_tsvector('english', chunk_text))"
    )
    op.execute(
        "CREATE INDEX ix_kb_chunks_embedding_hnsw ON knowledge_base_chunks "
        "USING hnsw (embedding vector_cosine_ops) WHERE embedding IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_kb_chunks_embedding_hnsw")
    op.execute("DROP INDEX IF EXISTS ix_kb_chunks_fts")
    op.drop_table("knowledge_base_chunks")
    op.drop_table("knowledge_base_documents")
