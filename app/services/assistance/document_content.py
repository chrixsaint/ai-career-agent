"""Structured content models for future resume and cover-letter rendering.

This module intentionally contains only candidate and job content data, without any
DOCX, PDF, or rendering-specific logic.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ResumeBulletContent(BaseModel):
    """One factual bullet point with provenance."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(..., min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)

    @field_validator("text")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("bullet text must not be blank")
        return value.strip()


class ResumeSkillGroupContent(BaseModel):
    """A grouped set of skills for a section or role-specific display."""

    model_config = ConfigDict(extra="forbid")

    label: str = Field(..., min_length=1)
    items: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)

    @field_validator("label")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("skill group label must not be blank")
        return value.strip()

    @field_validator("items")
    @classmethod
    def _clean_items(cls, value: list[str]) -> list[str]:
        cleaned = [str(item).strip() for item in value if str(item).strip()]
        if not cleaned:
            raise ValueError("skill group items must not be empty")
        return cleaned


class ResumeExperienceContent(BaseModel):
    """One experience block selected for the tailored document."""

    model_config = ConfigDict(extra="forbid")

    organization: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    location: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    bullets: list[ResumeBulletContent] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)

    @field_validator("organization", "title")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("experience fields must not be blank")
        return value.strip()

    @field_validator("bullets")
    @classmethod
    def _require_bullets(
        cls, value: list[ResumeBulletContent]
    ) -> list[ResumeBulletContent]:
        if not value:
            raise ValueError("experience must include at least one bullet")
        return value


class ResumeProjectContent(BaseModel):
    """One project block selected for a tailored document."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    status: str | None = None
    description: str | None = None
    bullets: list[ResumeBulletContent] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("project name must not be blank")
        return value.strip()

    @model_validator(mode="after")
    def _require_factual_content(self) -> ResumeProjectContent:
        if not self.bullets and not (self.description and self.description.strip()):
            raise ValueError(
                "project must contain factual bullets or a non-empty description"
            )
        return self


class ResumeEducationContent(BaseModel):
    """Education entry selected for the tailored document."""

    model_config = ConfigDict(extra="forbid")

    institution: str = Field(..., min_length=1)
    degree: str = Field(..., min_length=1)
    field_of_study: str = Field(..., min_length=1)
    location: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    description: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)

    @field_validator("institution", "degree", "field_of_study")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("education fields must not be blank")
        return value.strip()


class ResumeCertificationContent(BaseModel):
    """Certification or credential selected for the document."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    issuer: str | None = None
    issue_date: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("certification name must not be blank")
        return value.strip()


class ResumeLanguageContent(BaseModel):
    """Language proficiency included in the tailor-made document."""

    model_config = ConfigDict(extra="forbid")

    language: str = Field(..., min_length=1)
    proficiency: str = Field(..., min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)

    @field_validator("language", "proficiency")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("language fields must not be blank")
        return value.strip()


class ResumeSectionContent(BaseModel):
    """A generic section with ordered items for a content-only document."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1)
    items: list[Any] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("section title must not be blank")
        return value.strip()


class ResumeHeaderContent(BaseModel):
    """Contact and identity content for resume output."""

    model_config = ConfigDict(extra="forbid")

    candidate_name: str = Field(..., min_length=1)
    target_title: str | None = None
    email: str = Field(..., min_length=1)
    phone: str | None = None
    location: str | None = None
    linkedin_url: str | None = None
    github_url: str | None = None

    @field_validator("candidate_name", "email")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("header identity fields must not be blank")
        return value.strip()


class ResumeDocumentContent(BaseModel):
    """Structured content for a future resume renderer."""

    model_config = ConfigDict(extra="forbid")

    header: ResumeHeaderContent
    target_title: str | None = None
    professional_summary: str = Field(..., min_length=1)
    technical_skills: list[ResumeSkillGroupContent] = Field(default_factory=list)
    professional_experience: list[ResumeExperienceContent] = Field(default_factory=list)
    projects: list[ResumeProjectContent] = Field(default_factory=list)
    education: list[ResumeEducationContent] = Field(default_factory=list)
    certifications: list[ResumeCertificationContent] = Field(default_factory=list)
    professional_training: list[ResumeCertificationContent] = Field(
        default_factory=list
    )
    safety_credentials: list[ResumeCertificationContent] = Field(default_factory=list)
    languages: list[ResumeLanguageContent] = Field(default_factory=list)

    @field_validator("professional_summary")
    @classmethod
    def _summary_not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("professional summary must not be blank")
        return value.strip()

    @field_validator("target_title", mode="before")
    @classmethod
    def _normalize_target_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = str(value).strip()
        return stripped or None


class CoverLetterRecipientContent(BaseModel):
    """Recipient details for a cover-letter content model."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    role: str | None = None
    company: str | None = None


class CoverLetterParagraphContent(BaseModel):
    """A paragraph in a cover letter with optional provenance."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(..., min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)
    source_references: list[str] = Field(default_factory=list)

    @field_validator("text")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("cover-letter paragraph text must not be blank")
        return value.strip()


class CoverLetterDocumentContent(BaseModel):
    """Structured content for a future cover-letter renderer."""

    model_config = ConfigDict(extra="forbid")

    header: ResumeHeaderContent
    date: str | None = None
    company: str | None = None
    recipient: CoverLetterRecipientContent | None = None
    job_title: str | None = None
    salutation: str | None = None
    opening_paragraph: CoverLetterParagraphContent
    value_paragraphs: list[CoverLetterParagraphContent] = Field(default_factory=list)
    company_connection_paragraph: CoverLetterParagraphContent | None = None
    closing_paragraph: CoverLetterParagraphContent
    signature: str = Field(..., min_length=1)

    @field_validator("signature")
    @classmethod
    def _signature_not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("signature must not be blank")
        return value.strip()
