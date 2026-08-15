from __future__ import annotations

import pytest

from app.core.config import Settings
from app.services.ai import GeminiProvider, GroqProvider, MockAIProvider
from app.services.translation.backends import (
    AITitleTranslationBackend,
    NoopTitleTranslationBackend,
)
from app.services.translation.base import TitleTranslationBackend
from app.services.translation.service import JobTitleTranslationService


class _FakeBackend(TitleTranslationBackend):
    def __init__(
        self,
        *,
        configured: bool,
        translated: str | None = None,
        should_raise: bool = False,
    ) -> None:
        self._configured = configured
        self._translated = translated
        self._should_raise = should_raise
        self.calls: list[str] = []

    def is_configured(self) -> bool:
        return self._configured

    async def translate_to_english(self, title: str) -> str | None:
        self.calls.append(title)
        if self._should_raise:
            raise RuntimeError("backend failure")
        return self._translated


@pytest.mark.anyio
async def test_english_title_remains_unchanged_without_backend_call() -> None:
    backend = _FakeBackend(configured=True, translated="Should Not Be Used")
    service = JobTitleTranslationService(backend=backend)

    original = "Senior Backend Engineer"
    result = await service.translate_title(original)

    assert result == original
    assert backend.calls == []


@pytest.mark.anyio
async def test_non_english_title_can_be_translated_via_backend() -> None:
    backend = _FakeBackend(configured=True, translated="Software Engineer")
    service = JobTitleTranslationService(backend=backend)

    original = "Inginer software"
    result = await service.translate_title(original)

    assert result == "Software Engineer"
    assert backend.calls == ["Inginer software"]


@pytest.mark.anyio
async def test_backend_failure_is_handled_safely() -> None:
    backend = _FakeBackend(configured=True, should_raise=True)
    service = JobTitleTranslationService(backend=backend)

    original = "Dezvoltator backend"
    result = await service.translate_title(original)

    assert result == original
    assert backend.calls == ["Dezvoltator backend"]


@pytest.mark.anyio
async def test_empty_or_invalid_title_is_handled_safely() -> None:
    backend = _FakeBackend(configured=True, translated="Anything")
    service = JobTitleTranslationService(backend=backend)

    assert await service.translate_title(None) is None
    assert await service.translate_title("") is None
    assert await service.translate_title("   ") is None
    assert backend.calls == []


@pytest.mark.anyio
async def test_original_title_is_never_modified() -> None:
    backend = _FakeBackend(configured=True, translated="Software Engineer")
    service = JobTitleTranslationService(backend=backend)

    original = "Inginer software"
    before = str(original)

    result = await service.translate_title(original)

    assert original == before
    assert result == "Software Engineer"


@pytest.mark.anyio
async def test_unconfigured_backend_returns_original_title_safely() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://user@/ai_career_agent_test?host=/var/run/postgresql",
        TITLE_TRANSLATION_BACKEND="ai",
        GEMINI_API_KEY="",
        GROQ_API_KEY="",
    )
    service = JobTitleTranslationService(settings=settings)

    original = "Inginer software"
    result = await service.translate_title(original)

    assert result == original


def test_backend_selection_uses_gemini_provider_when_configured() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://user@/ai_career_agent_test?host=/var/run/postgresql",
        TITLE_TRANSLATION_BACKEND="gemini",
        GEMINI_API_KEY="gemini-test-key",
    )

    backend = JobTitleTranslationService._build_backend(settings)

    assert isinstance(backend, AITitleTranslationBackend)
    assert isinstance(backend._provider, GeminiProvider)


def test_backend_selection_uses_groq_provider_when_configured() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://user@/ai_career_agent_test?host=/var/run/postgresql",
        TITLE_TRANSLATION_BACKEND="groq",
        GROQ_API_KEY="groq-test-key",
    )

    backend = JobTitleTranslationService._build_backend(settings)

    assert isinstance(backend, AITitleTranslationBackend)
    assert isinstance(backend._provider, GroqProvider)


def test_backend_selection_uses_mock_provider_for_tests() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://user@/ai_career_agent_test?host=/var/run/postgresql",
        TITLE_TRANSLATION_BACKEND="mock",
    )

    backend = JobTitleTranslationService._build_backend(settings)

    assert isinstance(backend, AITitleTranslationBackend)
    assert isinstance(backend._provider, MockAIProvider)


def test_backend_selection_falls_back_to_noop_when_key_missing() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://user@/ai_career_agent_test?host=/var/run/postgresql",
        TITLE_TRANSLATION_BACKEND="gemini",
        GEMINI_API_KEY="",
    )

    backend = JobTitleTranslationService._build_backend(settings)

    assert isinstance(backend, NoopTitleTranslationBackend)
