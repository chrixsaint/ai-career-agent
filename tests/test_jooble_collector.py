from __future__ import annotations

from app.core.config import Settings
from app.services.collection.providers.jooble import JoobleCollector


def test_jooble_preserves_snippet_when_it_is_the_only_description_source() -> None:
    settings = Settings(
        database_url="postgresql+asyncpg://test@localhost/test",
        jooble_api_key="test-key",
    )
    collector = JoobleCollector(settings=settings)

    result = collector.normalize_to_schema(
        [
            {
                "title": "Backend Engineer",
                "company": "Example Company",
                "link": "https://example.com/jobs/backend",
                "snippet": "Short provider snippet only.",
            }
        ]
    )

    assert len(result) == 1
    assert result[0].description == "Short provider snippet only."
    assert "description" not in result[0].raw_payload
    assert "descriptionHtml" not in result[0].raw_payload
    assert "fullDescription" not in result[0].raw_payload
