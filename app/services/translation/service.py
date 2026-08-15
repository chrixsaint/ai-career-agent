"""Service for safe, provider-independent job title translation."""

from __future__ import annotations

import logging

from app.core.config import Settings, get_settings
from app.services.ai import GeminiProvider, GroqProvider, MockAIProvider
from app.services.translation.backends import (
    AITitleTranslationBackend,
    NoopTitleTranslationBackend,
)
from app.services.translation.base import TitleTranslationBackend

logger = logging.getLogger(__name__)


class JobTitleTranslationService:
    """Translate job titles to English while preserving original titles."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        backend: TitleTranslationBackend | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._backend = backend or self._build_backend(self._settings)

    async def translate_title(self, title: str | None) -> str | None:
        """Return translated title or original title when translation is unavailable."""
        if title is None:
            return None

        original = title.strip()
        if not original:
            return None

        if self._is_likely_english(original):
            return original

        if not self._backend.is_configured():
            return original

        try:
            translated = await self._backend.translate_to_english(original)
        except Exception:
            logger.warning("Title translation backend raised an error")
            return original

        if translated is None:
            logger.warning("Title translation backend unavailable or failed")
            return original

        cleaned = translated.strip()
        return cleaned or original

    @staticmethod
    def _is_likely_english(title: str) -> bool:
        # Keep this conservative for Step 2: if Romanian diacritics are present,
        # prefer backend translation; otherwise treat ASCII titles as likely English.
        romanian_marks = "ăâîșşțţĂÂÎȘŞȚŢ"
        if any(char in romanian_marks for char in title):
            return False

        normalized = title.casefold()
        romanian_keywords = (
            "inginer",
            "dezvoltator",
            "programator",
            "analist",
            "contabil",
            "operator",
            "specialist",
            "muncitor",
        )
        if any(keyword in normalized for keyword in romanian_keywords):
            return False

        return title.isascii()

    @staticmethod
    def _build_backend(settings: Settings) -> TitleTranslationBackend:
        backend_name = settings.title_translation_backend.strip().casefold()

        if backend_name == "none":
            return NoopTitleTranslationBackend()

        if backend_name == "gemini":
            if settings.gemini_api_key and settings.gemini_api_key.strip():
                provider = GeminiProvider(api_key=settings.gemini_api_key.strip())
                return AITitleTranslationBackend(provider)
            return NoopTitleTranslationBackend()

        if backend_name == "groq":
            if settings.groq_api_key and settings.groq_api_key.strip():
                provider = GroqProvider(api_key=settings.groq_api_key.strip())
                return AITitleTranslationBackend(provider)
            return NoopTitleTranslationBackend()

        if backend_name == "mock":
            return AITitleTranslationBackend(MockAIProvider(configured=True))

        if backend_name in {"ai", "auto"}:
            if settings.gemini_api_key and settings.gemini_api_key.strip():
                provider = GeminiProvider(api_key=settings.gemini_api_key.strip())
                return AITitleTranslationBackend(provider)

            if settings.groq_api_key and settings.groq_api_key.strip():
                provider = GroqProvider(api_key=settings.groq_api_key.strip())
                return AITitleTranslationBackend(provider)

            return NoopTitleTranslationBackend()

        logger.warning(
            "Unknown title translation backend '%s'; falling back to no-op",
            settings.title_translation_backend,
        )
        return NoopTitleTranslationBackend()
