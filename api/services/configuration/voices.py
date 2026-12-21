"""Direct BYOK & built-in preset voice catalog for TTS providers.

Replaces Dograh's hosted MPS voice-proxy so voice selection works locally
using the user's own configured API key (for live catalogs like ElevenLabs
and Cartesia) plus curated built-in voice presets.
"""

from __future__ import annotations

from typing import Optional

import httpx
from loguru import logger

from api.schemas.user_configuration import UserConfiguration
from api.services.configuration.options.sarvam import (
    SARVAM_V2_VOICES,
    SARVAM_V3_VOICES,
)

_DEEPGRAM_VOICES = [
    {"voice_id": "aura-2-thalia-en", "name": "Thalia (Aura 2)", "gender": "female", "language": "en", "accent": "american"},
    {"voice_id": "aura-2-andromeda-en", "name": "Andromeda (Aura 2)", "gender": "female", "language": "en", "accent": "american"},
    {"voice_id": "aura-2-helena-en", "name": "Helena (Aura 2)", "gender": "female", "language": "en", "accent": "american"},
    {"voice_id": "aura-2-apollo-en", "name": "Apollo (Aura 2)", "gender": "male", "language": "en", "accent": "american"},
    {"voice_id": "aura-2-aries-en", "name": "Aries (Aura 2)", "gender": "male", "language": "en", "accent": "american"},
    {"voice_id": "aura-2-arcas-en", "name": "Arcas (Aura 2)", "gender": "male", "language": "en", "accent": "american"},
    {"voice_id": "aura-asteria-en", "name": "Asteria (Aura 1)", "gender": "female", "language": "en", "accent": "american"},
    {"voice_id": "aura-luna-en", "name": "Luna (Aura 1)", "gender": "female", "language": "en", "accent": "american"},
    {"voice_id": "aura-orion-en", "name": "Orion (Aura 1)", "gender": "male", "language": "en", "accent": "american"},
]

_ELEVENLABS_DEFAULT_VOICES = [
    {"voice_id": "21m00Tcm4TlvDq8ikWAM", "name": "Rachel", "gender": "female", "language": "en", "accent": "american"},
    {"voice_id": "EXAVITQu4vr4xnSDxMaL", "name": "Sarah", "gender": "female", "language": "en", "accent": "american"},
    {"voice_id": "ErXwobaYiN019PkySvjV", "name": "Antoni", "gender": "male", "language": "en", "accent": "american"},
    {"voice_id": "TxGEqnHWrfWFTfGW9XjX", "name": "Josh", "gender": "male", "language": "en", "accent": "american"},
    {"voice_id": "pNInz6obpgDQGcFmaJgB", "name": "Adam", "gender": "male", "language": "en", "accent": "american"},
]

_CARTESIA_DEFAULT_VOICES = [
    {"voice_id": "3faa81ae-d3d8-4ab1-9e44-e50e46d33c30", "name": "Default Voice", "language": "en"},
    {"voice_id": "79a125e8-cd45-4c13-8a67-188112f4dd22", "name": "British Lady", "gender": "female", "language": "en", "accent": "british"},
    {"voice_id": "a0e99841-438c-4a64-b679-ae501e7d6091", "name": "Barbershop Man", "gender": "male", "language": "en", "accent": "american"},
]

_RIME_VOICES = [
    {"voice_id": "celeste", "name": "Celeste", "gender": "female", "language": "en"},
    {"voice_id": "luna", "name": "Luna", "gender": "female", "language": "en"},
    {"voice_id": "orion", "name": "Orion", "gender": "male", "language": "en"},
    {"voice_id": "amber", "name": "Amber", "gender": "female", "language": "en"},
    {"voice_id": "cove", "name": "Cove", "gender": "male", "language": "en"},
]

