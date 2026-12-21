"""Custom tool management for PipecatEngine.

This module handles fetching, registering, and executing user-defined tools
during workflow execution.
"""

from __future__ import annotations

import asyncio
import re
import time
import uuid
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from loguru import logger
from pipecat.adapters.schemas.function_schema import FunctionSchema
from pipecat.frames.frames import (
    FunctionCallResultProperties,
    TTSSpeakFrame,
)
from api.services.pipecat.audio_playback import build_tts_speak_frame, play_audio
from api.utils.pipecat_enums import EndTaskReason
from pipecat.services.llm_service import FunctionCallParams

from api.db import db_client
from api.enums import ToolCategory
from api.services.knowledge_base.retrieval import search_knowledge_base as run_kb_search
from api.services.workflow.tools.calculator import get_calculator_tools, safe_calculator
from api.services.workflow.tools.custom_tool import (
    execute_http_tool,
    tool_to_function_schema,
)

if TYPE_CHECKING:
    from api.services.workflow.mcp_tool_session import McpToolSession
    from api.services.workflow.pipecat_engine import PipecatEngine


def get_function_schema(
    function_name: str,
    description: str,
    *,
    properties: Dict[str, Any] | None = None,
    required: List[str] | None = None,
) -> FunctionSchema:
    """Create a FunctionSchema definition that can later be transformed into
    the provider-specific format (OpenAI, Gemini, etc.).

    The helper keeps the public signature backward-compatible – callers that
    only pass ``function_name`` and ``description`` continue to work and will
    define a parameter-less function.
    """

    return FunctionSchema(
        name=function_name,
        description=description,
        properties=properties or {},
        required=required or [],
    )


