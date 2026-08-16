from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from app.core.config import Settings
from app.services.discovery import CompanyDiscoveryService


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="company-discovery",
        description="Discover official careers pages and probable ATS platforms.",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("docs/training/companies_top100.csv"),
        help="CSV file containing a 'company' column.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Directory for results.csv and ats_summary.csv. Defaults next to input.",
    )
    return parser


async def _main_async(args: argparse.Namespace) -> int:
    settings = Settings()
    service = CompanyDiscoveryService(settings=settings)
    output_dir = args.output_dir or args.input.parent
    results, results_path, summary_path = await service.discover_from_csv(
        input_path=args.input,
        output_dir=output_dir,
    )
    summary = service.summarize_results(results)

    print(f"Total companies: {summary['total_companies']}")
    print(f"Successfully resolved: {summary['successfully_resolved']}")
    print(f"High confidence: {summary['high_confidence']}")
    print(f"Medium confidence: {summary['medium_confidence']}")
    print(f"Low confidence: {summary['low_confidence']}")
    print(f"Unknown: {summary['unknown_confidence']}")
    print(f"Not found: {summary['not_found']}")
    print(f"Fetch failed: {summary['fetch_failed']}")

    ats_counts = summary["ats_counts"]
    if isinstance(ats_counts, dict):
        for ats_name, count in ats_counts.items():
            print(f"{ats_name}: {count}")

    print(f"results.csv: {results_path}")
    print(f"ats_summary.csv: {summary_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    return asyncio.run(_main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
