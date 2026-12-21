from datetime import datetime

from pydantic import BaseModel, model_validator

from api.services.configuration.registry import (
    EmbeddingsConfig,
    LLMConfig,
    RealtimeConfig,
    STTConfig,
    TTSConfig,
)


class UserConfiguration(BaseModel):
    llm: LLMConfig | None = None
    stt: STTConfig | None = None
    tts: TTSConfig | None = None
    realtime: RealtimeConfig | None = None
    embeddings: EmbeddingsConfig | None = None
    is_realtime: bool = False
    timezone: str | None = None
    last_validated_at: datetime | None = None

    @model_validator(mode="before")
    @classmethod
    def strip_incomplete_optional_sections(cls, data):
        """Skip realtime when disabled or embeddings when no api_key is set."""
        if not isinstance(data, dict):
            return data
        if not data.get("is_realtime", False):
            realtime = data.get("realtime")
            if isinstance(realtime, dict) and not realtime.get("api_key"):
                data.pop("realtime", None)
        embeddings = data.get("embeddings")
        if isinstance(embeddings, dict) and not embeddings.get("api_key"):
            data.pop("embeddings", None)
        return data