class CustomToolManager:
    """Manager for custom tool registration and execution.

    This class handles:
      1. Fetching tools from the database based on tool UUIDs
      2. Converting tools to LLM function schemas
      3. Registering tool execution handlers with the LLM
      4. Executing tools when invoked by the LLM
    """

    def __init__(self, engine: "PipecatEngine") -> None:
        self._engine = engine

    async def _play_config_message(
        self, config: dict, *, append_to_context: bool = False
    ) -> bool:
        """Play a message from tool config — text or pre-recorded audio.

        Returns True if a message was queued, False otherwise.
        """
        message_type = config.get("messageType", "none")

        if message_type == "audio":
            recording_pk = config.get("audioRecordingId")
            if recording_pk and self._engine._fetch_recording_audio:
                result = await self._engine._fetch_recording_audio(
                    recording_pk=int(recording_pk)
                )
                if result:
                    await play_audio(
                        result.audio,
                        sample_rate=self._engine._audio_config.pipeline_sample_rate
                        if self._engine._audio_config
                        else 16000,
                        queue_frame=self._engine._transport_output.queue_frame,
                        transcript=result.transcript,
                        persist_to_logs=True,
                    )
                    return True
                else:
                    logger.warning(f"Failed to fetch recording pk={recording_pk}")
            return False

        if message_type == "custom":
            custom_message = config.get("customMessage", "")
            if custom_message:
                await self._engine.task.queue_frame(
                    build_tts_speak_frame(
                        custom_message,
                        append_to_context=append_to_context,
                        persist_to_logs=True,
                    )
                )
                return True

        return False

    async def get_organization_id(self) -> Optional[int]:
        """Get the organization ID from the engine (shared cache)."""
        return await self._engine._get_organization_id()

    async def get_tool_schemas(
        self,
        tool_uuids: list[str],
        mcp_tool_filters: Optional[dict[str, list[str]]] = None,
    ) -> list[FunctionSchema]:
        """Fetch custom tools and convert them to function schemas.

        Args:
            tool_uuids: List of tool UUIDs to fetch
            mcp_tool_filters: Optional per-node filter mapping tool_uuid → list of
                raw MCP tool names to expose. None (default) exposes all tools.
                Empty dict or entry with [] suppresses all tools for that uuid.

        Returns:
            List of FunctionSchema objects for LLM
        """
        organization_id = await self.get_organization_id()
        if not organization_id:
            logger.warning("Cannot fetch custom tools: organization_id not available")
            return []

        try:
            tools = await db_client.get_tools_by_uuids(tool_uuids, organization_id)

            schemas: list[FunctionSchema] = []
            for tool in tools:
                if tool.category == ToolCategory.CALCULATOR.value:
                    # Built-in calculator: return pre-defined schemas
                    for tool_def in get_calculator_tools():
                        func = tool_def["function"]
                        schemas.append(
                            get_function_schema(
                                func["name"],
                                func["description"],
                                properties=func["parameters"]["properties"],
                                required=func["parameters"]["required"],
                            )
                        )
                    continue

                if tool.category == ToolCategory.MCP.value:
                    session = self._engine._mcp_sessions.get(tool.tool_uuid)
                    if session is None or not session.available:
                        logger.warning(
                            f"MCP tool '{tool.name}' ({tool.tool_uuid}) "
                            f"unavailable; skipping"
                        )
                        continue
                    allowed = (
                        None
                        if mcp_tool_filters is None
                        else set(mcp_tool_filters.get(tool.tool_uuid, []))
                    )
                    schemas.extend(session.function_schemas(allowed))
                    continue

                raw_schema = tool_to_function_schema(tool)
                function_name = raw_schema["function"]["name"]

                # Convert to FunctionSchema object for compatibility with update_llm_context
                func_schema = get_function_schema(
                    function_name,
                    raw_schema["function"]["description"],
                    properties=raw_schema["function"]["parameters"].get(
                        "properties", {}
                    ),
                    required=raw_schema["function"]["parameters"].get("required", []),
                )
                schemas.append(func_schema)

            logger.debug(
                f"Loaded {len(schemas)} custom tools for node: "
                f"{[s.name for s in schemas]}"
            )
            return schemas

        except Exception as e:
            logger.error(f"Failed to fetch custom tools: {e}")
            return []

    async def register_handlers(
        self,
        tool_uuids: list[str],
        mcp_tool_filters: Optional[dict[str, list[str]]] = None,
    ) -> None:
        """Register custom tool execution handlers with the LLM.

        Args:
            tool_uuids: List of tool UUIDs to register handlers for
            mcp_tool_filters: Optional per-node filter mapping tool_uuid → list of
                raw MCP tool names to expose. None (default) exposes all tools.
                Empty dict or entry with [] suppresses all tools for that uuid.
        """
        organization_id = await self.get_organization_id()
        if not organization_id:
            logger.warning(
                "Cannot register custom tool handlers: organization_id not available"
            )
            return

        try:
            tools = await db_client.get_tools_by_uuids(tool_uuids, organization_id)

            for tool in tools:
                if tool.category == ToolCategory.CALCULATOR.value:
                    self._register_calculator_handler()
                    logger.debug(
                        f"Registered calculator tool handler "
                        f"(tool_uuid: {tool.tool_uuid})"
                    )
                    continue

                if tool.category == ToolCategory.MCP.value:
                    session = self._engine._mcp_sessions.get(tool.tool_uuid)
                    if session is None or not session.available:
                        logger.warning(
                            f"MCP tool '{tool.name}' ({tool.tool_uuid}) "
                            f"unavailable; skipping handler registration"
                        )
                        continue
                    allowed = (
                        None
                        if mcp_tool_filters is None
                        else set(mcp_tool_filters.get(tool.tool_uuid, []))
                    )
                    mcp_schemas = session.function_schemas(allowed)
                    for fs in mcp_schemas:
                        self._engine.llm.register_function(
                            fs.name,
                            self._create_mcp_handler(session, fs.name),
                            timeout_secs=session.call_timeout_secs,
                        )
                    logger.debug(
                        f"Registered {len(mcp_schemas)} MCP "
                        f"handlers for tool '{tool.name}' ({tool.tool_uuid})"
                    )
                    continue

                schema = tool_to_function_schema(tool)
                function_name = schema["function"]["name"]

                # Create and register the handler
                handler, timeout_secs = self._create_handler(tool, function_name)
                self._engine.llm.register_function(
                    function_name,
                    handler,
                    timeout_secs=timeout_secs,
                )

                logger.debug(
                    f"Registered custom tool handler: {function_name} "
                    f"(tool_uuid: {tool.tool_uuid})"
                )

        except Exception as e:
            logger.error(f"Failed to register custom tool handlers: {e}")

    def _create_handler(self, tool: Any, function_name: str):
        """Create a handler function for a tool based on its category.

        Args:
            tool: The ToolModel instance
            function_name: The function name used by the LLM

        Returns:
            Async handler function for the tool
        """
        timeout_secs: Optional[float] = None

        if tool.category == ToolCategory.END_CALL.value:
            handler = self._create_end_call_handler(tool, function_name)
        else:
            timeout_ms = ((tool.definition or {}).get("config", {}) or {}).get(
                "timeout_ms", 5000
            )
            timeout_secs = float(timeout_ms) / 1000
            handler = self._create_http_tool_handler(tool, function_name)

        return handler, timeout_secs

    def _register_calculator_handler(self) -> None:
        """Register the built-in calculator function with the LLM."""

        async def calculate_func(function_call_params: FunctionCallParams) -> None:
            logger.info("LLM Function Call EXECUTED: safe_calculator")
            logger.info(f"Arguments: {function_call_params.arguments}")
            try:
                expr = function_call_params.arguments.get("expression", "")
                result = safe_calculator(expr)
                await function_call_params.result_callback(
                    {"expression": expr, "result": result}
                )
            except Exception as e:
                await function_call_params.result_callback({"error": str(e)})

        self._engine.llm.register_function("safe_calculator", calculate_func)

    def _create_http_tool_handler(self, tool: Any, function_name: str):
        """Create a handler function for an HTTP API tool.

        Args:
            tool: The ToolModel instance
            function_name: The function name used by the LLM

        Returns:
            Async handler function for the HTTP API tool
        """

        async def http_tool_handler(
            function_call_params: FunctionCallParams,
        ) -> None:
            logger.info(f"HTTP Tool EXECUTED: {function_name}")
            logger.info(f"Arguments: {function_call_params.arguments}")

            try:
                # Queue custom message before executing the API call
                # Queue custom message (text or audio) before executing the API call
                config = tool.definition.get("config", {}) if tool.definition else {}
                custom_msg_type = config.get("customMessageType", "text")
                custom_message = config.get("customMessage", "")
                if custom_msg_type == "audio":
                    recording_pk = config.get("customMessageRecordingId")
                    if recording_pk and self._engine._fetch_recording_audio:
                        logger.info(
                            f"Playing audio message before HTTP tool: pk={recording_pk}"
                        )
                        self._engine._queued_speech_mute_state = "waiting"
                        result = await self._engine._fetch_recording_audio(
                            recording_pk=int(recording_pk)
                        )
                        if result:
                            await play_audio(
                                result.audio,
                                sample_rate=self._engine._audio_config.pipeline_sample_rate
                                if self._engine._audio_config
                                else 16000,
                                queue_frame=self._engine._transport_output.queue_frame,
                                transcript=result.transcript,
                                persist_to_logs=True,
                            )
                elif custom_message:
                    logger.info(
                        f"Playing custom message before HTTP tool: {custom_message}"
                    )
                    self._engine._queued_speech_mute_state = "waiting"
                    await self._engine.task.queue_frame(
                        build_tts_speak_frame(
                            custom_message,
                            append_to_context=False,
                            persist_to_logs=True,
                        )
                    )

                result = await execute_http_tool(
                    tool=tool,
                    arguments=function_call_params.arguments,
                    call_context_vars=self._engine._call_context_vars,
                    gathered_context_vars=self._engine._gathered_context,
                    organization_id=await self.get_organization_id(),
                )

                await function_call_params.result_callback(result)

            except Exception as e:
                logger.error(f"HTTP tool '{function_name}' execution failed: {e}")
                await function_call_params.result_callback(
                    {"status": "error", "error": str(e)}
                )

        return http_tool_handler

    def _create_mcp_handler(self, session: "McpToolSession", function_name: str):
        """Create a handler that proxies an LLM function call to a live MCP
        session. Errors are returned to the LLM as structured text so the
        agent can recover verbally; the call is never crashed."""

        async def mcp_tool_handler(
            function_call_params: FunctionCallParams,
        ) -> None:
            logger.info(f"MCP Tool EXECUTED: {function_name}")
            logger.info(f"Arguments: {function_call_params.arguments}")
            try:
                result = await session.call(
                    function_name, function_call_params.arguments or {}
                )
                await function_call_params.result_callback(result)
            except Exception as e:
                logger.error(f"MCP tool '{function_name}' failed: {e}")
                await function_call_params.result_callback(
                    {"status": "error", "error": str(e)}
                )

        return mcp_tool_handler

    def _create_end_call_handler(self, tool: Any, function_name: str):
        """Create a handler function for an end call tool.

        Args:
            tool: The ToolModel instance
            function_name: The function name used by the LLM

        Returns:
            Async handler function for the end call tool
        """
        # Don't run LLM after end call - we're terminating
        properties = FunctionCallResultProperties(run_llm=False)

        async def end_call_handler(
            function_call_params: FunctionCallParams,
        ) -> None:
            logger.info(f"End Call Tool EXECUTED: {function_name}")

            try:
                # Get the end call configuration
                config = tool.definition.get("config", {})

                # Handle end call reason if enabled
                end_call_reason_enabled = config.get("endCallReason", False)
                if end_call_reason_enabled:
                    reason = (
                        function_call_params.arguments.get("reason", "")
                        or "end_call_tool"
                    )
                    logger.info(f"End call reason: {reason}")
                    self._engine._gathered_context["call_disposition"] = reason
                    call_tags = self._engine._gathered_context.get("call_tags", [])
                    if "end_call_tool" not in call_tags:
                        call_tags.append("end_call_tool")
                    self._engine._gathered_context["call_tags"] = call_tags

                # Send result callback first
                await function_call_params.result_callback(
                    {"status": "success", "action": "ending_call"},
                    properties=properties,
                )

                played = await self._play_config_message(config)
                if played:
                    # End the call after the message (not immediately)
                    await self._engine.end_call_with_reason(
                        EndTaskReason.END_CALL_TOOL_REASON.value,
                        abort_immediately=False,
                    )
                else:
                    # No message - end call immediately
                    logger.info("Ending call immediately (no goodbye message)")
                    await self._engine.end_call_with_reason(
                        EndTaskReason.END_CALL_TOOL_REASON.value, abort_immediately=True
                    )

            except Exception as e:
                logger.error(f"End call tool '{function_name}' execution failed: {e}")
                # Still try to end the call even if there's an error
                await self._engine.end_call_with_reason(
                    EndTaskReason.UNEXPECTED_ERROR.value, abort_immediately=True
                )

        return end_call_handler

    async def get_kb_tool_schemas(
        self, document_uuids: list[str]
    ) -> list[FunctionSchema]:
        """Return the knowledge-base search FunctionSchema if node has ready docs."""
        if not document_uuids:
            return []

        organization_id = await self.get_organization_id()
        if not organization_id:
            return []

        docs = await db_client.get_knowledge_base_documents_by_uuids(
            document_uuids, organization_id
        )
        completed = [d for d in docs if d.processing_status == "completed"]
        if not completed:
            return []

        filenames = ", ".join(d.filename for d in completed[:10])
        suffix = f" (+{len(completed) - 10} more)" if len(completed) > 10 else ""
        return [
            get_function_schema(
                "search_knowledge_base",
                (
                    f"Search the attached knowledge base documents ({filenames}{suffix}) "
                    "for factual answers, policies, pricing, or details relevant to the caller's question."
                ),
                properties={
                    "query": {
                        "type": "string",
                        "description": "Natural-language search query or keywords to look up in the files.",
                    }
                },
                required=["query"],
            )
        ]

    async def register_kb_handlers(self, document_uuids: list[str]) -> None:
        """Register the `search_knowledge_base` handler with the LLM for this node."""
        if not document_uuids:
            return

        organization_id = await self.get_organization_id()
        if not organization_id:
            return

        docs = await db_client.get_knowledge_base_documents_by_uuids(
            document_uuids, organization_id
        )
        completed_uuids = [
            d.document_uuid for d in docs if d.processing_status == "completed"
        ]
        if not completed_uuids:
            return

        async def kb_search_handler(function_call_params: FunctionCallParams) -> None:
            query = str(function_call_params.arguments.get("query", "")).strip()
            logger.info(
                f"LLM Function Call EXECUTED: search_knowledge_base query='{query}'"
            )
            if not query:
                await function_call_params.result_callback(
                    {"results": [], "message": "Empty search query"}
                )
                return

            try:
                res = await run_kb_search(
                    organization_id=organization_id,
                    document_uuids=completed_uuids,
                    query=query,
                    embeddings_config=getattr(self._engine, "_embeddings_config", None),
                    top_k=5,
                )
                await function_call_params.result_callback(
                    {
                        "query": query,
                        "mode": res["mode_used"],
                        "results": [
                            {
                                "file": item["filename"],
                                "excerpt": item["chunk_text"],
                            }
                            for item in res["results"]
                        ],
                    }
                )
            except Exception as exc:
                logger.error(f"search_knowledge_base failed: {exc}")
                await function_call_params.result_callback(
                    {"error": "Failed to search knowledge base"}
                )

        self._engine.llm.register_function(
            "search_knowledge_base",
            kb_search_handler,
            timeout_secs=10.0,
        )
