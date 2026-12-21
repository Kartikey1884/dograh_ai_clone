"""Document processing pipeline: download, extract text, chunk, embed, and store."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any, Optional

from loguru import logger

from api.db import db_client
from api.services.knowledge_base.chunker import chunk_text
from api.services.knowledge_base.embeddings import (
    TARGET_EMBEDDING_DIMENSION,
    generate_embeddings,
)
from api.services.knowledge_base.parser import parse_document_file
from api.services.storage import get_storage_for_backend, storage_fs


async def process_knowledge_base_document(
    *,
    document_uuid: str,
    organization_id: int,
    user_id: Optional[int] = None,
) -> None:
    """Parse an uploaded knowledge base file, chunk it, optionally embed it, and store chunks."""
    doc = await db_client.get_knowledge_base_document_by_uuid(
        document_uuid, organization_id
    )
    if not doc:
        logger.warning(
            f"Document {document_uuid} not found for org {organization_id}; skipping"
        )
        return

    await db_client.update_knowledge_base_document(
        document_uuid,
        organization_id,
        processing_status="processing",
        processing_error=None,
    )

    tmp_path: Optional[str] = None
    try:
        storage = (
            get_storage_for_backend(doc.storage_backend)
            if doc.storage_backend
            else storage_fs
        )
        suffix = Path(doc.filename).suffix or ".bin"
        fd, tmp_path = tempfile.mkstemp(prefix="kb_doc_", suffix=suffix)
        os.close(fd)

        ok = await storage.adownload_file(doc.storage_key, tmp_path)
        if not ok:
            raise RuntimeError(
                f"Failed to download file from storage key '{doc.storage_key}'"
            )

        parsed = parse_document_file(tmp_path, doc.filename)
        if not parsed.text:
            raise ValueError("No readable text content found in the uploaded file")

        chunks = chunk_text(parsed.text)
        if not chunks:
            raise ValueError("Document produced zero chunks after parsing")

        target_user_id = user_id or doc.created_by
        embeddings_config: Any = None
        if target_user_id:
            user_cfg = await db_client.get_user_configurations(target_user_id)
            embeddings_config = getattr(user_cfg, "embeddings", None)

        vectors = await generate_embeddings(
            [c.chunk_text for c in chunks], embeddings_config
        )

        chunk_rows = [
            {
                "chunk_index": chunk.chunk_index,
                "chunk_text": chunk.chunk_text,
                "token_count": chunk.token_count,
                "embedding": vectors[idx] if vectors else None,
                "chunk_metadata": chunk.chunk_metadata,
            }
            for idx, chunk in enumerate(chunks)
        ]

        total_inserted = await db_client.replace_knowledge_base_chunks(
            document_id=doc.id,
            organization_id=organization_id,
            chunks=chunk_rows,
        )

        embedding_model = (
            getattr(embeddings_config, "model", None) if vectors else None
        )
        embedding_dim = TARGET_EMBEDDING_DIMENSION if vectors else None

        await db_client.update_knowledge_base_document(
            document_uuid,
            organization_id,
            processing_status="completed",
            processing_error=None,
            full_text=(
                parsed.text if doc.retrieval_mode == "full_document" else None
            ),
            total_chunks=total_inserted,
            embedding_model=embedding_model,
            embedding_dimension=embedding_dim,
            docling_metadata={
                **parsed.metadata,
                "indexing_mode": "vector+fulltext" if vectors else "fulltext",
            },
        )
        logger.info(
            f"Processed document {document_uuid} ({doc.filename}): "
            f"{total_inserted} chunks, embeddings={'yes' if vectors else 'no'}"
        )
    except Exception as exc:
        logger.error(f"Failed processing document {document_uuid}: {exc}")
        await db_client.update_knowledge_base_document(
            document_uuid,
            organization_id,
            processing_status="failed",
            processing_error=str(exc),
        )
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
