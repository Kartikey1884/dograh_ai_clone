from enum import Enum


class Environment(Enum):
    LOCAL = "local"
    PRODUCTION = "production"
    TEST = "test"


class CallType(Enum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"


class WorkflowRunMode(Enum):
    WEBRTC = "webrtc"
    SMALLWEBRTC = "smallwebrtc"


class StorageBackend(Enum):
    """Storage backend enumeration."""

    S3 = "s3"
    MINIO = "minio"
    LOCAL = "local"

    @classmethod
    def get_current_backend(cls):
        """Get current backend based on ENABLE_AWS_S3 and STORAGE_BACKEND flags."""
        from api.constants import ENABLE_AWS_S3, STORAGE_BACKEND

        if ENABLE_AWS_S3:
            return cls.S3
        if STORAGE_BACKEND == cls.LOCAL.value:
            return cls.LOCAL
        return cls.MINIO


class WorkflowRunState(Enum):
    INITIALIZED = "initialized"
    RUNNING = "running"
    COMPLETED = "completed"


class OrganizationConfigurationKey(Enum):
    DISPOSITION_CODE_MAPPING = "DISPOSITION_CODE_MAPPING"
    DISPOSITION_MESSAGE_TEMPLATE = "DISPOSITION_MESSAGE_TEMPLATE"


class WorkflowStatus(Enum):
    """Workflow status values"""

    ACTIVE = "active"
    ARCHIVED = "archived"


class WebhookCredentialType(Enum):
    """Webhook credential authentication types"""

    NONE = "none"
    API_KEY = "api_key"
    BEARER_TOKEN = "bearer_token"
    BASIC_AUTH = "basic_auth"
    CUSTOM_HEADER = "custom_header"


class ToolCategory(Enum):
    """Tool category types (voice & tools phase)."""

    HTTP_API = "http_api"
    END_CALL = "end_call"
    CALCULATOR = "calculator"
    NATIVE = "native"
    INTEGRATION = "integration"
    MCP = "mcp"


class ToolStatus(Enum):
    """Tool status values"""

    ACTIVE = "active"
    ARCHIVED = "archived"
    DRAFT = "draft"
