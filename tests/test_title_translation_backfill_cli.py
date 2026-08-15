from __future__ import annotations

from io import StringIO

import pytest

from app.cli import title_translation_backfill as cli
from app.services.translation.backfill import TitleTranslationBackfillReport

pytestmark = pytest.mark.anyio


async def test_cli_backfill_reports_counters(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    async def fake_backfill(
        session: object,
        *,
        source_name: str | None = None,
        limit: int | None = None,
        translation_service: object | None = None,
    ) -> TitleTranslationBackfillReport:
        captured["source_name"] = source_name
        captured["limit"] = limit
        return TitleTranslationBackfillReport(
            processed=5,
            translated=3,
            skipped=1,
            failed=1,
        )

    monkeypatch.setattr(cli, "backfill_job_title_translations", fake_backfill)

    stream = StringIO()
    code = await cli.run_title_translation_backfill_command(
        session=object(),
        source="anofm",
        limit=10,
        stream=stream,
    )

    output = stream.getvalue()
    assert code == 0
    assert captured["source_name"] == "anofm"
    assert captured["limit"] == 10
    assert "processed=5" in output
    assert "translated=3" in output
    assert "skipped=1" in output
    assert "failed=1" in output


async def test_cli_backfill_rejects_invalid_limit() -> None:
    with pytest.raises(ValueError):
        await cli.run_title_translation_backfill_command(
            session=object(),
            source=None,
            limit=0,
        )
