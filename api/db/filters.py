"""Common filter utilities for database queries."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import Float, Integer, and_, cast, func
from sqlalchemy.dialects.postgresql import JSONB

from api.db.models import WorkflowRunModel


def get_workflow_run_order_clause(
    sort_by: Optional[str] = None,
    sort_order: str = "desc",
):
    if sort_by == "duration":
        sort_column = WorkflowRunModel.cost_info.op("->>")(
            "call_duration_seconds"
        ).cast(Float)
    else:
        sort_column = WorkflowRunModel.created_at

    if sort_order == "asc":
        return sort_column.asc().nullslast()
    return sort_column.desc().nullslast()


ATTRIBUTE_FIELD_MAPPING = {
    "dateRange": "created_at",
    "dispositionCode": "gathered_context.mapped_call_disposition",
    "duration": "cost_info.call_duration_seconds",
    "status": "is_completed",
    "tokenUsage": "cost_info.total_cost_usd",
    "runId": "id",
    "workflowId": "workflow_id",
    "callTags": "gathered_context.call_tags",
}


def apply_workflow_run_filters(
    base_query,
    filters: Optional[List[Dict[str, Any]]] = None,
):
    if not filters:
        return base_query

    filter_conditions = []

    for filter_item in filters:
        attribute = filter_item.get("attribute")
        filter_type = filter_item.get("type")
        value = filter_item.get("value", {})

        field = ATTRIBUTE_FIELD_MAPPING.get(attribute)
        if not field or not filter_type:
            continue

        if filter_type == "number" and field == "id":
            if value.get("value") is not None:
                filter_conditions.append(WorkflowRunModel.id == value["value"])

        elif filter_type == "number" and field == "workflow_id":
            if value.get("value") is not None:
                filter_conditions.append(
                    WorkflowRunModel.workflow_id == value["value"]
                )

        elif filter_type == "dateRange" and field == "created_at":
            if value.get("from"):
                filter_conditions.append(
                    WorkflowRunModel.created_at
                    >= datetime.fromisoformat(value["from"])
                )
            if value.get("to"):
                filter_conditions.append(
                    WorkflowRunModel.created_at <= datetime.fromisoformat(value["to"])
                )

        elif (
            filter_type == "multiSelect"
            and field == "gathered_context.mapped_call_disposition"
        ):
            codes = value.get("codes", [])
            if codes:
                filter_conditions.append(
                    cast(WorkflowRunModel.gathered_context, JSONB)
                    .op("->>")("mapped_call_disposition")
                    .in_(codes)
                )

        elif filter_type == "radio" and field == "is_completed":
            status = value.get("status")
            if status == "completed":
                filter_conditions.append(WorkflowRunModel.is_completed == True)
            elif status == "in_progress":
                filter_conditions.append(WorkflowRunModel.is_completed == False)

        elif (
            filter_type in ("tags", "multiSelect")
            and field == "gathered_context.call_tags"
        ):
            tags = value.get("codes", [])
            if tags:
                gathered_context_jsonb = cast(WorkflowRunModel.gathered_context, JSONB)
                call_tags = gathered_context_jsonb.op("->")("call_tags")
                filter_conditions.append(call_tags.op("@>")(func.cast(tags, JSONB)))

        elif filter_type == "numberRange":
            min_val = value.get("min")
            max_val = value.get("max")

            if field == "cost_info.call_duration_seconds":
                duration_text = cast(WorkflowRunModel.usage_info, JSONB).op("->>")(
                    "call_duration_seconds"
                )
                if min_val is not None:
                    filter_conditions.append(cast(duration_text, Integer) >= min_val)
                if max_val is not None:
                    filter_conditions.append(cast(duration_text, Integer) <= max_val)

            elif field == "cost_info.total_cost_usd":
                cost_text = cast(WorkflowRunModel.cost_info, JSONB).op("->>")(
                    "total_cost_usd"
                )
                if min_val is not None:
                    filter_conditions.append(cast(cost_text, Integer) >= min_val)
                if max_val is not None:
                    filter_conditions.append(cast(cost_text, Integer) <= max_val)

    if filter_conditions:
        base_query = base_query.where(and_(*filter_conditions))

    return base_query
