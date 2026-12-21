"""Hybrid retrieval over knowledge base documents (pgvector + full-text fallback)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from api.db import db_client
from api.services.knowledge_base.embeddings import generate_query_embedding

MAX_FULL_DOC_CHARS = 12_000


async def search_knowledge_base(
    *,
    organization_id: int,
    document_uuids: List[str],
    query: str,
    embeddings_config: Any = None,
    top_k: int = 5,
) -> Dict[str, Any]:
    """Search selected org-scoped documents using pgvector with full-text fallback."""
    if not document_uuids:
        return {"query": query, "results": [], "mode_used": "none"}

    docs = await db_client.get_knowledge_base_documents_by_uuids(
        document_uuids, organization_id
    )
    completed_docs = [d for d in docs if d.processing_status == "completed"]
    if not completed_docs:
        return {"query": query, "results": [], "mode_used": "none"}

    results: list[dict[str, Any]] = []
    full_doc_uuids = {
        d.document_uuid
        for d in completed_docs
        if d.retrieval_mode == "full_document" and d.full_text
    }
    chunked_uuids = [
        d.document_uuid
        for d in completed_docs
        if d.document_uuid not in full_doc_uuids
    ]

    for doc in completed_docs:
        if doc.document_uuid in full_doc_uuids and doc.full_text:
            results.append(
                {
                    "document_uuid": doc.document_uuid,
                    "filename": doc.filename,
                    "chunk_index": 0,
                    "chunk_text": doc.full_text[:MAX_FULL_DOC_CHARS],
                    "score": 1.0,
                    "match_type": "full_document",
                }
            )

    mode_used = "full_document" if results and not chunked_uuids else "fulltext"

    if chunked_uuids:
        chunk_hits: list[dict[str, Any]] = []
        has_embedded_docs = any(
            d.document_uuid in chunked_uuids and d.embedding_model is not None
            for d in completed_docs
        )

        if has_embedded_docs and embeddings_config is not None:
            query_vec = await generate_query_embedding(query, embeddings_config)
            if query_vec:
                chunk_hits = await db_client.search_knowledge_base_chunks_vector(
                    organization_id=organization_id,
                    document_uuids=chunked_uuids,
                    query_embedding=query_vec,
                    top_k=top_k,
                )
                if chunk_hits:
                    mode_used = "vector"

        if not chunk_hits:
            chunk_hits = await db_client.search_knowledge_base_chunks_fulltext(
                organization_id=organization_id,
                document_uuids=chunked_uuids,
                query=query,
                top_k=top_k,
            )
            mode_used = "fulltext" if not results else "hybrid"

        results.extend(chunk_hits)

    return {
        "query": query,
        "results": results[: max(top_k, len(full_doc_uuids))],
        "mode_used": mode_used,
    }
