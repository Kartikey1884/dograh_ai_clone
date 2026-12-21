"""Database client for knowledge base documents and vector/full-text chunks."""

from datetime import UTC, datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import delete, func, select, text

from api.db.base_client import BaseDBClient
from api.db.models import KnowledgeBaseChunkModel, KnowledgeBaseDocumentModel


class KnowledgeBaseClient(BaseDBClient):
    """Organization-scoped CRUD and retrieval for knowledge base documents."""

    async def create_knowledge_base_document(
        self,
        *,
        document_uuid: str,
        organization_id: int,
        created_by: int,
        filename: str,
        file_size_bytes: int,
        file_hash: str,
        mime_type: str,
        storage_key: str,
        storage_backend: str,
        retrieval_mode: str = "chunked",
        custom_metadata: Optional[Dict[str, Any]] = None,
        source_url: Optional[str] = None,
    ) -> KnowledgeBaseDocumentModel:
        """Insert a new knowledge base document record."""
        async with self.async_session() as session:
            doc = KnowledgeBaseDocumentModel(
                document_uuid=document_uuid,
                organization_id=organization_id,
                created_by=created_by,
                filename=filename,
                file_size_bytes=file_size_bytes,
                file_hash=file_hash,
                mime_type=mime_type,
                source_url=source_url,
                storage_key=storage_key,
                storage_backend=storage_backend,
                retrieval_mode=retrieval_mode,
                custom_metadata=custom_metadata or {},
                processing_status="pending",
            )
            session.add(doc)
            await session.commit()
            await session.refresh(doc)
            return doc

    async def get_knowledge_base_documents(
        self,
        organization_id: int,
        *,
        status: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[List[KnowledgeBaseDocumentModel], int]:
        """List active documents for an organization."""
        async with self.async_session() as session:
            filters = [
                KnowledgeBaseDocumentModel.organization_id == organization_id,
                KnowledgeBaseDocumentModel.is_active == True,
            ]
            if status:
                filters.append(KnowledgeBaseDocumentModel.processing_status == status)
            if search:
                filters.append(
                    KnowledgeBaseDocumentModel.filename.ilike(f"%{search.strip()}%")
                )

            count_stmt = select(func.count(KnowledgeBaseDocumentModel.id)).where(
                *filters
            )
            total = (await session.execute(count_stmt)).scalar() or 0

            stmt = (
                select(KnowledgeBaseDocumentModel)
                .where(*filters)
                .order_by(KnowledgeBaseDocumentModel.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
            rows = (await session.execute(stmt)).scalars().all()
            return list(rows), int(total)

    async def get_knowledge_base_document_by_uuid(
        self, document_uuid: str, organization_id: int
    ) -> Optional[KnowledgeBaseDocumentModel]:
        """Fetch an active document scoped to organization_id."""
        async with self.async_session() as session:
            stmt = select(KnowledgeBaseDocumentModel).where(
                KnowledgeBaseDocumentModel.document_uuid == document_uuid,
                KnowledgeBaseDocumentModel.organization_id == organization_id,
                KnowledgeBaseDocumentModel.is_active == True,
            )
            return (await session.execute(stmt)).scalar_one_or_none()

    async def get_knowledge_base_documents_by_uuids(
        self, document_uuids: List[str], organization_id: int
    ) -> List[KnowledgeBaseDocumentModel]:
        """Fetch active documents matching any UUID in document_uuids for an org."""
        if not document_uuids:
            return []
        async with self.async_session() as session:
            stmt = select(KnowledgeBaseDocumentModel).where(
                KnowledgeBaseDocumentModel.document_uuid.in_(document_uuids),
                KnowledgeBaseDocumentModel.organization_id == organization_id,
                KnowledgeBaseDocumentModel.is_active == True,
            )
            return list((await session.execute(stmt)).scalars().all())

    async def update_knowledge_base_document(
        self,
        document_uuid: str,
        organization_id: int,
        **updates: Any,
    ) -> Optional[KnowledgeBaseDocumentModel]:
        """Update document fields scoped to organization_id."""
        async with self.async_session() as session:
            stmt = select(KnowledgeBaseDocumentModel).where(
                KnowledgeBaseDocumentModel.document_uuid == document_uuid,
                KnowledgeBaseDocumentModel.organization_id == organization_id,
                KnowledgeBaseDocumentModel.is_active == True,
            )
            doc = (await session.execute(stmt)).scalar_one_or_none()
            if not doc:
                return None

            for key, value in updates.items():
                if hasattr(doc, key):
                    setattr(doc, key, value)
            doc.updated_at = datetime.now(UTC)

            await session.commit()
            await session.refresh(doc)
            return doc

    async def replace_knowledge_base_chunks(
        self,
        *,
        document_id: int,
        organization_id: int,
        chunks: List[Dict[str, Any]],
    ) -> int:
        """Delete existing chunks for document_id and bulk-insert replacements."""
        async with self.async_session() as session:
            await session.execute(
                delete(KnowledgeBaseChunkModel).where(
                    KnowledgeBaseChunkModel.document_id == document_id,
                    KnowledgeBaseChunkModel.organization_id == organization_id,
                )
            )
            models = [
                KnowledgeBaseChunkModel(
                    document_id=document_id,
                    organization_id=organization_id,
                    chunk_index=c["chunk_index"],
                    chunk_text=c["chunk_text"],
                    token_count=c.get("token_count", 0),
                    embedding=c.get("embedding"),
                    chunk_metadata=c.get("chunk_metadata", {}),
                )
                for c in chunks
            ]
            session.add_all(models)
            await session.commit()
            return len(models)

    async def delete_knowledge_base_document(
        self, document_uuid: str, organization_id: int
    ) -> Optional[KnowledgeBaseDocumentModel]:
        """Soft-delete document and delete its chunks inside an org boundary."""
        async with self.async_session() as session:
            stmt = select(KnowledgeBaseDocumentModel).where(
                KnowledgeBaseDocumentModel.document_uuid == document_uuid,
                KnowledgeBaseDocumentModel.organization_id == organization_id,
                KnowledgeBaseDocumentModel.is_active == True,
            )
            doc = (await session.execute(stmt)).scalar_one_or_none()
            if not doc:
                return None

            await session.execute(
                delete(KnowledgeBaseChunkModel).where(
                    KnowledgeBaseChunkModel.document_id == doc.id,
                    KnowledgeBaseChunkModel.organization_id == organization_id,
                )
            )
            doc.is_active = False
            doc.updated_at = datetime.now(UTC)
            await session.commit()
            await session.refresh(doc)
            return doc

    async def get_knowledge_base_chunks_for_document(
        self, document_id: int, organization_id: int, limit: int = 20
    ) -> List[KnowledgeBaseChunkModel]:
        """Return ordered chunks for previewing a document."""
        async with self.async_session() as session:
            stmt = (
                select(KnowledgeBaseChunkModel)
                .where(
                    KnowledgeBaseChunkModel.document_id == document_id,
                    KnowledgeBaseChunkModel.organization_id == organization_id,
                )
                .order_by(KnowledgeBaseChunkModel.chunk_index.asc())
                .limit(limit)
            )
            return list((await session.execute(stmt)).scalars().all())

    async def search_knowledge_base_chunks_vector(
        self,
        *,
        organization_id: int,
        document_uuids: List[str],
        query_embedding: List[float],
        top_k: int = 5,
    ) -> List[Dict[str, Any]]:
        """Cosine-similarity vector search over active org chunks."""
        if not document_uuids or not query_embedding:
            return []

        distance_expr = KnowledgeBaseChunkModel.embedding.cosine_distance(
            query_embedding
        )
        similarity_expr = (1.0 - distance_expr).label("score")

        async with self.async_session() as session:
            stmt = (
                select(
                    KnowledgeBaseChunkModel.id,
                    KnowledgeBaseChunkModel.chunk_index,
                    KnowledgeBaseChunkModel.chunk_text,
                    KnowledgeBaseChunkModel.chunk_metadata,
                    KnowledgeBaseDocumentModel.document_uuid,
                    KnowledgeBaseDocumentModel.filename,
                    similarity_expr,
                )
                .join(
                    KnowledgeBaseDocumentModel,
                    KnowledgeBaseChunkModel.document_id
                    == KnowledgeBaseDocumentModel.id,
                )
                .where(
                    KnowledgeBaseChunkModel.organization_id == organization_id,
                    KnowledgeBaseDocumentModel.organization_id == organization_id,
                    KnowledgeBaseDocumentModel.is_active == True,
                    KnowledgeBaseDocumentModel.processing_status == "completed",
                    KnowledgeBaseDocumentModel.document_uuid.in_(document_uuids),
                    KnowledgeBaseChunkModel.embedding.is_not(None),
                )
                .order_by(distance_expr.asc())
                .limit(top_k)
            )
            rows = (await session.execute(stmt)).all()
            return [
                {
                    "chunk_id": r.id,
                    "chunk_index": r.chunk_index,
                    "chunk_text": r.chunk_text,
                    "chunk_metadata": r.chunk_metadata or {},
                    "document_uuid": r.document_uuid,
                    "filename": r.filename,
                    "score": float(r.score) if r.score is not None else 0.0,
                    "match_type": "vector",
                }
                for r in rows
            ]

    async def search_knowledge_base_chunks_fulltext(
        self,
        *,
        organization_id: int,
        document_uuids: List[str],
        query: str,
        top_k: int = 5,
    ) -> List[Dict[str, Any]]:
        """PostgreSQL full-text search with ILIKE fallback over active org chunks."""
        clean_query = (query or "").strip()
        if not document_uuids or not clean_query:
            return []

        ts_vector = func.to_tsvector("english", KnowledgeBaseChunkModel.chunk_text)
        ts_query = func.websearch_to_tsquery("english", clean_query)
        rank_expr = func.ts_rank_cd(ts_vector, ts_query).label("score")

        async with self.async_session() as session:
            base_filters = (
                KnowledgeBaseChunkModel.organization_id == organization_id,
                KnowledgeBaseDocumentModel.organization_id == organization_id,
                KnowledgeBaseDocumentModel.is_active == True,
                KnowledgeBaseDocumentModel.processing_status == "completed",
                KnowledgeBaseDocumentModel.document_uuid.in_(document_uuids),
            )

            fts_stmt = (
                select(
                    KnowledgeBaseChunkModel.id,
                    KnowledgeBaseChunkModel.chunk_index,
                    KnowledgeBaseChunkModel.chunk_text,
                    KnowledgeBaseChunkModel.chunk_metadata,
                    KnowledgeBaseDocumentModel.document_uuid,
                    KnowledgeBaseDocumentModel.filename,
                    rank_expr,
                )
                .join(
                    KnowledgeBaseDocumentModel,
                    KnowledgeBaseChunkModel.document_id
                    == KnowledgeBaseDocumentModel.id,
                )
                .where(*base_filters, ts_vector.op("@@")(ts_query))
                .order_by(text("score DESC"), KnowledgeBaseChunkModel.chunk_index.asc())
                .limit(top_k)
            )
            rows = (await session.execute(fts_stmt)).all()
            if rows:
                return [
                    {
                        "chunk_id": r.id,
                        "chunk_index": r.chunk_index,
                        "chunk_text": r.chunk_text,
                        "chunk_metadata": r.chunk_metadata or {},
                        "document_uuid": r.document_uuid,
                        "filename": r.filename,
                        "score": float(r.score) if r.score is not None else 0.0,
                        "match_type": "fulltext",
                    }
                    for r in rows
                ]

            # Fallback for exact codes/IDs/non-stemmed terms using ILIKE
            terms = [t for t in clean_query.split() if len(t) >= 2][:4]
            if not terms:
                terms = [clean_query]
            ilike_clauses = [
                KnowledgeBaseChunkModel.chunk_text.ilike(f"%{term}%")
                for term in terms
            ]
            from sqlalchemy import or_

            fallback_stmt = (
                select(
                    KnowledgeBaseChunkModel.id,
                    KnowledgeBaseChunkModel.chunk_index,
                    KnowledgeBaseChunkModel.chunk_text,
                    KnowledgeBaseChunkModel.chunk_metadata,
                    KnowledgeBaseDocumentModel.document_uuid,
                    KnowledgeBaseDocumentModel.filename,
                )
                .join(
                    KnowledgeBaseDocumentModel,
                    KnowledgeBaseChunkModel.document_id
                    == KnowledgeBaseDocumentModel.id,
                )
                .where(*base_filters, or_(*ilike_clauses))
                .order_by(KnowledgeBaseChunkModel.chunk_index.asc())
                .limit(top_k)
            )
            fallback_rows = (await session.execute(fallback_stmt)).all()
            return [
                {
                    "chunk_id": r.id,
                    "chunk_index": r.chunk_index,
                    "chunk_text": r.chunk_text,
                    "chunk_metadata": r.chunk_metadata or {},
                    "document_uuid": r.document_uuid,
                    "filename": r.filename,
                    "score": 0.1,
                    "match_type": "keyword",
                }
                for r in fallback_rows
            ]
