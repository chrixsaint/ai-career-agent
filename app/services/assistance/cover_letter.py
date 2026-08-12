"""Provider-agnostic cover letter generation service."""

from __future__ import annotations

import logging

from app.services.ai.base import AIProvider, AIRequest
from app.services.ai.exceptions import (
    AIConfigurationError,
    AIRateLimitError,
    AIValidationError,
)

logger = logging.getLogger(__name__)

COVER_LETTER_SYSTEM_INSTRUCTION = (
    "You are an expert professional career coach, technical recruiter, and "
    "copywriter. Draft a user-reviewable markdown cover letter grounded only "
    "in supplied facts. Use ONLY verifiable qualifications, skills, and "
    "experience in the provided career history. Never invent achievements, "
    "professional titles, dates, certifications, projects, candidate skills, "
    "or candidate experience. Never fabricate company products, commercial "
    "facts, financial metrics, or other company details. If a job requirement "
    "is unsupported by career history, do not claim the candidate has it. "
    "Focus on genuine alignments. If a contact name is unavailable, address "
    "the recipient as 'Hiring Team at [Company Name]' or 'Hiring Manager'."
)


class CoverLetterGenerationService:
    """Provider-agnostic cover letter generation service consuming the AI
    Abstraction layer."""

    def __init__(
        self,
        *,
        primary_provider: AIProvider,
        fallback_provider: AIProvider | None = None,
    ) -> None:
        self._primary_provider = primary_provider
        self._fallback_provider = fallback_provider

    async def generate_cover_letter_draft(
        self,
        *,
        job_title: str,
        job_description: str,
        company_name: str,
        career_history: str,
        tone_instructions: str | None = None,
    ) -> str:
        """Generate a grounded markdown cover-letter draft."""
        self._validate_non_empty_input(
            job_title=job_title,
            job_description=job_description,
            company_name=company_name,
            career_history=career_history,
        )

        if not self._primary_provider.is_configured():
            raise AIConfigurationError("Primary AI provider is not configured")

        request = AIRequest(
            prompt=build_cover_letter_prompt(
                job_title=job_title,
                job_description=job_description,
                company_name=company_name,
                career_history=career_history,
                tone_instructions=tone_instructions,
            ),
            system_instruction=COVER_LETTER_SYSTEM_INSTRUCTION,
            temperature=0.0,
            max_tokens=2000,
        )

        try:
            response = await self._primary_provider.generate_text(request)
        except AIRateLimitError:
            if (
                self._fallback_provider is None
                or not self._fallback_provider.is_configured()
            ):
                raise
            logger.warning(
                "Primary AI provider rate-limited; using configured fallback provider"
            )
            response = await self._fallback_provider.generate_text(request)

        return response.text

    @staticmethod
    def _validate_non_empty_input(
        *,
        job_title: str,
        job_description: str,
        company_name: str,
        career_history: str,
    ) -> None:
        if not job_title.strip():
            raise AIValidationError("job_title must be non-empty")
        if not job_description.strip():
            raise AIValidationError("job_description must be non-empty")
        if not company_name.strip():
            raise AIValidationError("company_name must be non-empty")
        if not career_history.strip():
            raise AIValidationError("career_history must be non-empty")


def build_cover_letter_prompt(
    *,
    job_title: str,
    job_description: str,
    company_name: str,
    career_history: str,
    tone_instructions: str | None,
) -> str:
    """Build deterministic XML-scoped prompt for cover-letter drafting."""
    custom_tone = (
        tone_instructions if tone_instructions is not None else "None provided."
    )
    return (
        "Draft a grounded, professional cover letter in markdown format.\n\n"
        "<role_context>\n"
        "Role: Professional Job Applicant\n"
        f"Target Company: {company_name}\n"
        f"Target Position: {job_title}\n"
        "</role_context>\n\n"
        "<job_specification>\n"
        f"{job_description}\n"
        "</job_specification>\n\n"
        "<candidate_career_history>\n"
        f"{career_history}\n"
        "</candidate_career_history>\n\n"
        "<style_and_tone_instructions>\n"
        "- Tone: Professional, confident, and direct.\n"
        "- Avoid generic corporate buzzwords.\n"
        "- Structure: Standard business letter format.\n"
        "- Include salutation, hook, body aligning 2-3 key accomplishments, "
        "professional call-to-action, and sign-off.\n"
        "- Length: 3-4 paragraphs.\n"
        f"- Custom instructions: {custom_tone}\n"
        "</style_and_tone_instructions>\n\n"
        "Generate the cover letter draft now."
    )
