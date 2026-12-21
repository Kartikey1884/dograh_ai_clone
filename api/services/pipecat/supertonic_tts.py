"""Supertonic local ONNX TTS service implementation."""

from collections.abc import AsyncGenerator
from dataclasses import dataclass

import numpy as np
from loguru import logger
from pipecat.audio.utils import create_stream_resampler
from pipecat.frames.frames import ErrorFrame, Frame, TTSAudioRawFrame
from pipecat.services.settings import TTSSettings
from pipecat.services.tts_service import TTSService
from pipecat.transcriptions.language import Language, resolve_language
from pipecat.utils.tracing.service_decorators import traced_tts
from pipecat.utils.types import assert_given

try:
    from supertonic import TTS
except ModuleNotFoundError as e:
    logger.error(f"Exception: {e}")
    logger.error("In order to use Supertonic, you need to `pip install supertonic`.")
    TTS = None


def language_to_supertonic_language(language: Language | str) -> str:
    """Convert a Language enum or string to Supertonic language code."""
    if isinstance(language, str):
        return language

    language_map = {
        Language.EN: "en",
        Language.EN_US: "en",
        Language.EN_GB: "en",
        Language.HI: "hi",
        Language.HI_IN: "hi",
        Language.ES: "es",
        Language.KO: "ko",
        Language.JA: "ja",
        Language.AR: "ar",
        Language.DE: "de",
        Language.FR: "fr",
        Language.IT: "it",
        Language.PT: "pt",
        Language.RU: "ru",
        Language.ZH: "zh",
    }
    try:
        return resolve_language(language, language_map, use_base_code=True)
    except ValueError:
        return "hi"


@dataclass
class SupertonicTTSSettings(TTSSettings):
    """Settings for SupertonicTTSService."""

    speed: float = 1.0


class SupertonicTTSService(TTSService):
    """Local text-to-speech synthesis using Supertonic ONNX models."""

    Settings = SupertonicTTSSettings
    _settings: Settings

    def __init__(
        self,
        *,
        voice: str | None = "M1",
        language: Language | str = "hi",
        speed: float = 1.0,
        settings: Settings | None = None,
        **kwargs,
    ):
        default_settings = self.Settings(
            model="supertonic-v1",
            voice=voice or "M1",
            language=language or "hi",
            speed=speed,
        )
        if settings is not None:
            default_settings.apply_update(settings)

        super().__init__(
            push_start_frame=True,
            push_stop_frames=True,
            settings=default_settings,
            **kwargs,
        )

        if TTS is None:
            raise ImportError(
                "Supertonic is not installed. Please install it using `pip install supertonic`."
            )

        self._tts = TTS(auto_download=True)
        self._resampler = create_stream_resampler()

    def can_generate_metrics(self) -> bool:
        return True

    def language_to_service_language(self, language: Language | str) -> str:
        return language_to_supertonic_language(language)

    @traced_tts
    async def run_tts(self, text: str, context_id: str) -> AsyncGenerator[Frame, None]:
        logger.debug(f"{self}: Generating TTS [{text}]")
        try:
            await self.start_tts_usage_metrics(text)

            voice = assert_given(self._settings.voice) or "M1"
            lang = assert_given(self._settings.language) or "hi"
            speed = getattr(self._settings, "speed", 1.0) or 1.0

            lang_str = self.language_to_service_language(lang)
            style = self._tts.get_voice_style(voice_name=voice)
            wav, _duration = self._tts.synthesize(
                text=text,
                lang=lang_str,
                voice_style=style,
                speed=speed,
            )

            await self.stop_ttfb_metrics()
            audio_int16 = (wav * 32767).astype(np.int16).tobytes()
            source_sample_rate = getattr(self._tts, "sample_rate", 24000)
            audio_data = await self._resampler.resample(
                audio_int16, source_sample_rate, self.sample_rate
            )

            yield TTSAudioRawFrame(
                audio=audio_data,
                sample_rate=self.sample_rate,
                num_channels=1,
                context_id=context_id,
            )
        except Exception as e:
            logger.error(f"Error in Supertonic TTS synthesis: {e}")
            yield ErrorFrame(error=f"Supertonic TTS error: {e}")
        finally:
            await self.stop_ttfb_metrics()
