"""Pydantic schemas for Knowledge Base document management and retrieval."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md", ".csv", ".docx", ".json"}
MAX_DOCUMENT_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB

RetrievalMode = Literal["chunked", "full_document"]


class DocumentUploadRequestSchema(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    mime_type: str = Field(default="application/octet-stream")
    file_size: int = Field(..., gt=0, le=MAX_DOCUMENT_SIZE_BYTES)
    custom_metadata: Optional[Dict[str, Any]] = None


class DocumentUploadResponseSchema(BaseModel):
    upload_url: str
    document_uuid: str
    storage_key: str
    expires_in: int = 1800


class ProcessDocumentRequestSchema(BaseModel):
    document_uuid: str
    storage_key: str
    filename: str
    file_size_bytes: int = Field(..., gt=0, le=MAX_DOCUMENT_SIZE_BYTES)
    mime_type: str = Field(default="application/octet-stream")
    retrieval_mode: RetrievalMode = "chunked"
    custom_metadata: Optional[Dict[str, Any]] = None


class DocumentResponseSchema(BaseModel):
    id: int
    document_uuid: str
    organization_id: int
    filename: str
    file_size_bytes: int
    file_hash: str
    mime_type: str
    source_url: Optional[str] = None
    storage_key: str
    storage_backend: str
    processing_status: str
    processing_error: Optional[str] = None
    retrieval_mode: str
    total_chunks: int
    embedding_model: Optional[str] = None
    embedding_dimension: Optional[int] = None
    custom_metadata: Dict[str, Any] = Field(default_factory=dict)
    docling_metadata: Dict[str, Any] = Field(default_factory=dict)
    created_by: int
    created_at: datetime
    updated_at: Optional[datetime] = None


class DocumentListResponseSchema(BaseModel):
    documents: List[DocumentResponseSchema]
    total: int
    limit: int
    offset: int


class DocumentChunkPreviewSchema(BaseModel):
    id: int
    chunk_index: int
    chunk_text: str
    token_count: int
    has_embedding: bool


class DocumentDetailResponseSchema(DocumentResponseSchema):
    chunks_preview: List[DocumentChunkPreviewSchema] = Field(default_factory=list)


class DocumentDownloadResponseSchema(BaseModel):
    download_url: str
    filename: str
    expires_in: int = 3600


class DocumentSearchRequestSchema(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    document_uuids: Optional[List[str]] = None
    top_k: int = Field(default=5, ge=1, le=20)


class DocumentSearchChunkResultSchema(BaseModel):
    document_uuid: str
    filename: str
    chunk_index: int
    chunk_text: str
    score: float
    match_type: str


class DocumentSearchResponseSchema(BaseModel):
    query: str
    results: List[DocumentSearchChunkResultSchema]
    mode_used: str
