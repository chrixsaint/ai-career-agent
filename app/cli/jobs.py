from __future__ import annotations

import argparse
import asyncio
import re
import sys
from datetime import datetime, timedelta, timezone
from typing import TextIO

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_session_factory
from app.services.jobs import JobBrowseService, TerminalSort

_DATE_FILTER_RE = re.compile(r"^(?P<days>\d+)d$")
_SEPARATOR = "-" * 40


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jobs",
        description="Search persisted jobs from PostgreSQL in the terminal.",
    )
    parser.add_argument("--query", type=str, default=None, help="Free-text job search.")
    parser.add_argument("--location", type=str, default=None, help="Location filter.")
    parser.add_argument(
        "--posted-within",
        type=str,
        default=None,
        help=(
            "Only include jobs posted within the specified period (Nd), for example 7d."
        ),
    )
    parser.add_argument(
        "--added-within",
        type=str,
        default=None,
        help=(
            "Only include jobs added to our database within the specified "
            "period (Nd), for example 1d."
        ),
    )
    parser.add_argument(
        "--source",
        type=str,
        default=None,
        help="Optional source name filter, for example greenhouse or jooble.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=20,
        help="Maximum number of results.",
    )
    parser.add_argument(
        "--sort",
        type=str,
        choices=[TerminalSort.newest],
        default=None,
        help=(
            "Sort strategy. Currently supported: newest. If omitted, "
            "--added-within uses newest database additions first."
        ),
    )
    return parser


def _parse_posted_within(value: str | None, *, now_utc: datetime) -> datetime | None:
    if value is None:
        return None

    match = _DATE_FILTER_RE.match(value.strip())
    if match is None:
        raise ValueError("--posted-within must use Nd format, for example 7d")

    days = int(match.group("days"))
    if days < 0:
        raise ValueError("--posted-within day count must be >= 0")

    return now_utc - timedelta(days=days)


def _parse_added_within(value: str | None, *, now_utc: datetime) -> datetime | None:
    if value is None:
        return None

    match = _DATE_FILTER_RE.match(value.strip())
    if match is None:
        raise ValueError("--added-within must use Nd format, for example 1d")

    days = int(match.group("days"))
    if days < 0:
        raise ValueError("--added-within day count must be >= 0")

    return now_utc - timedelta(days=days)


def _format_posted_age(date_posted: datetime | None, *, now_utc: datetime) -> str:
    if date_posted is None:
        return "unknown"

    if date_posted.tzinfo is None:
        posted_utc = date_posted.replace(tzinfo=timezone.utc)
    else:
        posted_utc = date_posted.astimezone(timezone.utc)

    day_delta = (now_utc.date() - posted_utc.date()).days
    if day_delta <= 0:
        return "Today"
    if day_delta == 1:
        return "1 day ago"
    if day_delta <= 6:
        return f"{day_delta} days ago"
    return posted_utc.date().isoformat()


async def run_jobs_command(
    *,
    session: AsyncSession,
    query: str | None,
    location: str | None,
    posted_within: str | None,
    added_within: str | None,
    source: str | None,
    limit: int,
    sort: str | None,
    now_utc: datetime | None = None,
    stream: TextIO | None = None,
) -> int:
    now = now_utc or datetime.now(timezone.utc)
    output = stream or sys.stdout

    if limit <= 0:
        raise ValueError("--limit must be >= 1")

    posted_after_utc = _parse_posted_within(posted_within, now_utc=now)
    added_after_utc = _parse_added_within(added_within, now_utc=now)
    prefer_created_at_sort = added_after_utc is not None and sort is None

    service = JobBrowseService()
    jobs = await service.search_terminal_jobs(
        session=session,
        query=query,
        location=location,
        posted_after_utc=posted_after_utc,
        added_after_utc=added_after_utc,
        prefer_created_at_sort=prefer_created_at_sort,
        source_name=source,
        limit=limit,
        sort=sort,
    )

    print(f"Found {len(jobs)} jobs", file=output)

    if not jobs:
        return 0

    print(file=output)
    for index, job in enumerate(jobs, start=1):
        company_name = (
            job.company.name if job.company is not None else "Unknown company"
        )
        source_name = job.source.name if job.source is not None else "unknown"
        location_name = job.location or "unknown"
        posted_text = _format_posted_age(job.date_posted, now_utc=now)
        title = job.title or "Untitled job"

        translated_title = (job.title_translated or "").strip()
        show_translation = bool(
            translated_title and job.title and translated_title != job.title
        )

        print(_SEPARATOR, file=output)
        print(file=output)
        print(f"{index}. {title}", file=output)
        if show_translation:
            print(f"   English: {translated_title}", file=output)
        print(f"   {company_name}", file=output)
        print(f"   Location: {location_name}", file=output)
        print(f"   Posted: {posted_text}", file=output)
        print(f"   Source: {source_name}", file=output)
        print(f"   {job.job_url}", file=output)
        print(file=output)

    return 0


async def _main_async(args: argparse.Namespace) -> int:
    session_factory = get_session_factory()
    async with session_factory() as session:
        return await run_jobs_command(
            session=session,
            query=args.query,
            location=args.location,
            posted_within=args.posted_within,
            added_within=args.added_within,
            source=args.source,
            limit=args.limit,
            sort=args.sort,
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
