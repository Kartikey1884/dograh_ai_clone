"""API routes for Knowledge Base document uploads, management, and search."""

from __future__ import annotations

import hashlib
import os
import re
import uuid
from pathlib import Path
from typing import Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
)
from loguru import logger

from api.db import db_client
from api.enums import StorageBackend
from api.schemas.knowledge_base import (
    ALLOWED_EXTENSIONS,
    MAX_DOCUMENT_SIZE_BYTES,
    DocumentChunkPreviewSchema,
    DocumentDetailResponseSchema,
    DocumentDownloadResponseSchema,
    DocumentListResponseSchema,
    DocumentResponseSchema,
    DocumentSearchChunkResultSchema,
    DocumentSearchRequestSchema,
    DocumentSearchResponseSchema,
    DocumentUploadRequestSchema,
    DocumentUploadResponseSchema,
    ProcessDocumentRequestSchema,
    RetrievalMode,
)
from api.services.auth.depends import get_user
from api.services.knowledge_base.retrieval import search_knowledge_base
from api.services.storage import get_storage_for_backend, storage_fs
from api.tasks.arq import enqueue_job
from api.tasks.function_names import FunctionNames

router = APIRouter(prefix="/knowledge-base", tags=["knowledge-base"])


def _sanitize_filename(filename: str) -> str:
    base = os.path.basename((filename or "").strip())
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    if not cleaned:
        return "document.txt"
    return cleaned


def _validate_file_extension(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext or 'none'}'. Allowed types: {allowed}",
        )
    return ext


