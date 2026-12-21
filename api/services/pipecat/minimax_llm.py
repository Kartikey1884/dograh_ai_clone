"""MiniMax LLM service implementation over Pipecat's OpenAI-compatible client."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from enum import StrEnum

from openai.types.chat import ChatCompletionChunk
from pipecat.frames.frames import (
    LLMThoughtEndFrame,
    LLMThoughtStartFrame,
    LLMThoughtTextFrame,
)
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.services.openai.base_llm import BaseOpenAILLMService
from pipecat.services.openai.llm import OpenAILLMService

_THINK_OPEN = "<think>"
_THINK_CLOSE = "</think>"


class _ThinkTagState(StrEnum):
    DETECTING = "detecting"
    IN_THOUGHT = "in_thought"
    CONTENT = "content"


@dataclass
class MiniMaxLLMSettings(BaseOpenAILLMService.Settings):
    """Settings for MiniMaxLLMService."""

    pass


class MiniMaxLLMService(OpenAILLMService):
    """OpenAI-compatible MiniMax LLM service stripping inline `<think>` blocks."""

    Settings = MiniMaxLLMSettings
    _settings: Settings

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.minimax.io/v1",
        model: str | None = None,
        settings: Settings | None = None,
        **kwargs,
    ):
        default_settings = self.Settings(model="MiniMax-M2.7")
        if model is not None:
            default_settings.model = model
        if settings is not None:
            default_settings.apply_update(settings)

        super().__init__(
            api_key=api_key, base_url=base_url, settings=default_settings, **kwargs
        )
        self._reset_think_state()

    def _reset_think_state(self):
        self._think_state = _ThinkTagState.DETECTING
        self._think_buffer = ""

    async def _filter_thinking_content(self, text: str) -> str | None:
        if self._think_state == _ThinkTagState.CONTENT:
            return text

        self._think_buffer += text

        if self._think_state == _ThinkTagState.DETECTING:
            if len(self._think_buffer) < len(_THINK_OPEN):
                if _THINK_OPEN.startswith(self._think_buffer):
                    return None
                self._think_state = _ThinkTagState.CONTENT
                passthrough = self._think_buffer
                self._think_buffer = ""
                return passthrough

            if self._think_buffer.startswith(_THINK_OPEN):
                self._think_state = _ThinkTagState.IN_THOUGHT
                await self.push_frame(LLMThoughtStartFrame())
                self._think_buffer = self._think_buffer[len(_THINK_OPEN) :]
            else:
                self._think_state = _ThinkTagState.CONTENT
                passthrough = self._think_buffer
                self._think_buffer = ""
                return passthrough

        if self._think_state == _ThinkTagState.IN_THOUGHT:
            idx = self._think_buffer.find(_THINK_CLOSE)
            if idx != -1:
                thought = self._think_buffer[:idx]
                if thought:
                    await self.push_frame(LLMThoughtTextFrame(text=thought))
                await self.push_frame(LLMThoughtEndFrame())
                remainder = self._think_buffer[idx + len(_THINK_CLOSE) :]
                self._think_buffer = ""
                self._think_state = _ThinkTagState.CONTENT
                return remainder or None
            safe_end = len(self._think_buffer) - len(_THINK_CLOSE) + 1
            if safe_end > 0:
                await self.push_frame(
                    LLMThoughtTextFrame(text=self._think_buffer[:safe_end])
                )
                self._think_buffer = self._think_buffer[safe_end:]
        return None

    async def _flush_think_state(self):
        if self._think_state == _ThinkTagState.IN_THOUGHT:
            if self._think_buffer:
                await self.push_frame(LLMThoughtTextFrame(text=self._think_buffer))
            await self.push_frame(LLMThoughtEndFrame())
        elif self._think_state == _ThinkTagState.DETECTING and self._think_buffer:
            await super()._push_llm_text(self._think_buffer)

        self._think_buffer = ""
        self._think_state = _ThinkTagState.CONTENT

    async def get_chat_completions(
        self, context: LLMContext
    ) -> AsyncIterator[ChatCompletionChunk]:
        stream = await super().get_chat_completions(context)
        return self._handle_thinking_content(stream)

    async def _handle_thinking_content(
        self, stream: AsyncIterator[ChatCompletionChunk]
    ) -> AsyncIterator[ChatCompletionChunk]:
        async for chunk in stream:
            if chunk.choices and len(chunk.choices) > 0 and chunk.choices[0].delta:
                delta = chunk.choices[0].delta
                if delta.content:
                    delta.content = await self._filter_thinking_content(delta.content)
            yield chunk

        await self._flush_think_state()

    async def _process_context(self, context: LLMContext):
        self._reset_think_state()
        await super()._process_context(context)
