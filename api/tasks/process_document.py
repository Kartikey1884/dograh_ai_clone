"""ARQ / in-process task handler for indexing uploaded knowledge base documents."""

from typing import Optional

from api.services.knowledge_base.processor import process_knowledge_base_document


async def process_knowledge_base_document_task(
    ctx: dict,
    document_uuid: str,
    organization_id: int,
    user_id: Optional[int] = None,
) -> None:
    """Background worker entrypoint for document parsing, chunking, and embedding."""
    _ = ctx
    await process_knowledge_base_document(
        document_uuid=document_uuid,
        organization_id=organization_id,
        user_id=user_id,
    )
