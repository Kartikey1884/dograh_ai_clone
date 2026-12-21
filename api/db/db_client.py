from api.db.api_key_client import APIKeyClient
from api.db.embed_token_client import EmbedTokenClient
from api.db.folder_client import FolderClient
from api.db.knowledge_base_client import KnowledgeBaseClient
from api.db.organization_client import OrganizationClient
from api.db.organization_configuration_client import OrganizationConfigurationClient
from api.db.tool_client import ToolClient
from api.db.user_client import UserClient
from api.db.webhook_credential_client import WebhookCredentialClient
from api.db.workflow_client import WorkflowClient
from api.db.workflow_recording_client import WorkflowRecordingClient
from api.db.workflow_run_client import WorkflowRunClient
from api.db.workflow_template_client import WorkflowTemplateClient


class DBClient(
    WorkflowClient,
    WorkflowRunClient,
    UserClient,
    OrganizationClient,
    OrganizationConfigurationClient,
    WorkflowTemplateClient,
    APIKeyClient,
    EmbedTokenClient,
    WebhookCredentialClient,
    ToolClient,
    WorkflowRecordingClient,
    FolderClient,
    KnowledgeBaseClient,
):
    """Unified database client for voice workflows, recordings, embeds, and tools."""

    pass
