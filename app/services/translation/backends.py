"""Concrete translation backends for job title translation."""

from __future__ import annotations

from app.services.ai import AIError, AIProvider, AIRequest
from app.services.translation.base import TitleTranslationBackend


class NoopTitleTranslationBackend(TitleTranslationBackend):
    """Backend that intentionally performs no translation."""

    def is_configured(self) -> bool:
        return False

    async def translate_to_english(self, title: str) -> str | None:
        return None


class AITitleTranslationBackend(TitleTranslationBackend):
    """AIProvider-backed translation backend using existing AI abstraction."""

    def __init__(self, provider: AIProvider) -> None:
        self._provider = provider

    def is_configured(self) -> bool:
        return self._provider.is_configured()

    async def translate_to_english(self, title: str) -> str | None:
        if not self.is_configured():
            return None

        request = AIRequest(
            prompt=(
                "Translate the following job title to English. "
                "Return only the translated title, without explanation:\n"
                f"{title}"
            ),
            system_instruction="You translate job titles accurately into English.",
            temperature=0.0,
            max_tokens=64,
        )

        try:
            response = await self._provider.generate_text(request)
        except AIError:
            return None

        translated = response.text.strip()
        return translated or None
