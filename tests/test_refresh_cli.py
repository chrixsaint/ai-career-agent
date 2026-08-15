from __future__ import annotations

from io import StringIO

import pytest

from app.cli import refresh as cli

pytestmark = pytest.mark.anyio


async def test_cli_refresh_reports_ingestion_metrics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    async def fake_run_ingestion_pipeline(session: object) -> dict[str, int]:
        captured["session"] = session
        return {
            "fetched": 10,
            "inserted": 4,
            "skipped": 6,
            "source_failures": 1,
            "expired_deleted": 2,
        }

    monkeypatch.setattr(cli, "run_ingestion_pipeline", fake_run_ingestion_pipeline)

    stream = StringIO()
    code = await cli.run_refresh_command(session=object(), stream=stream)

    output = stream.getvalue()
    assert code == 0
    assert "Refresh completed" in output
    assert "fetched=10" in output
    assert "inserted=4" in output
    assert "skipped=6" in output
    assert "source_failures=1" in output
    assert "expired_deleted=2" in output


async def test_cli_refresh_propagates_pipeline_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_run_ingestion_pipeline(session: object) -> dict[str, int]:
        _ = session
        raise RuntimeError("boom")

    monkeypatch.setattr(cli, "run_ingestion_pipeline", fake_run_ingestion_pipeline)

    with pytest.raises(RuntimeError, match="boom"):
        await cli.run_refresh_command(session=object())