def _build_document_response(doc) -> DocumentResponseSchema:
    return DocumentResponseSchema(
        id=doc.id,
        document_uuid=doc.document_uuid,
        organization_id=doc.organization_id,
        filename=doc.filename,
        file_size_bytes=doc.file_size_bytes,
        file_hash=doc.file_hash,
        mime_type=doc.mime_type,
        source_url=doc.source_url,
        storage_key=doc.storage_key,
        storage_backend=doc.storage_backend,
        processing_status=doc.processing_status,
        processing_error=doc.processing_error,
        retrieval_mode=doc.retrieval_mode,
        total_chunks=doc.total_chunks,
        embedding_model=doc.embedding_model,
        embedding_dimension=doc.embedding_dimension,
        custom_metadata=doc.custom_metadata or {},
        docling_metadata=doc.docling_metadata or {},
        created_by=doc.created_by,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


async def _compute_storage_sha256(storage_key: str) -> tuple[str, int]:
    """Download uploaded bytes into memory to verify existence, hash, and size."""
    import tempfile

    fd, tmp_path = tempfile.mkstemp(prefix="kb_hash_")
    os.close(fd)
    try:
        ok = await storage_fs.adownload_file(storage_key, tmp_path)
        if not ok:
            raise HTTPException(
                status_code=400,
                detail="Uploaded file was not found in storage",
            )
        raw = Path(tmp_path).read_bytes()
        return hashlib.sha256(raw).hexdigest(), len(raw)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


@router.post(
    "/documents/upload-url",
    response_model=DocumentUploadResponseSchema,
    summary="Generate a presigned upload URL for a knowledge base document",
)
async def get_document_upload_url(
    request: DocumentUploadRequestSchema,
    user=Depends(get_user),
):
    safe_name = _sanitize_filename(request.filename)
    _validate_file_extension(safe_name)

    document_uuid = str(uuid.uuid4())
    storage_key = (
        f"knowledge_base/{user.selected_organization_id}/{document_uuid}/{safe_name}"
    )

    upload_url = await storage_fs.aget_presigned_put_url(
        file_path=storage_key,
        expiration=1800,
        content_type=request.mime_type,
        max_size=MAX_DOCUMENT_SIZE_BYTES,
    )
    if not upload_url:
        raise HTTPException(
            status_code=500, detail="Failed to generate upload URL"
        )

    return DocumentUploadResponseSchema(
        upload_url=upload_url,
        document_uuid=document_uuid,
        storage_key=storage_key,
        expires_in=1800,
    )


@router.post(
    "/documents/process",
    response_model=DocumentResponseSchema,
    summary="Register an uploaded document and start indexing",
)
async def process_uploaded_document(
    request: ProcessDocumentRequestSchema,
    user=Depends(get_user),
):
    org_id = user.selected_organization_id
    expected_prefix = f"knowledge_base/{org_id}/"
    if not request.storage_key.startswith(expected_prefix):
        raise HTTPException(status_code=403, detail="Invalid storage key for organization")

    safe_name = _sanitize_filename(request.filename)
    _validate_file_extension(safe_name)

    file_hash, actual_size = await _compute_storage_sha256(request.storage_key)
    backend = StorageBackend.get_current_backend()

    doc = await db_client.create_knowledge_base_document(
        document_uuid=request.document_uuid,
        organization_id=org_id,
        created_by=user.id,
        filename=safe_name,
        file_size_bytes=actual_size or request.file_size_bytes,
        file_hash=file_hash,
        mime_type=request.mime_type,
        storage_key=request.storage_key,
        storage_backend=backend.value,
        retrieval_mode=request.retrieval_mode,
        custom_metadata=request.custom_metadata or {},
    )

    await enqueue_job(
        FunctionNames.PROCESS_KNOWLEDGE_BASE_DOCUMENT,
        doc.document_uuid,
        org_id,
        user.id,
    )

    logger.info(
        f"Registered KB document {doc.document_uuid} ({safe_name}) for org {org_id}"
    )
    return _build_document_response(doc)


@router.post(
    "/documents/upload",
    response_model=DocumentResponseSchema,
    summary="Direct multipart upload and indexing for a knowledge base document",
)
async def upload_document_direct(
    file: UploadFile = File(...),
    retrieval_mode: RetrievalMode = Form(default="chunked"),
    user=Depends(get_user),
):
    safe_name = _sanitize_filename(file.filename or "document.txt")
    _validate_file_extension(safe_name)

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    if len(raw) > MAX_DOCUMENT_SIZE_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"File exceeds {MAX_DOCUMENT_SIZE_BYTES // (1024 * 1024)}MB limit",
        )

    import tempfile

    org_id = user.selected_organization_id
    document_uuid = str(uuid.uuid4())
    storage_key = f"knowledge_base/{org_id}/{document_uuid}/{safe_name}"
    file_hash = hashlib.sha256(raw).hexdigest()
    backend = StorageBackend.get_current_backend()

    fd, tmp_path = tempfile.mkstemp(prefix="kb_direct_")
    os.close(fd)
    try:
        Path(tmp_path).write_bytes(raw)
        uploaded = await storage_fs.aupload_file(tmp_path, storage_key)
        if not uploaded:
            raise HTTPException(status_code=500, detail="Failed to store uploaded file")
    finally:
        if os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    doc = await db_client.create_knowledge_base_document(
        document_uuid=document_uuid,
        organization_id=org_id,
        created_by=user.id,
        filename=safe_name,
        file_size_bytes=len(raw),
        file_hash=file_hash,
        mime_type=file.content_type or "application/octet-stream",
        storage_key=storage_key,
        storage_backend=backend.value,
        retrieval_mode=retrieval_mode,
        custom_metadata={},
    )

    await enqueue_job(
        FunctionNames.PROCESS_KNOWLEDGE_BASE_DOCUMENT,
        doc.document_uuid,
        org_id,
        user.id,
    )
    return _build_document_response(doc)


