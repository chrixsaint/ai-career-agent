"""Safety checks for generated application output paths."""

from __future__ import annotations

from pathlib import Path


class UnsafeOutputRootError(ValueError):
    """Raised when generated output could overlap approved masters."""


def ensure_generated_output_root(
    output_root: str | Path,
    *,
    repo_root: Path | None = None,
) -> Path:
    """Reject output roots that are the approved ``standards`` tree."""
    root = (repo_root or Path(__file__).resolve().parents[3]).resolve()
    standards = (root / "standards").resolve()
    resolved = Path(output_root).expanduser().resolve()
    if resolved == standards or standards in resolved.parents:
        raise UnsafeOutputRootError(
            "Generated application documents cannot be written inside standards/."
        )
    return resolved


__all__ = ["UnsafeOutputRootError", "ensure_generated_output_root"]
