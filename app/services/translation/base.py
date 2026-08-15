"""Provider-independent interfaces for job title translation."""

from __future__ import annotations

from abc import ABC, abstractmethod


class TitleTranslationBackend(ABC):
    """Backend contract for translating a job title to English."""

    @abstractmethod
    def is_configured(self) -> bool:
        """Return whether backend dependencies are configured."""

    @abstractmethod
    async def translate_to_english(self, title: str) -> str | None:
        """Translate title to English and return None when unavailable."""
