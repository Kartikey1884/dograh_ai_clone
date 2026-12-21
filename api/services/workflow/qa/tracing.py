"""No-op tracing stubs for QA analysis."""

from api.db.models import WorkflowRunModel


def extract_trace_id(gathered_context: dict) -> str | None:
    return None


def setup_langfuse_parent_context(workflow_run: WorkflowRunModel):
    return None


def add_qa_span_to_trace(
    parent_ctx,
    model: str,
    messages: list[dict],
    output: str,
    span_name: str,
    system_prompt: str = "",
) -> None:
    return None


def create_node_summary_trace(
    model: str,
    messages: list[dict],
    output: str,
    node_name: str,
    system_prompt: str = "",
) -> str | None:
    return None
