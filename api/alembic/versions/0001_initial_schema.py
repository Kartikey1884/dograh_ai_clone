"""Initial voice-only Dograh Clone database schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-21
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "organizations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider_id", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_organizations_id", "organizations", ["id"])
    op.create_index(
        "ix_organizations_provider_id", "organizations", ["provider_id"], unique=True
    )

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider_id", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "selected_organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id"),
            nullable=True,
        ),
        sa.Column("is_superuser", sa.Boolean(), nullable=True),
        sa.Column("email", sa.String(), nullable=True),
        sa.Column("password_hash", sa.String(), nullable=True),
    )
    op.create_index("ix_users_id", "users", ["id"])
    op.create_index("ix_users_provider_id", "users", ["provider_id"], unique=True)
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "organization_users",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id"),
            primary_key=True,
        ),
    )

    op.create_table(
        "user_configurations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("configuration", sa.JSON(), nullable=False),
        sa.Column("last_validated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_user_configurations_id", "user_configurations", ["id"])

    op.create_table(
        "api_keys",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("key_hash", sa.String(), nullable=False),
        sa.Column("key_prefix", sa.String(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_api_keys_id", "api_keys", ["id"])
    op.create_index("ix_api_keys_organization_id", "api_keys", ["organization_id"])
    op.create_index("ix_api_keys_key_hash", "api_keys", ["key_hash"], unique=True)
    op.create_index("ix_api_keys_active", "api_keys", ["is_active"])

    op.create_table(
        "organization_configurations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("organization_id", "key", name="_organization_key_uc"),
    )
    op.create_index(
        "ix_organization_configurations_id", "organization_configurations", ["id"]
    )
    op.create_index(
        "ix_organization_configurations_organization_id",
        "organization_configurations",
        ["organization_id"],
    )

    op.create_table(
        "folders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id"),
            nullable=False,
        ),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("organization_id", "name", name="uq_folder_org_name"),
    )
    op.create_index("ix_folders_id", "folders", ["id"])
    op.create_index("ix_folders_organization_id", "folders", ["organization_id"])

    op.create_table(
        "workflows",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("workflow_uuid", sa.String(36), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id"),
            nullable=True,
        ),
        sa.Column(
            "folder_id",
            sa.Integer(),
            sa.ForeignKey("folders.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("active", "archived", name="workflow_status"),
            nullable=False,
            server_default=sa.text("'active'::workflow_status"),
        ),
        sa.Column("workflow_definition", sa.JSON(), nullable=False),
        sa.Column("template_context_variables", sa.JSON(), nullable=False),
        sa.Column("call_disposition_codes", sa.JSON(), nullable=False),
        sa.Column(
            "workflow_configurations",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'::json"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("released_definition_id", sa.Integer(), nullable=True),
    )
    op.create_index("ix_workflows_id", "workflows", ["id"])
    op.create_index("ix_workflows_workflow_uuid", "workflows", ["workflow_uuid"], unique=True)
    op.create_index("ix_workflows_folder_id", "workflows", ["folder_id"])
    op.create_index("ix_workflows_name", "workflows", ["name"])

    op.create_table(
        "workflow_definitions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("workflow_hash", sa.String(), nullable=True),
        sa.Column("workflow_json", sa.JSON(), nullable=False),
        sa.Column(
            "workflow_id", sa.Integer(), sa.ForeignKey("workflows.id"), nullable=True
        ),
        sa.Column(
            "is_current", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "status",
            sa.String(),
            nullable=False,
            server_default=sa.text("'published'"),
        ),
        sa.Column("version_number", sa.Integer(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "workflow_configurations",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'::json"),
        ),
        sa.Column(
            "template_context_variables",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'::json"),
        ),
    )
    op.create_index("ix_workflow_definitions_id", "workflow_definitions", ["id"])
    op.create_index(
        "ix_workflow_definitions_workflow_status",
        "workflow_definitions",
        ["workflow_id", "status"],
    )

    op.create_foreign_key(
        "fk_workflows_released_definition_id",
        "workflows",
        "workflow_definitions",
        ["released_definition_id"],
        ["id"],
    )

    op.create_table(
        "workflow_templates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("template_name", sa.String(), nullable=False),
        sa.Column("template_description", sa.String(), nullable=False),
        sa.Column("template_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_workflow_templates_id", "workflow_templates", ["id"])
    op.create_index(
        "ix_workflow_templates_template_name", "workflow_templates", ["template_name"]
    )
    op.create_index(
        "ix_workflow_templates_template_description",
        "workflow_templates",
        ["template_description"],
    )

    op.create_table(
        "workflow_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column(
            "workflow_id", sa.Integer(), sa.ForeignKey("workflows.id"), nullable=False
        ),
        sa.Column(
            "definition_id",
            sa.Integer(),
            sa.ForeignKey("workflow_definitions.id"),
            nullable=True,
        ),
        sa.Column("mode", sa.String(64), nullable=False),
        sa.Column(
            "call_type",
            sa.Enum("inbound", "outbound", name="workflow_call_type"),
            nullable=False,
            server_default=sa.text("'outbound'::workflow_call_type"),
        ),
        sa.Column(
            "state",
            sa.Enum("initialized", "running", "completed", name="workflow_run_state"),
            nullable=False,
            server_default=sa.text("'initialized'::workflow_run_state"),
        ),
        sa.Column("is_completed", sa.Boolean(), nullable=True),
        sa.Column("recording_url", sa.String(), nullable=True),
        sa.Column("transcript_url", sa.String(), nullable=True),
        sa.Column(
            "storage_backend",
            sa.Enum("s3", "minio", "local", name="storage_backend"),
            nullable=False,
            server_default=sa.text("'minio'::storage_backend"),
        ),
        sa.Column("usage_info", sa.JSON(), nullable=False),
        sa.Column("cost_info", sa.JSON(), nullable=False),
        sa.Column("initial_context", sa.JSON(), nullable=False),
        sa.Column("gathered_context", sa.JSON(), nullable=False),
        sa.Column(
            "logs", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")
        ),
        sa.Column("annotations", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("public_access_token", sa.String(36), nullable=True),
    )
    op.create_index("ix_workflow_runs_id", "workflow_runs", ["id"])
    op.create_index(
        "idx_workflow_runs_public_access_token",
        "workflow_runs",
        ["public_access_token"],
        unique=True,
        postgresql_where=sa.text("public_access_token IS NOT NULL"),
    )
    op.create_index("idx_workflow_runs_workflow_id", "workflow_runs", ["workflow_id"])

    op.create_table(
        "embed_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("token", sa.String(255), nullable=False),
        sa.Column(
            "workflow_id",
            sa.Integer(),
            sa.ForeignKey("workflows.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("allowed_domains", sa.JSON(), nullable=True),
        sa.Column("settings", sa.JSON(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("usage_limit", sa.Integer(), nullable=True),
        sa.Column("usage_count", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_embed_tokens_id", "embed_tokens", ["id"])
    op.create_index("ix_embed_tokens_token", "embed_tokens", ["token"], unique=True)
    op.create_index("ix_embed_tokens_workflow_id", "embed_tokens", ["workflow_id"])
    op.create_index(
        "ix_embed_tokens_organization_id", "embed_tokens", ["organization_id"]
    )
    op.create_index("ix_embed_tokens_is_active", "embed_tokens", ["is_active"])

    op.create_table(
        "embed_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("session_token", sa.String(255), nullable=False),
        sa.Column(
            "embed_token_id",
            sa.Integer(),
            sa.ForeignKey("embed_tokens.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "workflow_run_id",
            sa.Integer(),
            sa.ForeignKey("workflow_runs.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("client_ip", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.String(500), nullable=True),
        sa.Column("origin", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_embed_sessions_id", "embed_sessions", ["id"])
    op.create_index(
        "ix_embed_sessions_session_token",
        "embed_sessions",
        ["session_token"],
        unique=True,
    )
    op.create_index("ix_embed_sessions_expires_at", "embed_sessions", ["expires_at"])

    op.create_table(
        "external_credentials",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("credential_uuid", sa.String(36), nullable=False),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column(
            "credential_type",
            sa.Enum(
                "none",
                "api_key",
                "bearer_token",
                "basic_auth",
                "custom_header",
                name="webhook_credential_type",
            ),
            nullable=False,
        ),
        sa.Column("credential_data", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint(
            "organization_id", "name", name="unique_org_credential_name"
        ),
    )
    op.create_index("ix_external_credentials_id", "external_credentials", ["id"])
    op.create_index(
        "ix_external_credentials_credential_uuid",
        "external_credentials",
        ["credential_uuid"],
        unique=True,
    )
    op.create_index(
        "ix_webhook_credentials_organization_id",
        "external_credentials",
        ["organization_id"],
    )
    op.create_index(
        "ix_webhook_credentials_uuid", "external_credentials", ["credential_uuid"]
    )

    op.create_table(
        "tools",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tool_uuid", sa.String(36), nullable=False),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column(
            "category",
            sa.Enum(
                "http_api",
                "end_call",
                "calculator",
                "mcp",
                "native",
                "integration",
                name="tool_category",
            ),
            nullable=False,
        ),
        sa.Column("icon", sa.String(50), nullable=True),
        sa.Column("icon_color", sa.String(7), nullable=True),
        sa.Column(
            "status",
            sa.Enum("active", "archived", name="tool_status"),
            nullable=False,
            server_default=sa.text("'active'::tool_status"),
        ),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_tools_id", "tools", ["id"])
    op.create_index("ix_tools_tool_uuid", "tools", ["tool_uuid"], unique=True)
    op.create_index("ix_tools_organization_id", "tools", ["organization_id"])
    op.create_index("ix_tools_uuid", "tools", ["tool_uuid"])
    op.create_index("ix_tools_status", "tools", ["status"])
    op.create_index("ix_tools_category", "tools", ["category"])

    op.create_table(
        "workflow_recordings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("recording_id", sa.String(64), nullable=False),
        sa.Column(
            "workflow_id",
            sa.Integer(),
            sa.ForeignKey("workflows.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tts_provider", sa.String(), nullable=True),
        sa.Column("tts_model", sa.String(), nullable=True),
        sa.Column("tts_voice_id", sa.String(), nullable=True),
        sa.Column("transcript", sa.Text(), nullable=False),
        sa.Column("storage_key", sa.String(), nullable=False),
        sa.Column(
            "storage_backend",
            sa.Enum("s3", "minio", "local", name="recording_storage_backend"),
            nullable=False,
            server_default=sa.text("'minio'::recording_storage_backend"),
        ),
        sa.Column(
            "recording_metadata",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'::json"),
        ),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint(
            "recording_id",
            "organization_id",
            name="uq_workflow_recordings_recording_id_org",
        ),
    )
    op.create_index("ix_workflow_recordings_id", "workflow_recordings", ["id"])
    op.create_index(
        "ix_workflow_recordings_workflow_id", "workflow_recordings", ["workflow_id"]
    )
    op.create_index(
        "ix_workflow_recordings_org_id", "workflow_recordings", ["organization_id"]
    )
    op.create_index(
        "ix_workflow_recordings_recording_id", "workflow_recordings", ["recording_id"]
    )


def downgrade() -> None:
    op.drop_table("workflow_recordings")
    op.drop_table("tools")
    op.drop_table("external_credentials")
    op.drop_table("embed_sessions")
    op.drop_table("embed_tokens")
    op.drop_table("workflow_runs")
    op.drop_table("workflow_templates")
    op.drop_constraint(
        "fk_workflows_released_definition_id", "workflows", type_="foreignkey"
    )
    op.drop_table("workflow_definitions")
    op.drop_table("workflows")
    op.drop_table("folders")
    op.drop_table("organization_configurations")
    op.drop_table("api_keys")
    op.drop_table("user_configurations")
    op.drop_table("organization_users")
    op.drop_table("users")
    op.drop_table("organizations")

    for enum_name in (
        "recording_storage_backend",
        "tool_status",
        "tool_category",
        "webhook_credential_type",
        "storage_backend",
        "workflow_run_state",
        "workflow_call_type",
        "workflow_status",
    ):
        postgresql.ENUM(name=enum_name).drop(op.get_bind(), checkfirst=True)
