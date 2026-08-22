"""Evidence-backed master candidate profile model for future resume generation."""

from __future__ import annotations

from enum import Enum

from pydantic import AnyUrl, BaseModel, ConfigDict, Field, field_validator


class CareerTrack(str, Enum):
    """Career presentation strategies supported by the same factual profile."""

    BACKEND_SOFTWARE_ENGINEERING = "backend_software_engineering"
    SOFTWARE_ENGINEERING = "software_engineering"
    QA_TESTING = "qa_testing"
    TECHNICAL_SUPPORT = "technical_support"
    DATA_AUTOMATION = "data_automation"
    BIOMEDICAL_ENGINEERING = "biomedical_engineering"
    LABORATORY_BIOTECH = "laboratory_biotech"
    QUALITY_OPERATIONS = "quality_operations"
    CUSTOMER_SUPPORT = "customer_support"
    CUSTOMER_SERVICE = "customer_service"
    LOGISTICS_OPERATIONS = "logistics_operations"
    ADMINISTRATIVE_OPERATIONS = "administrative_operations"
    OPERATIONS = "operations"
    GRADUATE_INTERNSHIP = "graduate_internship"


class SeniorityLevel(str, Enum):
    """Candidate seniority preferences and role targeting."""

    INTERNSHIP = "internship"
    GRADUATE = "graduate"
    ENTRY_LEVEL = "entry_level"
    JUNIOR = "junior"
    ASSOCIATE = "associate"
    MID_LEVEL = "mid_level"
    SENIOR = "senior"
    LEAD = "lead"
    MANAGER = "manager"


class SkillProficiency(str, Enum):
    """Conservative skill proficiency level for evidence-backed generation."""

    BEGINNER = "beginner"
    WORKING_KNOWLEDGE = "working_knowledge"
    INTERMEDIATE = "intermediate"
    STRONG = "strong"
    ADVANCED = "advanced"


class SourceType(str, Enum):
    """Source categories for evidence provenance."""

    CV = "cv"
    RESUME = "resume"
    PROJECT_REPOSITORY = "project_repository"
    ACADEMIC_PROJECT = "academic_project"
    EMPLOYMENT = "employment"
    CERTIFICATION = "certification"
    USER_PROVIDED = "user_provided"
    OTHER = "other"


class EvidenceStrength(str, Enum):
    """Strength of evidence supporting a claim."""

    WEAK = "weak"
    MODERATE = "moderate"
    STRONG = "strong"


class CredentialCategory(str, Enum):
    """Presentation category for credential and training records."""

    CERTIFICATION = "certification"
    PROFESSIONAL_TRAINING = "professional_training"
    SAFETY_TRAINING = "safety_training"


class SkillCategory(str, Enum):
    """Categories for structured skill taxonomy."""

    PROGRAMMING_LANGUAGE = "programming_language"
    FRAMEWORK = "framework"
    LIBRARY = "library"
    DATABASE = "database"
    API = "api"
    TESTING = "testing"
    DEVOPS = "devops"
    TOOLING = "tooling"
    FRONTEND = "frontend"
    BACKEND = "backend"
    DATA = "data"
    SCIENTIFIC = "scientific"
    LABORATORY = "laboratory"
    ENGINEERING = "engineering"
    SOFT_SKILL = "soft_skill"
    BUSINESS = "business"
    OPERATIONS = "operations"
    OTHER = "other"


