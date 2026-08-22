"""Deterministic document-generation planning foundation for D2.1."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.services.assistance.job_analysis import CompanyResearch, JobSnapshot
from app.services.assistance.profile import CareerTrack, MasterCandidateProfile
from app.services.assistance.resume_tailoring_strategy import ResumeTailoringStrategy


class DocumentType(str, Enum):
    """Supported document categories for later generation work."""

    resume = "resume"
    cover_letter = "cover_letter"


class ClaimPlan(BaseModel):
    """A single claim that a future writer may use with provenance."""

    model_config = ConfigDict(extra="forbid")

    claim: str = Field(..., min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)
    source_type: str | None = None
    confidence: str = Field(default="medium")
    allowed_career_tracks: list[CareerTrack] = Field(default_factory=list)
    importance: str = Field(default="medium")
    approved: bool = False

    @field_validator("claim")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("claim must not be blank")
        return value.strip()

    @model_validator(mode="after")
    def _require_evidence_for_approval(self) -> ClaimPlan:
        if self.approved and not self.evidence_ids:
            raise ValueError("approved claims must have supporting evidence_ids")
        return self


class KeywordPlan(BaseModel):
    """Keyword recommendation preserved from the D1 strategy."""

    model_config = ConfigDict(extra="forbid")

    employer_term: str = Field(..., min_length=1)
    normalized_term: str = Field(..., min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)
    priority: str = Field(default="medium")
    recommended_usage: str = Field(..., min_length=1)
    approved: bool = False

    @field_validator("employer_term", "normalized_term", "recommended_usage")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("keyword fields must not be blank")
        return value.strip()

    @model_validator(mode="after")
    def _require_supporting_evidence(self) -> KeywordPlan:
        if self.approved and not self.evidence_ids:
            raise ValueError("approved keywords must have evidence_ids")
        return self


class DocumentSectionPlan(BaseModel):
    """Planned inclusion and ordering for a particular resume section."""

    model_config = ConfigDict(extra="forbid")

    section_name: str = Field(..., min_length=1)
    include: bool = True
    priority: int = Field(default=1)
    reason: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)

    @field_validator("section_name")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("section_name must not be blank")
        return value.strip()


class ResumeGenerationPlan(BaseModel):
    """Structured, non-prose instructions for a future resume writer."""

    model_config = ConfigDict(extra="forbid")

    target_role: str = Field(..., min_length=1)
    target_seniority: str | None = None
    career_track: CareerTrack | None = None
    positioning: list[str] = Field(default_factory=list)
    strengths_to_emphasize: list[str] = Field(default_factory=list)
    skills_to_emphasize: list[str] = Field(default_factory=list)
    experience_to_emphasize: list[str] = Field(default_factory=list)
    projects_to_emphasize: list[str] = Field(default_factory=list)
    education_to_emphasize: list[str] = Field(default_factory=list)
    keywords_to_use: list[str] = Field(default_factory=list)
    claims_to_avoid: list[str] = Field(default_factory=list)
    information_to_de_emphasize: list[str] = Field(default_factory=list)
    sections: list[DocumentSectionPlan] = Field(default_factory=list)
    claims: list[ClaimPlan] = Field(default_factory=list)
    prohibited_claims: list[str] = Field(default_factory=list)
    ats_guidance: list[str] = Field(default_factory=list)
    negative_guidance: list[str] = Field(default_factory=list)

    @field_validator("target_role")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("target_role must not be blank")
        return value.strip()


class CoverLetterGenerationPlan(BaseModel):
    """Structured cover-letter brief for a future writer."""

    model_config = ConfigDict(extra="forbid")

    target_role: str = Field(..., min_length=1)
    company_name: str = Field(..., min_length=1)
    company_research_points: list[str] = Field(default_factory=list)
    role_specific_points: list[str] = Field(default_factory=list)
    candidate_strengths: list[str] = Field(default_factory=list)
    relevant_projects: list[str] = Field(default_factory=list)
    relevant_technologies: list[str] = Field(default_factory=list)
    motivation_points: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    claims_to_avoid: list[str] = Field(default_factory=list)

    @field_validator("target_role", "company_name")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("cover-letter fields must not be blank")
        return value.strip()


class DocumentGenerationPlan(BaseModel):
    """Deterministic plan consumed by later document writers."""

    model_config = ConfigDict(extra="forbid")

    document_type: DocumentType = Field(default=DocumentType.resume)
    company_research: CompanyResearch | None = None
    resume_plan: ResumeGenerationPlan | None = None
    cover_letter_plan: CoverLetterGenerationPlan | None = None
    claims: list[ClaimPlan] = Field(default_factory=list)
    keyword_plan: list[KeywordPlan] = Field(default_factory=list)
    prohibited_claims: list[str] = Field(default_factory=list)
    profile_version: str = Field(..., min_length=1)
    strategy_version: str = Field(..., min_length=1)
    generation_version: str = Field(default="d3.8")
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("profile_version", "strategy_version")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("version fields must not be blank")
        return value.strip()


def _supported_claims_for_track(
    primary_track: CareerTrack,
    profile: MasterCandidateProfile,
) -> list[ClaimPlan]:
    claims: list[ClaimPlan] = []
    track_text = primary_track.value.lower()

    if "backend" in track_text:
        for skill_name in ["Python", "FastAPI", "PostgreSQL", "SQLModel", "pytest"]:
            skill = next(
                (item for item in profile.skills if item.name == skill_name), None
            )
            if skill is not None:
                claims.append(
                    ClaimPlan(
                        claim=skill_name,
                        evidence_ids=skill.evidence_ids,
                        source_type="skill",
                        confidence="high",
                        allowed_career_tracks=skill.career_tracks,
                        importance="high",
                        approved=bool(skill.evidence_ids),
                    )
                )

    if "biomedical" in track_text:
        education = next(
            (
                item
                for item in profile.education
                if item.degree.startswith("M.Sc.")
                and "Biomedical Engineering" in item.field_of_study
            ),
            None,
        )
        if education is not None:
            claims.append(
                ClaimPlan(
                    claim="Master's degree in Biomedical Engineering",
                    evidence_ids=education.evidence_ids,
                    source_type="education",
                    confidence="high",
                    allowed_career_tracks=education.career_tracks,
                    importance="high",
                    approved=bool(education.evidence_ids),
                )
            )
        research = next(
            (item for item in profile.experience if "Research" in item.title),
            None,
        )
        if research is not None:
            claims.append(
                ClaimPlan(
                    claim="Biomedical research and laboratory workflow evidence",
                    evidence_ids=research.evidence_ids,
                    source_type="experience",
                    confidence="high",
                    allowed_career_tracks=research.career_tracks,
                    importance="high",
                    approved=bool(research.evidence_ids),
                )
            )

    if primary_track == CareerTrack.CUSTOMER_SUPPORT:
        claims.append(
            ClaimPlan(
                claim="Technical troubleshooting and communication support",
                evidence_ids=["ev_exp_alx", "ev_proj_ai_career_agent"],
                source_type="transferable",
                confidence="medium",
                allowed_career_tracks=[
                    CareerTrack.CUSTOMER_SUPPORT,
                    CareerTrack.TECHNICAL_SUPPORT,
                ],
                importance="medium",
                approved=True,
            )
        )

    if primary_track == CareerTrack.LOGISTICS_OPERATIONS:
        claims.append(
            ClaimPlan(
                claim="Operations, coordination, and documentation discipline",
                evidence_ids=["ev_exp_akim", "ev_ach_15pct"],
                source_type="operations",
                confidence="medium",
                allowed_career_tracks=[
                    CareerTrack.LOGISTICS_OPERATIONS,
                    CareerTrack.OPERATIONS,
                ],
                importance="medium",
                approved=True,
            )
        )

    return claims


def _resume_sections(strategy: ResumeTailoringStrategy) -> list[DocumentSectionPlan]:
    sections: list[DocumentSectionPlan] = []
    for section in strategy.resume_section_strategy.sections:
        sections.append(
            DocumentSectionPlan(
                section_name=section.section_name,
                include=section.visible,
                priority=section.priority,
                reason=section.reason or "Keep section aligned with the target track.",
                evidence_ids=[],
            )
        )
    return sections


def _build_keyword_plan(strategy: ResumeTailoringStrategy) -> list[KeywordPlan]:
    plans: list[KeywordPlan] = []
    for item in strategy.keyword_recommendations:
        plans.append(
            KeywordPlan(
                employer_term=item.employer_term,
                normalized_term=item.normalized_term,
                evidence_ids=item.evidence_ids,
                priority=item.priority,
                recommended_usage=(
                    "Use in a natural, truthful context within the summary or "
                    "skills section where supported by evidence."
                ),
                approved=bool(item.evidence_ids),
            )
        )
    return plans


def _build_resume_plan(
    job_snapshot: JobSnapshot,
    strategy: ResumeTailoringStrategy,
    profile: MasterCandidateProfile,
) -> ResumeGenerationPlan:
    claims = _supported_claims_for_track(strategy.primary_track, profile)
    for requirement_match in strategy.requirement_matches:
        if requirement_match.status in {"missing", "unknown"}:
            continue
        if requirement_match.requirement_name.lower() in {
            "customer support",
            "support specialist",
            "customer service",
        }:
            continue
        claims.append(
            ClaimPlan(
                claim=requirement_match.requirement_name,
                evidence_ids=requirement_match.evidence_ids,
                source_type=requirement_match.category,
                confidence=(
                    "high"
                    if requirement_match.status in {"verified_match", "strong_match"}
                    else "medium"
                ),
                allowed_career_tracks=profile.career_tracks,
                importance="high"
                if requirement_match.status in {"verified_match"}
                else "medium",
                approved=bool(requirement_match.evidence_ids),
            )
        )

    skills_to_emphasize = [item.skill for item in strategy.prioritized_skills]
    experience_to_emphasize = [
        item.experience_id for item in strategy.prioritized_experience
    ]
    projects_to_emphasize = [item.project_id for item in strategy.prioritized_projects]
    education_to_emphasize = [
        item.education_id
        for item in strategy.prioritized_experience
        if item.education_id
    ]
    prohibited = [
        "unsupported technologies",
        "unsupported certifications",
        "unsupported job responsibilities",
        "fabricated metrics",
        "fabricated employment",
        "inflated proficiency",
        "fabricated company knowledge",
        "expert architect lead senior engineer",
    ]

    return ResumeGenerationPlan(
        target_role=job_snapshot.job_title,
        target_seniority=strategy.summary_strategy.target_seniority,
        career_track=strategy.primary_track,
        positioning=strategy.role_positioning,
        strengths_to_emphasize=strategy.summary_strategy.core_strengths,
        skills_to_emphasize=skills_to_emphasize,
        experience_to_emphasize=experience_to_emphasize,
        projects_to_emphasize=projects_to_emphasize,
        education_to_emphasize=education_to_emphasize,
        keywords_to_use=[
            keyword.normalized_term for keyword in _build_keyword_plan(strategy)
        ],
        claims_to_avoid=list(
            dict.fromkeys(
                strategy.critical_gaps
                + strategy.unknown_requirements
                + strategy.excluded_skills
            )
        ),
        information_to_de_emphasize=[
            "generic AI-style language",
            "unsupported seniority claims",
            "unverified technologies",
        ],
        sections=_resume_sections(strategy),
        claims=claims,
        prohibited_claims=prohibited,
        ats_guidance=[
            "Use standard section headings and a simple structure.",
            "Keep text machine-readable and free of graphic-only content.",
            "Place employer terminology naturally and truthfully.",
            "Avoid keyword stuffing and inflated claims.",
            "Use consistent dates, job titles, and technology names.",
        ],
        negative_guidance=[
            "Avoid 'passionate professional' without evidence.",
            "Avoid 'results-driven' when the result is not documented.",
            "Avoid 'dynamic individual' without supporting language.",
            "Avoid 'team player' unless a concrete example is included.",
            "Avoid generic AI phrasing and unsupported claims.",
        ],
    )


def _build_cover_letter_plan(
    job_snapshot: JobSnapshot,
    strategy: ResumeTailoringStrategy,
    company_research: CompanyResearch | None,
    profile: MasterCandidateProfile,
) -> CoverLetterGenerationPlan:
    company_points: list[str] = []
    if company_research is not None:
        company_points.extend(company_research.products_services)
        if company_research.mission:
            company_points.append(company_research.mission)
        company_points.extend(company_research.values)
        company_points.extend(company_research.team_information)
        company_points.extend(company_research.relevant_technology)
        if company_research.location_context:
            company_points.append(company_research.location_context)
    evidence_ids = [
        evidence_id
        for item in strategy.keyword_recommendations
        for evidence_id in item.evidence_ids
    ]
    evidence_ids.extend(
        [
            evidence_id
            for claim in strategy.requirement_matches
            for evidence_id in claim.evidence_ids
        ]
    )

    return CoverLetterGenerationPlan(
        target_role=job_snapshot.job_title,
        company_name=job_snapshot.company,
        company_research_points=company_points,
        role_specific_points=strategy.role_positioning,
        candidate_strengths=strategy.summary_strategy.core_strengths,
        relevant_projects=[item.project_id for item in strategy.prioritized_projects],
        relevant_technologies=[
            technology
            for item in strategy.prioritized_projects
            for technology in item.technologies_to_emphasize
        ],
        motivation_points=[
            "Align the role to the candidate's evidence-backed technical work.",
            "Highlight relevant skills and project experience without exaggeration.",
            "Emphasize a concrete match to actual role requirements.",
        ],
        evidence_ids=list(dict.fromkeys(evidence_ids)),
        claims_to_avoid=[
            "unsupported certifications",
            "fabricated company knowledge",
            "unsupported technologies",
            "generic AI fluff",
        ],
    )


def build_document_generation_plan(
    job_snapshot: JobSnapshot,
    master_profile: MasterCandidateProfile,
    tailoring_strategy: ResumeTailoringStrategy,
    company_research: CompanyResearch | None = None,
) -> DocumentGenerationPlan:
    """Build the deterministic planning layer before any document-writing step."""
    resume_plan = _build_resume_plan(job_snapshot, tailoring_strategy, master_profile)
    cover_letter_plan = _build_cover_letter_plan(
        job_snapshot,
        tailoring_strategy,
        company_research,
        master_profile,
    )
    keyword_plan = _build_keyword_plan(tailoring_strategy)
    claims = [
        *resume_plan.claims,
    ]

    prohibited_claims = [
        "unsupported technologies",
        "unsupported certifications",
        "unsupported job responsibilities",
        "fabricated metrics",
        "fabricated employment",
        "inflated proficiency",
        "fabricated company knowledge",
        "generic AI-style language",
    ]

    seen_claims: set[str] = set()
    unique_claims: list[ClaimPlan] = []
    for claim in claims:
        if claim.claim in seen_claims:
            continue
        seen_claims.add(claim.claim)
        unique_claims.append(claim)

    return DocumentGenerationPlan(
        document_type=DocumentType.resume,
        company_research=company_research,
        resume_plan=resume_plan,
        cover_letter_plan=cover_letter_plan,
        claims=unique_claims,
        keyword_plan=keyword_plan,
        prohibited_claims=prohibited_claims,
        profile_version=master_profile.profile_version,
        strategy_version="resume_tailoring_v1",
        generation_version="d3.8",
    )


__all__ = [
    "ClaimPlan",
    "CoverLetterGenerationPlan",
    "DocumentGenerationPlan",
    "DocumentSectionPlan",
    "DocumentType",
    "KeywordPlan",
    "ResumeGenerationPlan",
    "build_document_generation_plan",
]