@router.get(
    "/documents",
    response_model=DocumentListResponseSchema,
    summary="List knowledge base documents for the organization",
)
async def list_documents(
    status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user=Depends(get_user),
):
    docs, total = await db_client.get_knowledge_base_documents(
        user.selected_organization_id,
        status=status,
        search=search,
        limit=limit,
        offset=offset,
    )
    return DocumentListResponseSchema(
        documents=[_build_document_response(d) for d in docs],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/documents/{document_uuid}",
    response_model=DocumentDetailResponseSchema,
    summary="Get document details and chunk previews",
)
async def get_document(document_uuid: str, user=Depends(get_user)):
    org_id = user.selected_organization_id
    doc = await db_client.get_knowledge_base_document_by_uuid(document_uuid, org_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    chunks = await db_client.get_knowledge_base_chunks_for_document(
        doc.id, org_id, limit=25
    )
    base_data = _build_document_response(doc).model_dump()
    return DocumentDetailResponseSchema(
        **base_data,
        chunks_preview=[
            DocumentChunkPreviewSchema(
                id=c.id,
                chunk_index=c.chunk_index,
                chunk_text=c.chunk_text,
                token_count=c.token_count,
                has_embedding=c.embedding is not None,
            )
            for c in chunks
        ],
    )


@router.get(
    "/documents/{document_uuid}/download",
    response_model=DocumentDownloadResponseSchema,
    summary="Get a download URL for a knowledge base document",
)
async def download_document(document_uuid: str, user=Depends(get_user)):
    org_id = user.selected_organization_id
    doc = await db_client.get_knowledge_base_document_by_uuid(document_uuid, org_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    storage = (
        get_storage_for_backend(doc.storage_backend)
        if doc.storage_backend
        else storage_fs
    )
    url = await storage.aget_signed_url(doc.storage_key, expiration=3600)
    if not url:
        raise HTTPException(status_code=500, detail="Failed to generate download URL")

    return DocumentDownloadResponseSchema(
        download_url=url,
        filename=doc.filename,
        expires_in=3600,
    )


@router.post(
    "/documents/{document_uuid}/reprocess",
    response_model=DocumentResponseSchema,
    summary="Re-parse and re-index a knowledge base document",
)
async def reprocess_document(document_uuid: str, user=Depends(get_user)):
    org_id = user.selected_organization_id
    doc = await db_client.update_knowledge_base_document(
        document_uuid,
        org_id,
        processing_status="pending",
        processing_error=None,
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    await enqueue_job(
        FunctionNames.PROCESS_KNOWLEDGE_BASE_DOCUMENT,
        doc.document_uuid,
        org_id,
        user.id,
    )
    return _build_document_response(doc)


@router.post(
    "/documents/search",
    response_model=DocumentSearchResponseSchema,
    summary="Search indexed knowledge base documents",
)
async def search_documents(
    request: DocumentSearchRequestSchema,
    user=Depends(get_user),
):
    org_id = user.selected_organization_id
    doc_uuids = request.document_uuids
    if doc_uuids is None:
        docs, _ = await db_client.get_knowledge_base_documents(
            org_id, status="completed", limit=500
        )
        doc_uuids = [d.document_uuid for d in docs]

    user_cfg = await db_client.get_user_configurations(user.id)
    embeddings_cfg = getattr(user_cfg, "embeddings", None)

    search_res = await search_knowledge_base(
        organization_id=org_id,
        document_uuids=doc_uuids,
        query=request.query,
        embeddings_config=embeddings_cfg,
        top_k=request.top_k,
    )
    return DocumentSearchResponseSchema(
        query=search_res["query"],
        results=[
            DocumentSearchChunkResultSchema(
                document_uuid=r["document_uuid"],
                filename=r["filename"],
                chunk_index=r["chunk_index"],
                chunk_text=r["chunk_text"],
                score=r["score"],
                match_type=r["match_type"],
            )
            for r in search_res["results"]
        ],
        mode_used=search_res["mode_used"],
    )


@router.delete(
    "/documents/{document_uuid}",
    summary="Delete a knowledge base document and its indexed chunks",
)
async def delete_document(document_uuid: str, user=Depends(get_user)):
    org_id = user.selected_organization_id
    doc = await db_client.delete_knowledge_base_document(document_uuid, org_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    try:
        storage = (
            get_storage_for_backend(doc.storage_backend)
            if doc.storage_backend
            else storage_fs
        )
        if hasattr(storage, "adelete_file"):
            await storage.adelete_file(doc.storage_key)
    except Exception as exc:
        logger.warning(f"Failed deleting storage object '{doc.storage_key}': {exc}")

    return {"status": "deleted", "document_uuid": document_uuid}