class ContactInformation(BaseModel):
    """Candidate contact and public profile details."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(..., min_length=1)
    email: str = Field(..., min_length=1)
    phone: str | None = None
    city: str | None = None
    country: str | None = None
    linkedin_url: str | None = None
    github_url: str | None = None
    portfolio_url: str | None = None

    @field_validator("full_name", "email")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("must not be blank")
        return value.strip()

    @field_validator("linkedin_url", "github_url", "portfolio_url", mode="before")
    @classmethod
    def _validate_url_field(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = str(value).strip()
        if not normalized:
            raise ValueError("URL must not be blank")
        AnyUrl(normalized)
        return normalized


class EducationEntry(BaseModel):
    """Education history with evidence backing."""

    model_config = ConfigDict(extra="forbid")

    institution: str = Field(..., min_length=1)
    degree: str = Field(..., min_length=1)
    field_of_study: str = Field(..., min_length=1)
    location: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    description: str | None = None
    relevant_coursework: list[str] = Field(default_factory=list)
    career_tracks: list[CareerTrack] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    source: str | None = None

    @field_validator("institution", "degree", "field_of_study")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("must not be blank")
        return value.strip()


class ExperienceEntry(BaseModel):
    """One employment or structured experience record."""

    model_config = ConfigDict(extra="forbid")

    organization: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    location: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    employment_type: str | None = None
    summary: str | None = None
    responsibilities: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    career_tracks: list[CareerTrack] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    source: str | None = None

    @field_validator("organization", "title")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("must not be blank")
        return value.strip()


class ProjectEntry(BaseModel):
    """Project evidence used for resume and role matching."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    description: str | None = None
    role: str | None = None
    status: str | None = None
    repository_url: str | None = None
    live_url: str | None = None
    technologies: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    career_tracks: list[CareerTrack] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    source: str | None = None

    @field_validator("name")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("must not be blank")
        return value.strip()

    @field_validator("repository_url", "live_url", mode="before")
    @classmethod
    def _validate_project_urls(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = str(value).strip()
        if not normalized:
            raise ValueError("URL must not be blank")
        AnyUrl(normalized)
        return normalized


class SkillEntry(BaseModel):
    """Skill entry with conservative proficiency and evidence provenance."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    category: SkillCategory = Field(...)
    proficiency: SkillProficiency = Field(...)
    years_experience: int | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    career_tracks: list[CareerTrack] = Field(default_factory=list)
    aliases: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("must not be blank")
        return value.strip()

    @field_validator("years_experience")
    @classmethod
    def _non_negative_experience(cls, value: int | None) -> int | None:
        if value is not None and value < 0:
            raise ValueError("years_experience must be non-negative")
        return value


class CertificationEntry(BaseModel):
    """Professional and academic certifications."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    category: CredentialCategory = Field(default=CredentialCategory.CERTIFICATION)
    issuer: str | None = None
    issue_date: str | None = None
    expiry_date: str | None = None
    credential_id: str | None = None
    credential_url: str | None = None
    description: str | None = None
    career_tracks: list[CareerTrack] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("must not be blank")
        return value.strip()

    @field_validator("credential_url", mode="before")
    @classmethod
    def _validate_credential_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = str(value).strip()
        if not normalized:
            raise ValueError("URL must not be blank")
        AnyUrl(normalized)
        return normalized


class LanguageEntry(BaseModel):
    """Language fluency and evidence."""

    model_config = ConfigDict(extra="forbid")

    language: str = Field(..., min_length=1)
    proficiency: str = Field(..., min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)

    @field_validator("language", "proficiency")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("must not be blank")
        return value.strip()


class AchievementEntry(BaseModel):
    """Structured, measurable achievements with provenance."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1)
    description: str | None = None
    metric: str | None = None
    context: str | None = None
    career_tracks: list[CareerTrack] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    source: str | None = None

    @field_validator("title")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("must not be blank")
        return value.strip()


class EvidenceItem(BaseModel):
    """Traceable claim provenance for all factual profile statements."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., min_length=1)
    claim: str = Field(..., min_length=1)
    source_type: SourceType = Field(...)
    source_reference: str = Field(..., min_length=1)
    verified: bool = True
    allowed_career_tracks: list[CareerTrack] = Field(default_factory=list)
    strength: EvidenceStrength = Field(default=EvidenceStrength.MODERATE)
    notes: str | None = None

    @field_validator("id", "claim", "source_reference")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("must not be blank")
        return value.strip()


class TargetRolePreferences(BaseModel):
    """Current role targets and preferences."""

    model_config = ConfigDict(extra="forbid")

    preferred_titles: list[str] = Field(default_factory=list)
    preferred_seniority: list[SeniorityLevel] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    remote_preference: bool = False
    relocation_preference: bool = False
    industries: list[str] = Field(default_factory=list)
    excluded_industries: list[str] = Field(default_factory=list)
    preferred_career_tracks: list[CareerTrack] = Field(default_factory=list)


class MasterCandidateProfile(BaseModel):
    """Canonical factual profile used for future document generation."""

    model_config = ConfigDict(extra="forbid")

    profile_version: str = Field(..., min_length=1)
    contact: ContactInformation = Field(...)
    headline: str = Field(..., min_length=1)
    professional_summary: str = Field(..., min_length=1)
    career_tracks: list[CareerTrack] = Field(default_factory=list)
    education: list[EducationEntry] = Field(default_factory=list)
    experience: list[ExperienceEntry] = Field(default_factory=list)
    projects: list[ProjectEntry] = Field(default_factory=list)
    skills: list[SkillEntry] = Field(default_factory=list)
    certifications: list[CertificationEntry] = Field(default_factory=list)
    languages: list[LanguageEntry] = Field(default_factory=list)
    achievements: list[AchievementEntry] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    target_role_preferences: TargetRolePreferences = Field(
        default_factory=TargetRolePreferences
    )
    notes: str | None = None

    @field_validator("profile_version")
    @classmethod
    def _profile_version_not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("profile_version must not be blank")
        return value.strip()


__all__ = [
    "AchievementEntry",
    "CareerTrack",
    "CertificationEntry",
    "ContactInformation",
    "CredentialCategory",
    "EducationEntry",
    "EvidenceItem",
    "EvidenceStrength",
    "ExperienceEntry",
    "LanguageEntry",
    "MasterCandidateProfile",
    "ProjectEntry",
    "SkillCategory",
    "SkillEntry",
    "SkillProficiency",
    "SourceType",
    "SeniorityLevel",
    "TargetRolePreferences",
]
