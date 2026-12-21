"""XML function tag text filter for TTS services."""

import re
from collections.abc import Mapping
from typing import Any

from loguru import logger
from pipecat.utils.text.base_text_filter import BaseTextFilter


class XMLFunctionTagFilter(BaseTextFilter):
    """Strip XML-style `<function=...>` markup before text reaches TTS."""

    def __init__(
        self,
        *,
        custom_patterns: list[str] | None = None,
        preserve_whitespace: bool = True,
    ):
        self._preserve_whitespace = preserve_whitespace
        self._default_patterns = [
            r"<function=[^/>]*\s*/\s*>",
            r"<function=.*?</function>",
        ]
        all_patterns = self._default_patterns.copy()
        if custom_patterns:
            all_patterns.extend(custom_patterns)
        flags = re.IGNORECASE | re.DOTALL
        self._compiled_patterns = [
            re.compile(pattern, flags) for pattern in all_patterns
        ]

    async def update_settings(self, settings: Mapping[str, Any]):
        """Update filter configuration settings."""
        if "preserve_whitespace" in settings:
            self._preserve_whitespace = settings["preserve_whitespace"]
        if "custom_patterns" in settings:
            all_patterns = self._default_patterns.copy()
            if settings["custom_patterns"]:
                all_patterns.extend(settings["custom_patterns"])
            flags = re.IGNORECASE | re.DOTALL
            self._compiled_patterns = [
                re.compile(pattern, flags) for pattern in all_patterns
            ]

    async def filter(self, text: str) -> str:
        """Remove XML function tag markup from TTS input text."""
        filtered_text = text
        removed_tags = []

        for pattern in self._compiled_patterns:
            matches = pattern.findall(filtered_text)
            if matches:
                removed_tags.extend(matches)
            replacement = " " if self._preserve_whitespace else ""
            filtered_text = pattern.sub(replacement, filtered_text)

        final_text = re.sub(r"\s+", " ", filtered_text).strip()
        if removed_tags:
            logger.info(
                f"XMLFunctionTagFilter: Removed {len(removed_tags)} XML function tag(s)"
            )
        return final_text

    async def handle_interruption(self):
        """No-op interruption handler for stateless filter."""
        pass

    async def reset_interruption(self):
        """No-op interruption reset for stateless filter."""
        pass
