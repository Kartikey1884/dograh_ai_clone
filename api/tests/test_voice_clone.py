"""Verification tests for the voice-only Dograh Clone backend."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from api.app import app
from api.enums import ToolCategory
from api.routes import auth as auth_route
from api.routes import user as user_route
from api.schemas.tool import CreateToolRequest
from api.schemas.user_configuration import UserConfiguration
from api.services.auth.depends import get_user
from api.services.configuration.defaults import DEFAULT_SERVICE_PROVIDERS
from api.services.configuration.registry import REGISTRY, ServiceProviders, ServiceType
from api.services.filesystem.local import LocalFileSystem
from api.services.workflow.dto import ReactFlowDTO
from api.services.workflow.template_builder import build_starter_voice_workflow
from api.services.workflow.workflow_graph import WorkflowGraph


@dataclass
class _FakeOrg:
    id: int
    provider_id: str


@dataclass
class _FakeUser:
    id: int
    email: str
    password_hash: str
    provider_id: str
    selected_organization_id: int | None = None
    is_superuser: bool = False
    _orgs: list[int] = field(default_factory=list)


class _InMemoryAuthUserDB:
    def __init__(self) -> None:
        self.users_by_email: dict[str, _FakeUser] = {}
        self.users_by_id: dict[int, _FakeUser] = {}
        self.orgs: dict[str, _FakeOrg] = {}
        self.configs: dict[int, UserConfiguration] = {}
        self._next_user_id = 1
        self._next_org_id = 1

    async def get_user_by_email(self, email: str):
        return self.users_by_email.get(email)

    async def create_user_with_email(
        self, email: str, password_hash: str, name: str | None = None
    ):
        uid = self._next_user_id
        self._next_user_id += 1
        user = _FakeUser(
            id=uid,
            email=email,
            password_hash=password_hash,
            provider_id=f"oss_test_{uid}",
        )
        self.users_by_email[email] = user
        self.users_by_id[uid] = user
        return user

    async def get_or_create_organization_by_provider_id(
        self, org_provider_id: str, user_id: int
    ):
        if org_provider_id in self.orgs:
            return self.orgs[org_provider_id], False
        oid = self._next_org_id
        self._next_org_id += 1
        org = _FakeOrg(id=oid, provider_id=org_provider_id)
        self.orgs[org_provider_id] = org
        return org, True

    async def add_user_to_organization(self, user_id: int, org_id: int) -> None:
        self.users_by_id[user_id]._orgs.append(org_id)

    async def update_user_selected_organization(self, user_id: int, org_id: int) -> None:
        self.users_by_id[user_id].selected_organization_id = org_id

    async def get_user_configurations(self, user_id: int) -> UserConfiguration:
        return self.configs.get(user_id, UserConfiguration())

    async def update_user_configuration(
        self, user_id: int, cfg: UserConfiguration
    ) -> UserConfiguration:
        self.configs[user_id] = cfg
        return cfg


@pytest.fixture(autouse=True)
def _clear_dependency_overrides():
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def test_health_and_excluded_routes():
    client = TestClient(app)
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["auth_provider"] == "local"

    for excluded_path in (
        "/api/v1/organizations/telephony-configs",
        "/api/v1/organizations/langfuse-credentials",
        "/api/v1/organizations/campaign-defaults",
        "/api/v1/organizations/usage/mps-credits",
        "/api/v1/organizations/usage/current-period",
        "/api/v1/campaign",
        "/api/v1/user/service-keys",
        "/api/v1/public/agent/some-trigger",
    ):
        assert client.get(excluded_path).status_code in (404, 405)


def test_defaults_exclude_dograh_and_include_embeddings():
    client = TestClient(app)
    resp = client.get("/api/v1/user/configurations/defaults")
    assert resp.status_code == 200
    data = resp.json()

    assert set(data.keys()) == {
        "llm",
        "tts",
        "stt",
        "realtime",
        "embeddings",
        "default_providers",
    }
    assert ServiceType.EMBEDDINGS in REGISTRY
    assert not hasattr(ServiceProviders, "DOGRAH")

    for section in ("llm", "tts", "stt", "realtime", "embeddings"):
        assert "dograh" not in data[section]

    assert "dograh" not in DEFAULT_SERVICE_PROVIDERS.values()
    assert DEFAULT_SERVICE_PROVIDERS["embeddings"] == "openai"

    with pytest.raises(ValidationError):
        UserConfiguration.model_validate(
            {"llm": {"provider": "dograh", "model": "default", "api_key": "mps_123"}}
        )


def test_node_types_and_voice_workflow_validation():
    fake_user = SimpleNamespace(
        id=1,
        email="voice@example.com",
        selected_organization_id=1,
        provider_id="oss_test_1",
        is_superuser=False,
    )
    app.dependency_overrides[get_user] = lambda: fake_user

    client = TestClient(app)
    resp = client.get("/api/v1/node-types")
    assert resp.status_code == 200
    node_names = {n["name"] for n in resp.json()["node_types"]}

    assert {"startCall", "agentNode", "endCall", "globalNode", "webhook", "qa"}.issubset(
        node_names
    )
    assert "trigger" not in node_names

    for node in resp.json()["node_types"]:
        prop_names = {p["name"] for p in node["properties"]}
        if node["name"] in ("startCall", "agentNode"):
            assert "document_uuids" in prop_names
        else:
            assert "document_uuids" not in prop_names

    starter = build_starter_voice_workflow(
        call_type="INBOUND",
        use_case="Appointment Scheduling",
        activity_description="Collect caller preferred date and time.",
    )
    dto = ReactFlowDTO.model_validate(starter["workflow_definition"])
    graph = WorkflowGraph(dto)
    assert graph is not None

    with pytest.raises(ValidationError):
        ReactFlowDTO.model_validate(
            {
                "nodes": [
                    {
                        "id": "t-1",
                        "type": "trigger",
                        "position": {"x": 0, "y": 0},
                        "data": {"name": "API Trigger"},
                    }
                ],
                "edges": [],
            }
        )


def test_tool_categories_supported_and_transfer_call_removed():
    assert not hasattr(ToolCategory, "TRANSFER_CALL")

    http_tool = CreateToolRequest.model_validate(
        {
            "category": "http_api",
            "name": "Check Order",
            "definition": {
                "schema_version": 1,
                "type": "http_api",
                "config": {"method": "GET", "url": "https://api.example.com/orders"},
            },
        }
    )
    assert http_tool.category == "http_api"

    end_tool = CreateToolRequest.model_validate(
        {
            "category": "end_call",
            "name": "End Call",
            "definition": {
                "schema_version": 1,
                "type": "end_call",
                "config": {"messageType": "none"},
            },
        }
    )
    assert end_tool.category == "end_call"

    calc_tool = CreateToolRequest.model_validate(
        {
            "category": "calculator",
            "name": "Calculator",
            "definition": {"schema_version": 1, "type": "calculator"},
        }
    )
    assert calc_tool.category == "calculator"

    mcp_tool = CreateToolRequest.model_validate(
        {
            "category": "mcp",
            "name": "CRM MCP",
            "definition": {
                "schema_version": 1,
                "type": "mcp",
                "config": {"url": "https://mcp.example.com/sse"},
            },
        }
    )
    assert mcp_tool.category == "mcp"

    with pytest.raises(ValidationError):
        CreateToolRequest.model_validate(
            {
                "category": "transfer_call",
                "name": "Transfer",
                "definition": {
                    "schema_version": 1,
                    "type": "transfer_call",
                    "config": {"destination": "+14155551234"},
                },
            }
        )


def test_signup_login_has_no_inbuilt_credits_or_mps_defaults(monkeypatch):
    mem_db = _InMemoryAuthUserDB()
    monkeypatch.setattr(auth_route, "db_client", mem_db)
    monkeypatch.setattr(user_route, "db_client", mem_db)

    client = TestClient(app)

    signup_resp = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "builder@example.com",
            "password": "strong-password-123",
            "name": "Voice Builder",
        },
    )
    assert signup_resp.status_code == 200
    token = signup_resp.json()["token"]
    assert signup_resp.json()["user"]["organization_id"] == 1

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "builder@example.com", "password": "strong-password-123"},
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["token"]

    # Configure dependency override via resolved user to inspect initial user config
    user_obj = mem_db.users_by_email["builder@example.com"]
    app.dependency_overrides[get_user] = lambda: user_obj

    cfg_resp = client.get("/api/v1/user/configurations/user")
    assert cfg_resp.status_code == 200
    cfg = cfg_resp.json()
    assert cfg["llm"] is None
    assert cfg["tts"] is None
    assert cfg["stt"] is None
    assert cfg["realtime"] is None
    assert cfg["embeddings"] is None
    assert cfg["is_realtime"] is False
    assert "test_phone_number" not in cfg
    assert "organization_pricing" not in cfg


def test_voices_catalog_works_without_mps(monkeypatch):
    mem_db = _InMemoryAuthUserDB()
    fake_user = SimpleNamespace(
        id=99,
        email="voices@example.com",
        selected_organization_id=1,
        provider_id="oss_99",
        is_superuser=False,
    )
    monkeypatch.setattr(user_route, "db_client", mem_db)
    app.dependency_overrides[get_user] = lambda: fake_user

    client = TestClient(app)
    for provider in ("deepgram", "sarvam", "rime", "supertonic", "elevenlabs", "cartesia"):
        resp = client.get(f"/api/v1/user/configurations/voices/{provider}")
        assert resp.status_code == 200
        body = resp.json()
        assert body["provider"] == provider
        assert len(body["voices"]) > 0

    assert client.get("/api/v1/user/configurations/voices/dograh").status_code == 422


@pytest.mark.asyncio
async def test_local_filesystem_roundtrip(tmp_path: Path):
    fs = LocalFileSystem(base_path=str(tmp_path / "store"))
    src_file = tmp_path / "input.wav"
    src_file.write_bytes(b"hello-voice")

    assert await fs.aupload_file(str(src_file), "recordings/test.wav") is True
    meta = await fs.aget_file_metadata("recordings/test.wav")
    assert meta is not None and meta["size"] == len(b"hello-voice")

    dl_path = tmp_path / "downloaded.wav"
    assert await fs.adownload_file("recordings/test.wav", str(dl_path)) is True
    assert dl_path.read_bytes() == b"hello-voice"

    assert await fs.acopy_file("recordings/test.wav", "recordings/copy.wav") is True
    assert await fs.aget_file_metadata("recordings/copy.wav") is not None

    put_url = await fs.aget_presigned_put_url("recordings/up.wav")
    get_url = await fs.aget_signed_url("recordings/test.wav")
    assert put_url and "/api/v1/storage/local/recordings/up.wav" in put_url
    assert get_url and "/api/v1/storage/local/recordings/test.wav" in get_url
