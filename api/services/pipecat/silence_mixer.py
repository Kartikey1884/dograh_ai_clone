"""Silence audio mixer for continuous output transport streaming."""

from pipecat.audio.mixers.base_audio_mixer import BaseAudioMixer
from pipecat.frames.frames import MixerControlFrame


class SilenceAudioMixer(BaseAudioMixer):
    """Audio mixer that passes audio through unchanged to keep streaming active."""

    def __init__(self):
        self._enabled = True

    async def start(self, sample_rate: int):
        """Initialize the mixer with the output sample rate."""
        self._sample_rate = sample_rate

    async def stop(self):
        """Stop the mixer."""
        pass

    async def process_frame(self, frame: MixerControlFrame):
        """Process mixer control frames."""
        pass

    async def mix(self, audio: bytes) -> bytes:
        """Pass audio through unchanged."""
        return audio
