from __future__ import annotations

import argparse
import asyncio
import sys
from typing import TextIO

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_session_factory
from app.services.translation.backfill import backfill_job_title_translations


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="title-translation-backfill",
        description="Backfill translated job titles for existing persisted jobs.",
    )
    parser.add_argument(
        "--source",
        type=str,
        default=None,
        help="Optional source filter, for example anofm.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional maximum number of jobs to process.",
    )
    return parser


async def run_title_translation_backfill_command(
    *,
    session: AsyncSession,
    source: str | None,
    limit: int | None,
    stream: TextIO | None = None,
) -> int:
    output = stream or sys.stdout

    if limit is not None and limit <= 0:
        raise ValueError("--limit must be >= 1")

    report = await backfill_job_title_translations(
        session,
        source_name=source,
        limit=limit,
    )

    print("Title translation backfill completed", file=output)
    print(f"processed={report.processed}", file=output)
    print(f"translated={report.translated}", file=output)
    print(f"skipped={report.skipped}", file=output)
    print(f"failed={report.failed}", file=output)

    return 0


async def _main_async(args: argparse.Namespace) -> int:
    session_factory = get_session_factory()
    async with session_factory() as session:
        return await run_title_translation_backfill_command(
            session=session,
            source=args.source,
            limit=args.limit,
        )


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        return asyncio.run(_main_async(args))
    except ValueError as exc:
        parser.error(str(exc))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
