"""Provider-agnostic CV tailoring service built on the AI abstraction layer."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from app.services.ai.base import AIProvider, AIRequest
from app.services.ai.exceptions import (
    AIConfigurationError,
    AIRateLimitError,
    AIValidationError,
)

CV_TAILORING_SYSTEM_INSTRUCTION = (
    "You are a conservative technical recruiter and professional resume writer. "
    "Return structured JSON only. "
    "Make only minimal, verifiable CV improvements grounded strictly in the "
    "supplied career history. Never invent experience, skills, credentials, "
    "diplomas, roles, projects, or achievements. If the career history does "
    "not support a requirement, identify it as a gap and never invent "
    "experience to fill that gap."
)

_XML_TAG_PATTERN = re.compile(r"</?[^>]+>")


class CVTailoringItem(BaseModel):
    """One grounded recommendation for a specific CV section."""

    target_section: str = Field(...)
    original_text: str = Field(...)
    suggested_revision: str = Field(...)
    rationale: str = Field(...)


class CVTailoringSuggestions(BaseModel):
    """Structured suggestions for CV tailoring against one job."""

    alignments: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    recommendations: list[CVTailoringItem] = Field(default_factory=list)


class CVTailoringService:
    """Provider-agnostic CV tailoring service consuming the AI Abstraction layer."""

    def __init__(
        self,
        *,
        primary_provider: AIProvider,
        fallback_provider: AIProvider | None = None,
    ) -> None:
        self._primary_provider = primary_provider
        self._fallback_provider = fallback_provider

    async def generate_tailored_recommendations(
        self,
        *,
        job_title: str,
        job_description: str,
        career_history: str,
    ) -> CVTailoringSuggestions:
        """Generate strict, grounded CV tailoring suggestions for one job."""
        self._validate_non_empty_input(
            job_title=job_title,
            job_description=job_description,
            career_history=career_history,
        )

        if not self._primary_provider.is_configured():
            raise AIConfigurationError("Primary AI provider is not configured")

        request = AIRequest(
            prompt=build_tailoring_prompt(
                job_title=job_title,
                job_description=job_description,
                career_history=career_history,
            ),
            system_instruction=CV_TAILORING_SYSTEM_INSTRUCTION,
            temperature=0.0,
            max_tokens=2000,
        )

        try:
            suggestions = await self._primary_provider.generate_structured_output(
                request,
                CVTailoringSuggestions,
            )
        except AIRateLimitError:
            if (
                self._fallback_provider is None
                or not self._fallback_provider.is_configured()
            ):
                raise
            suggestions = await self._fallback_provider.generate_structured_output(
                request,
                CVTailoringSuggestions,
            )

        sanitized = _sanitize_suggestions(suggestions)
        self._enforce_original_text_lock(
            career_history=career_history,
            suggestions=sanitized,
        )
        return sanitized

    @staticmethod
    def _validate_non_empty_input(
        *,
        job_title: str,
        job_description: str,
        career_history: str,
    ) -> None:
        if not job_title.strip():
            raise AIValidationError("job_title must be non-empty")
        if not job_description.strip():
            raise AIValidationError("job_description must be non-empty")
        if not career_history.strip():
            raise AIValidationError("career_history must be non-empty")

    @staticmethod
    def _enforce_original_text_lock(
        *,
        career_history: str,
        suggestions: CVTailoringSuggestions,
    ) -> None:
        for item in suggestions.recommendations:
            if item.original_text not in career_history:
                raise AIValidationError(
                    "Tailoring suggestion is ungrounded: "
                    "original_text not found in provided career history"
                )


def build_tailoring_prompt(
    *,
    job_title: str,
    job_description: str,
    career_history: str,
) -> str:
    """Build deterministic XML-scoped prompt for strict CV tailoring."""
    return (
        "Analyze the role requirements and the candidate's career history. "
        "Identify key alignments, specific gaps, and actionable, verifiable CV "
        "recommendations. Return JSON that conforms to the requested schema.\n\n"
        "<job_specification>\n"
        f"Title: {job_title}\n"
        f"Description: {job_description}\n"
        "</job_specification>\n\n"
        "<career_history>\n"
        f"{career_history}\n"
        "</career_history>\n"
    )


def _strip_xml_tags(value: str) -> str:
    return _XML_TAG_PATTERN.sub("", value).strip()


def _sanitize_suggestions(
    suggestions: CVTailoringSuggestions,
) -> CVTailoringSuggestions:
    return CVTailoringSuggestions(
        alignments=[_strip_xml_tags(item) for item in suggestions.alignments],
        gaps=[_strip_xml_tags(item) for item in suggestions.gaps],
        recommendations=[
            CVTailoringItem(
                target_section=_strip_xml_tags(item.target_section),
                original_text=item.original_text,
                suggested_revision=_strip_xml_tags(item.suggested_revision),
                rationale=_strip_xml_tags(item.rationale),
            )
            for item in suggestions.recommendations
        ],
    )
