"""Tests for Knowledge Base file parsing, chunking, routes, and node integration."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from api.app import app
from api.routes import knowledge_base as kb_route
from api.schemas.user_configuration import UserConfiguration
from api.services.auth.depends import get_user
from api.services.filesystem.local import LocalFileSystem
from api.services.knowledge_base.chunker import chunk_text
from api.services.knowledge_base.parser import parse_document_file
from api.services.workflow.dto import ReactFlowDTO
from api.services.workflow.workflow_graph import WorkflowGraph


@dataclass
class _FakeDoc:
    id: int
    document_uuid: str
    organization_id: int
    created_by: int
    filename: str
    file_size_bytes: int
    file_hash: str
    mime_type: str
    storage_key: str
    storage_backend: str
    retrieval_mode: str = "chunked"
    processing_status: str = "pending"
    processing_error: str | None = None
    full_text: str | None = None
    total_chunks: int = 0
    embedding_model: str | None = None
    embedding_dimension: int | None = None
    custom_metadata: dict = field(default_factory=dict)
    docling_metadata: dict = field(default_factory=dict)
    source_url: str | None = None
    is_active: bool = True
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class _InMemoryKBDB:
    def __init__(self) -> None:
        self.docs: dict[str, _FakeDoc] = {}
        self.chunks: dict[int, list[SimpleNamespace]] = {}
        self._next_doc_id = 1
        self._next_chunk_id = 1

    async def create_knowledge_base_document(self, **kwargs):
        doc_id = self._next_doc_id
        self._next_doc_id += 1
        doc = _FakeDoc(id=doc_id, **kwargs)
        self.docs[doc.document_uuid] = doc
        return doc

    async def get_knowledge_base_documents(self, organization_id: int, **kwargs):
        status = kwargs.get("status")
        search = kwargs.get("search")
        rows = [
            d
            for d in self.docs.values()
            if d.organization_id == organization_id and d.is_active
        ]
        if status:
            rows = [d for d in rows if d.processing_status == status]
        if search:
            rows = [d for d in rows if search.lower() in d.filename.lower()]
        return rows, len(rows)

    async def get_knowledge_base_document_by_uuid(
        self, document_uuid: str, organization_id: int
    ):
        doc = self.docs.get(document_uuid)
        if not doc or doc.organization_id != organization_id or not doc.is_active:
            return None
        return doc

    async def get_knowledge_base_documents_by_uuids(
        self, document_uuids: list[str], organization_id: int
    ):
        return [
            d
            for u, d in self.docs.items()
            if u in document_uuids and d.organization_id == organization_id and d.is_active
        ]

    async def update_knowledge_base_document(
        self, document_uuid: str, organization_id: int, **updates
    ):
        doc = await self.get_knowledge_base_document_by_uuid(
            document_uuid, organization_id
        )
        if not doc:
            return None
        for k, v in updates.items():
            setattr(doc, k, v)
        return doc

    async def get_knowledge_base_chunks_for_document(
        self, document_id: int, organization_id: int, limit: int = 20
    ):
        return self.chunks.get(document_id, [])[:limit]

    async def delete_knowledge_base_document(
        self, document_uuid: str, organization_id: int
    ):
        doc = await self.get_knowledge_base_document_by_uuid(
            document_uuid, organization_id
        )
        if not doc:
            return None
        doc.is_active = False
        self.chunks.pop(doc.id, None)
        return doc

    async def get_user_configurations(self, user_id: int) -> UserConfiguration:
        return UserConfiguration()


@pytest.fixture(autouse=True)
def _reset_overrides():
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def test_parse_formats_and_chunking(tmp_path: Path):
    txt_file = tmp_path / "policy.txt"
    txt_file.write_text(
        "Refunds are allowed within 30 days.\n\nSupport hours are 9 AM to 5 PM EST.",
        encoding="utf-8",
    )
    parsed_txt = parse_document_file(txt_file, "policy.txt")
    assert "30 days" in parsed_txt.text
    assert parsed_txt.metadata["parser"] == "txt"

    csv_file = tmp_path / "pricing.csv"
    csv_file.write_text("plan,price\nStarter,$19\nPro,$49\n", encoding="utf-8")
    parsed_csv = parse_document_file(csv_file, "pricing.csv")
    assert "plan: Starter, price: $19" in parsed_csv.text

    from docx import Document

    docx_file = tmp_path / "handbook.docx"
    doc = Document()
    doc.add_paragraph("Warranty coverage lasts 2 years from purchase.")
    doc.save(str(docx_file))
    parsed_docx = parse_document_file(docx_file, "handbook.docx")
    assert "2 years" in parsed_docx.text

    chunks = chunk_text(
        ("Paragraph one with details.\n\n" * 40).strip(),
        max_chars=300,
        overlap_chars=50,
    )
    assert len(chunks) > 2
    assert all(len(c.chunk_text) <= 300 for c in chunks)
    assert all(c.token_count > 0 for c in chunks)


def test_knowledge_base_upload_process_list_and_delete(tmp_path: Path, monkeypatch):
    mem_db = _InMemoryKBDB()
    local_fs = LocalFileSystem(base_path=str(tmp_path / "kb_store"))
    enqueued: list[tuple] = []

    async def _fake_enqueue(fn_name, *args):
        enqueued.append((fn_name, args))
        doc_uuid, org_id, _uid = args
        await mem_db.update_knowledge_base_document(
            doc_uuid,
            org_id,
            processing_status="completed",
            total_chunks=2,
            docling_metadata={"indexing_mode": "fulltext"},
        )
        doc = mem_db.docs[doc_uuid]
        mem_db.chunks[doc.id] = [
            SimpleNamespace(
                id=1,
                chunk_index=0,
                chunk_text="Standard delivery takes 3 business days.",
                token_count=7,
                embedding=None,
            )
        ]

    monkeypatch.setattr(kb_route, "db_client", mem_db)
    monkeypatch.setattr(kb_route, "storage_fs", local_fs)
    monkeypatch.setattr(kb_route, "get_storage_for_backend", lambda _b: local_fs)
    monkeypatch.setattr(kb_route, "enqueue_job", _fake_enqueue)

    fake_user = SimpleNamespace(
        id=7,
        email="kb@example.com",
        selected_organization_id=42,
        provider_id="oss_7",
        is_superuser=False,
    )
    app.dependency_overrides[get_user] = lambda: fake_user

    client = TestClient(app)

    # 1. Request upload URL & upload bytes directly via local storage
    url_resp = client.post(
        "/api/v1/knowledge-base/documents/upload-url",
        json={"filename": "faq.md", "mime_type": "text/markdown", "file_size": 128},
    )
    assert url_resp.status_code == 200
    url_data = url_resp.json()
    assert url_data["storage_key"].startswith("knowledge_base/42/")

    # Write file directly to local_fs backing path as PUT upload would
    src_file = tmp_path / "faq.md"
    src_file.write_text("# Shipping\nStandard delivery takes 3 business days.", encoding="utf-8")
    target_path = Path(local_fs.base_path) / url_data["storage_key"]
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(src_file.read_bytes())

    # 2. Process document
    proc_resp = client.post(
        "/api/v1/knowledge-base/documents/process",
        json={
            "document_uuid": url_data["document_uuid"],
            "storage_key": url_data["storage_key"],
            "filename": "faq.md",
            "file_size_bytes": src_file.stat().st_size,
            "mime_type": "text/markdown",
            "retrieval_mode": "chunked",
        },
    )
    assert proc_resp.status_code == 200
    assert len(enqueued) == 1

    # 3. List & inspect details
    list_resp = client.get("/api/v1/knowledge-base/documents")
    assert list_resp.status_code == 200
    docs = list_resp.json()["documents"]
    assert len(docs) == 1
    assert docs[0]["processing_status"] == "completed"

    detail_resp = client.get(
        f"/api/v1/knowledge-base/documents/{url_data['document_uuid']}"
    )
    assert detail_resp.status_code == 200
    assert len(detail_resp.json()["chunks_preview"]) == 1

    # 4. Direct multipart upload also works
    direct_resp = client.post(
        "/api/v1/knowledge-base/documents/upload",
        files={"file": ("notes.txt", b"Office opens at 8am.", "text/plain")},
        data={"retrieval_mode": "full_document"},
    )
    assert direct_resp.status_code == 200
    assert direct_resp.json()["retrieval_mode"] == "full_document"

    # 5. Delete document
    del_resp = client.delete(
        f"/api/v1/knowledge-base/documents/{url_data['document_uuid']}"
    )
    assert del_resp.status_code == 200
    assert client.get(
        f"/api/v1/knowledge-base/documents/{url_data['document_uuid']}"
    ).status_code == 404


def test_workflow_node_accepts_document_uuids():
    dto = ReactFlowDTO.model_validate(
        {
            "nodes": [
                {
                    "id": "start-1",
                    "type": "startCall",
                    "position": {"x": 0, "y": 0},
                    "data": {
                        "name": "Start",
                        "is_start": True,
                        "prompt": "Answer caller questions.",
                        "document_uuids": ["doc-uuid-1"],
                    },
                },
                {
                    "id": "end-1",
                    "type": "endCall",
                    "position": {"x": 200, "y": 0},
                    "data": {
                        "name": "End",
                        "is_end": True,
                        "prompt": "Say goodbye.",
                    },
                },
            ],
            "edges": [
                {
                    "id": "e1",
                    "source": "start-1",
                    "target": "end-1",
                    "data": {"label": "Done", "condition": "Caller is done"},
                }
            ],
        }
    )
    graph = WorkflowGraph(dto)
    assert graph.nodes["start-1"].document_uuids == ["doc-uuid-1"]
