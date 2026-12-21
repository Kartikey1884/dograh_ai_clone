"""Local and BYOK LLM-powered voice agent workflow builder.

Replaces Dograh's external MPS `/api/v1/workflow/` builder API. When the user
has an OpenAI/Groq/OpenRouter/Google/Anthropic API key configured, we optionally
generate tailored node prompts and transitions via their configured LLM, with a
deterministic starter voice workflow fallback if generation is unavailable or fails.
"""

from __future__ import annotations

import json
import re
from typing import Any, Optional

import httpx
from loguru import logger

from api.schemas.user_configuration import UserConfiguration


def build_starter_voice_workflow(
    call_type: str,
    use_case: str,
    activity_description: str,
) -> dict[str, Any]:
    """Build a valid multi-node starter voice workflow definition."""
    clean_use_case = (use_case or "Voice Assistant").strip()
    clean_desc = (activity_description or "").strip()
    clean_call_type = (call_type or "INBOUND").upper()

    greeting_text = (
        f"Hello! Thanks for calling regarding {clean_use_case}. How can I help you today?"
        if clean_call_type == "INBOUND"
        else f"Hi there! I'm reaching out regarding {clean_use_case}. Do you have a quick moment?"
    )

    detail_clause = (
        f"\n\nCore objective and guidelines:\n{clean_desc}" if clean_desc else ""
    )

    workflow_definition = {
        "nodes": [
            {
                "id": "global-1",
                "type": "globalNode",
                "position": {"x": -100, "y": -200},
                "data": {
                    "name": "Global Prompt",
                    "prompt": (
                        f"You are a natural, concise voice assistant handling {clean_use_case}. "
                        "Keep responses spoken, clear, and conversational (1-3 sentences at a time). "
                        "Never output markdown lists or stage directions."
                        f"{detail_clause}"
                    ),
                },
            },
            {
                "id": "start-1",
                "type": "startCall",
                "position": {"x": 200, "y": 50},
                "data": {
                    "name": "Greeting",
                    "is_start": True,
                    "greeting_type": "text",
                    "greeting": greeting_text,
                    "prompt": (
                        f"Open the {clean_call_type.lower()} conversation warmly for {clean_use_case}, "
                        "confirm the caller's intent, and transition to the main assistant step once ready."
                    ),
                    "allow_interrupt": True,
                    "add_global_prompt": True,
                },
            },
            {
                "id": "agent-1",
                "type": "agentNode",
                "position": {"x": 200, "y": 320},
                "data": {
                    "name": clean_use_case[:48] or "Assist Caller",
                    "prompt": (
                        f"Help the caller with {clean_use_case}.{detail_clause}\n\n"
                        "Ask focused clarifying questions when needed and confirm key details before wrapping up."
                    ),
                    "allow_interrupt": True,
                    "add_global_prompt": True,
                },
            },
            {
                "id": "end-1",
                "type": "endCall",
                "position": {"x": 200, "y": 600},
                "data": {
                    "name": "Wrap Up",
                    "is_end": True,
                    "prompt": "Thank the caller concisely and wish them a great day before ending the call.",
                    "allow_interrupt": False,
                    "add_global_prompt": True,
                },
            },
        ],
        "edges": [
            {
                "id": "edge-start-agent",
                "source": "start-1",
                "target": "agent-1",
                "data": {
                    "label": "Start Assistance",
                    "condition": "Caller has responded to the greeting and is ready to proceed.",
                },
            },
            {
                "id": "edge-agent-end",
                "source": "agent-1",
                "target": "end-1",
                "data": {
                    "label": "End Conversation",
                    "condition": "Caller's request is resolved or they want to finish the call.",
                },
            },
        ],
        "viewport": {"x": 0, "y": 0, "zoom": 1},
    }

    return {
        "name": clean_use_case[:80] or "Voice Agent",
        "workflow_definition": workflow_definition,
    }


def _extract_json_object(raw: str) -> Optional[dict[str, Any]]:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence:
        text = fence.group(1).strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


async def _try_byok_llm_generation(
    user_config: Optional[UserConfiguration],
    call_type: str,
    use_case: str,
    activity_description: str,
) -> Optional[dict[str, Any]]:
    """Use the user's configured OpenAI/Groq/OpenRouter/Anthropic/Google key if present."""
    if not user_config or not user_config.llm:
        return None

    llm_cfg = user_config.llm
    provider = str(getattr(llm_cfg, "provider", "") or "").lower()
    api_key = getattr(llm_cfg, "api_key", None)
    if isinstance(api_key, list):
        api_key = api_key[0] if api_key else None
    if not api_key:
        return None

    model = getattr(llm_cfg, "model", None)
    endpoint_map = {
        "openai": getattr(llm_cfg, "base_url", None)
        or "https://api.openai.com/v1",
        "groq": "https://api.groq.com/openai/v1",
        "openrouter": getattr(llm_cfg, "base_url", None)
        or "https://openrouter.ai/api/v1",
    }
    if provider not in endpoint_map or not model:
        return None

    base_url = endpoint_map[provider].rstrip("/")
    system_prompt = (
        "You design JSON ReactFlow workflows for voice agents.\n"
        "Return ONLY valid JSON with keys `name` (string) and `workflow_definition` "
        "having `nodes` and `edges`.\n"
        "Allowed node types: globalNode (at most 1), startCall (exactly 1, incoming edges=0), "
        "agentNode (1-4 steps), endCall (at least 1, outgoing edges=0).\n"
        "Each node has `{id, type, position:{x,y}, data:{name, prompt, allow_interrupt, add_global_prompt}}`; "
        "startCall also has `is_start:true, greeting_type:'text', greeting:...`; endCall has `is_end:true`.\n"
        "Each edge has `{id, source, target, data:{label, condition}}`."
    )
    user_prompt = (
        f"Call Type: {call_type}\n"
        f"Use Case: {use_case}\n"
        f"Description: {activity_description}"
    )

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "temperature": 0.3,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            if resp.status_code != 200:
                logger.warning(
                    f"BYOK workflow template LLM returned {resp.status_code}: {resp.text[:200]}"
                )
                return None
            content = resp.json()["choices"][0]["message"]["content"]
            parsed = _extract_json_object(content)
            if (
                parsed
                and isinstance(parsed.get("workflow_definition"), dict)
                and isinstance(parsed["workflow_definition"].get("nodes"), list)
            ):
                parsed.setdefault("name", use_case[:80] or "Voice Agent")
                return parsed
    except Exception as e:
        logger.warning(f"BYOK workflow generation failed, falling back to starter: {e}")

    return None


async def build_workflow_from_prompt(
    *,
    user_config: Optional[UserConfiguration],
    call_type: str,
    use_case: str,
    activity_description: str,
) -> dict[str, Any]:
    """Generate a starter workflow using BYOK LLM if available, else deterministic template."""
    generated = await _try_byok_llm_generation(
        user_config=user_config,
        call_type=call_type,
        use_case=use_case,
        activity_description=activity_description,
    )
    if generated:
        return generated
    return build_starter_voice_workflow(
        call_type=call_type,
        use_case=use_case,
        activity_description=activity_description,
    )
