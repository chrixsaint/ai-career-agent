from __future__ import annotations

import argparse
import asyncio
import sys
from typing import TextIO

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_session_factory
from app.services.collection.orchestrator import run_ingestion_pipeline


def _build_parser() -> argparse.ArgumentParser:
    return argparse.ArgumentParser(
        prog="refresh",
        description="Run collection refresh using configured job sources.",
    )


async def run_refresh_command(
    *,
    session: AsyncSession,
    stream: TextIO | None = None,
) -> int:
    output = stream or sys.stdout

    report = await run_ingestion_pipeline(session)

    print("Refresh completed", file=output)
    print(f"fetched={report['fetched']}", file=output)
    print(f"inserted={report['inserted']}", file=output)
    print(f"skipped={report['skipped']}", file=output)
    print(f"source_failures={report['source_failures']}", file=output)
    print(f"expired_deleted={report['expired_deleted']}", file=output)

    return 0


async def _main_async(args: argparse.Namespace) -> int:
    _ = args
    session_factory = get_session_factory()
    async with session_factory() as session:
        return await run_refresh_command(session=session)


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
