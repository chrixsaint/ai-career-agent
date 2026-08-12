"""Public exports for CV tailoring assistance services."""

from __future__ import annotations

from app.services.assistance.application_advice import (
    ApplicationAdviceResponse,
    ApplicationAdviceService,
    build_application_advice_prompt,
)
from app.services.assistance.cover_letter import (
    CoverLetterGenerationService,
    build_cover_letter_prompt,
)
from app.services.assistance.tailoring import (
    CVTailoringItem,
    CVTailoringService,
    CVTailoringSuggestions,
    build_tailoring_prompt,
)

__all__ = [
    "CVTailoringItem",
    "CVTailoringService",
    "CVTailoringSuggestions",
    "ApplicationAdviceResponse",
    "ApplicationAdviceService",
    "build_application_advice_prompt",
    "CoverLetterGenerationService",
    "build_cover_letter_prompt",
    "build_tailoring_prompt",
]
