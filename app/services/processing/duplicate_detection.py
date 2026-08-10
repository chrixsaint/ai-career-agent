"""Processing-layer duplicate detection for normalized job captures."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable

from app.services.collection.models import RawJobCapture


class DuplicateDetectionService:
    """Filter normalized jobs by the canonical identity fingerprint."""

    def fingerprint(self, job: RawJobCapture) -> str:
        """Create a deterministic fingerprint from title, company, and location."""
        identity_string = "\x00".join(
            [
                job.title.casefold(),
                job.company_name.casefold(),
                job.location.casefold() if job.location is not None else "",
            ]
        )
        return hashlib.sha256(identity_string.encode("utf-8")).hexdigest()

    def filter_duplicates(self, jobs: Iterable[RawJobCapture]) -> list[RawJobCapture]:
        """Return the first normalized job for each canonical fingerprint."""
        unique_jobs: list[RawJobCapture] = []
        seen_fingerprints: set[str] = set()

        for job in jobs:
            fingerprint = self.fingerprint(job)
            if fingerprint in seen_fingerprints:
                continue

            seen_fingerprints.add(fingerprint)
            unique_jobs.append(job)

        return unique_jobs
