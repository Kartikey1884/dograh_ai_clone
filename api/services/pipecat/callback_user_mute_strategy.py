"""User mute strategy that delegates mute decisions to an external callback."""

from collections.abc import Awaitable, Callable

from pipecat.frames.frames import Frame
from pipecat.turns.user_mute.base_user_mute_strategy import BaseUserMuteStrategy


class CallbackUserMuteStrategy(BaseUserMuteStrategy):
    """User mute strategy backed by an async predicate over pipeline frames."""

    def __init__(
        self,
        should_mute_callback: Callable[[Frame], Awaitable[bool]],
        **kwargs,
    ):
        super().__init__(**kwargs)
        self._should_mute_callback = should_mute_callback

    async def process_frame(self, frame: Frame) -> bool:
        """Return True when incoming user frames should be muted."""
        await super().process_frame(frame)
        return await self._should_mute_callback(frame)