_SUPERTONIC_VOICES = [
    {"voice_id": "M1", "name": "Male 1 (M1)", "gender": "male"},
    {"voice_id": "M2", "name": "Male 2 (M2)", "gender": "male"},
    {"voice_id": "M3", "name": "Male 3 (M3)", "gender": "male"},
    {"voice_id": "M4", "name": "Male 4 (M4)", "gender": "male"},
    {"voice_id": "M5", "name": "Male 5 (M5)", "gender": "male"},
    {"voice_id": "F1", "name": "Female 1 (F1)", "gender": "female"},
    {"voice_id": "F2", "name": "Female 2 (F2)", "gender": "female"},
    {"voice_id": "F3", "name": "Female 3 (F3)", "gender": "female"},
    {"voice_id": "F4", "name": "Female 4 (F4)", "gender": "female"},
    {"voice_id": "F5", "name": "Female 5 (F5)", "gender": "female"},
]


def _extract_provider_api_key(
    user_config: Optional[UserConfiguration], provider: str
) -> Optional[str]:
    if not user_config or not user_config.tts:
        return None
    if getattr(user_config.tts, "provider", None) != provider:
        return None
    api_key = user_config.tts.api_key
    if isinstance(api_key, list):
        return api_key[0] if api_key else None
    return api_key


async def list_voices_for_provider(
    provider: str,
    *,
    model: Optional[str] = None,
    language: Optional[str] = None,
    user_config: Optional[UserConfiguration] = None,
) -> list[dict]:
    """Return available voices for a TTS provider directly via user API key or static presets."""
    p = provider.lower()

    if p == "elevenlabs":
        api_key = _extract_provider_api_key(user_config, "elevenlabs")
        base_url = (
            getattr(user_config.tts, "base_url", None)
            if user_config and user_config.tts and user_config.tts.provider == "elevenlabs"
            else None
        ) or "https://api.elevenlabs.io"
        if api_key:
            try:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    resp = await client.get(
                        f"{base_url.rstrip('/')}/v1/voices",
                        headers={"xi-api-key": api_key},
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        voices = []
                        for v in data.get("voices", []):
                            labels = v.get("labels") or {}
                            voices.append(
                                {
                                    "voice_id": v.get("voice_id", ""),
                                    "name": v.get("name", ""),
                                    "description": v.get("description") or labels.get("description"),
                                    "accent": labels.get("accent"),
                                    "gender": labels.get("gender"),
                                    "language": labels.get("language"),
                                    "preview_url": v.get("preview_url"),
                                }
                            )
                        if voices:
                            return voices
            except Exception as exc:
                logger.warning(f"Failed to fetch ElevenLabs voices directly: {exc}")
        return _ELEVENLABS_DEFAULT_VOICES

    if p == "cartesia":
        api_key = _extract_provider_api_key(user_config, "cartesia")
        if api_key:
            try:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    resp = await client.get(
                        "https://api.cartesia.ai/voices",
                        headers={
                            "X-API-Key": api_key,
                            "Cartesia-Version": "2024-11-13",
                        },
                    )
                    if resp.status_code == 200:
                        raw = resp.json()
                        items = raw if isinstance(raw, list) else raw.get("data", [])
                        voices = [
                            {
                                "voice_id": v.get("id", ""),
                                "name": v.get("name", ""),
                                "description": v.get("description"),
                                "gender": v.get("gender"),
                                "language": v.get("language"),
                            }
                            for v in items
                            if v.get("id")
                        ]
                        if voices:
                            return voices
            except Exception as exc:
                logger.warning(f"Failed to fetch Cartesia voices directly: {exc}")
        return _CARTESIA_DEFAULT_VOICES

    if p == "deepgram":
        if model == "aura-1":
            return [v for v in _DEEPGRAM_VOICES if v["voice_id"].startswith("aura-") and not v["voice_id"].startswith("aura-2-")]
        return _DEEPGRAM_VOICES

    if p == "sarvam":
        voice_names = SARVAM_V3_VOICES if model == "bulbul:v3" else SARVAM_V2_VOICES
        return [
            {
                "voice_id": v,
                "name": v.capitalize(),
                "language": language or "hi-IN",
            }
            for v in voice_names
        ]

    if p == "rime":
        return _RIME_VOICES

    if p == "supertonic":
        return _SUPERTONIC_VOICES

    return []
