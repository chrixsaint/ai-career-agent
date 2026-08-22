"""Local-first document generation for resume and cover-letter packages."""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from docx import Document
from pydantic import BaseModel, ConfigDict, Field

from app.services.ai.base import AIProvider, AIRequest
from app.services.assistance.cover_letter_renderer import render_cover_letter
from app.services.assistance.document_content import (
    CoverLetterDocumentContent,
    CoverLetterParagraphContent,
    CoverLetterRecipientContent,
    ResumeBulletContent,
    ResumeCertificationContent,
    ResumeDocumentContent,
    ResumeEducationContent,
    ResumeExperienceContent,
    ResumeHeaderContent,
    ResumeProjectContent,
    ResumeSkillGroupContent,
)
from app.services.assistance.document_generation_plan import (
    DocumentGenerationPlan,
    build_document_generation_plan,
)
from app.services.assistance.document_validator import (
    DocumentValidationIssue,
    DocumentValidationResult,
    validate_cover_letter_document,
    validate_rendered_docx,
    validate_resume_document,
)
from app.services.assistance.evidence_relevance_filter import (
    RelevanceCategory,
    select_candidate_evidence,
)
from app.services.assistance.job_analysis import (
    ApplicationSnapshot,
    ApplicationStatus,
    ApplicationStrategy,
    CompanyResearch,
    JobCandidateMatch,
    JobSnapshot,
    MatchedRequirement,
    extract_job_requirements,
    generate_application_reference,
)
from app.services.assistance.output_safety import ensure_generated_output_root
from app.services.assistance.profile import (
    CareerTrack,
    CredentialCategory,
    ExperienceEntry,
    MasterCandidateProfile,
    SkillCategory,
)
from app.services.assistance.profile_data import MASTER_CANDIDATE_PROFILE
from app.services.assistance.resume_renderer import render_resume
from app.services.assistance.resume_tailoring_strategy import (
    ResumeTailoringStrategy,
    _Normalizer,
    build_resume_tailoring_strategy,
)


class _TextDocumentOutput(BaseModel):
    resume_text: str
    cover_letter_text: str


@dataclass(frozen=True)
class _CoverLetterEvidenceItem:
    source_type: str
    source_id: str
    display_name: str
    relevance: str
    evidence_ids: tuple[str, ...]
    capabilities: tuple[str, ...] = ()
    responsibilities: tuple[str, ...] = ()
    achievements: tuple[str, ...] = ()
    measurable_facts: tuple[str, ...] = ()
    technologies: tuple[str, ...] = ()
    skills: tuple[str, ...] = ()
    role: str | None = None
    status: str | None = None
    summary: str | None = None
    employment_type: str | None = None


@dataclass(frozen=True)
class _CoverLetterEvidenceInterpretation:
    evidence_ids: tuple[str, ...]
    source_type: str
    candidate_action: str
    concrete_result: str
    demonstrated_capability: str
    vacancy_relevance: str
    direct_or_transferable: str


@dataclass(frozen=True)
class _CoverLetterEvidenceContext:
    job_title: str
    company_name: str
    requirements: tuple[str, ...]
    responsibilities: tuple[str, ...]
    technologies: tuple[str, ...]
    selected_direct_requirements: tuple[str, ...]
    selected_transferable_requirements: tuple[str, ...]
    selected_adjacent_requirements: tuple[str, ...]
    selected_skills: tuple[_CoverLetterEvidenceItem, ...]
    selected_experiences: tuple[_CoverLetterEvidenceItem, ...]
    selected_projects: tuple[_CoverLetterEvidenceItem, ...]
    selected_capabilities: tuple[str, ...]
    selected_achievements: tuple[str, ...]
    selected_quantitative_facts: tuple[str, ...]
    primary_evidence_dimension: str
    secondary_evidence_dimension: str | None
    bridge_capabilities: tuple[str, ...]
    excluded_requirements: tuple[str, ...]
    missing_requirements: tuple[str, ...]
    unknown_requirements: tuple[str, ...]
    excluded_claims: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    company_facts: tuple[str, ...] = ()
    company_sources: tuple[str, ...] = ()
    candidate_identity: tuple[str, ...] = ()
    vacancy_challenge: str = ""


CoverLetterEvidenceContext = _CoverLetterEvidenceContext


@dataclass(frozen=True)
class _CoverLetterNarrativePlan:
    primary_dimension: str
    secondary_dimension: str | None
    strongest_evidence: _CoverLetterEvidenceItem | None
    supporting_evidence: _CoverLetterEvidenceItem | None
    strongest_achievement: str | None
    bridge_capability: str | None
    omitted_requirements: tuple[str, ...]
    primary_theme: tuple[str, ...] = ()
    secondary_theme: tuple[str, ...] = ()
    bridge_theme: tuple[str, ...] = ()
    relevant_experiences: tuple[_CoverLetterEvidenceItem, ...] = ()
    relevant_projects: tuple[_CoverLetterEvidenceItem, ...] = ()
    quantitative_proof: tuple[str, ...] = ()
    company_connection: tuple[str, ...] = ()
    requirements_to_address: tuple[str, ...] = ()
    evidence_to_avoid: tuple[str, ...] = ()
    narrative_order: tuple[str, ...] = ()
    grounding_status: str = "insufficient"
    evidence_interpretations: tuple[_CoverLetterEvidenceInterpretation, ...] = ()


class _ProviderCoverLetterDraft(BaseModel):
    """Provider output limited to body paragraphs, never document metadata."""

    model_config = ConfigDict(extra="forbid")

    paragraphs: list[str] = Field(..., min_length=2, max_length=4)


class _ResumeBulletRewriteResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rewritten_bullet: str = Field(..., min_length=1)
    preserved_evidence_ids: list[str] = Field(default_factory=list)


class _CoverLetterValidationDisposition(str, Enum):
    SAFE = "safe"
    RETRYABLE_UNSAFE = "retryable_unsafe"
    HARD_UNSAFE = "hard_unsafe"


class _SemanticAuditIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim: str
    category: str
    severity: str
    reason: str
    expected_evidence_ids: list[str] = Field(default_factory=list)
    source_type: str | None = None
    source_id: str | None = None


class _SemanticClaimAudit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    disposition: _CoverLetterValidationDisposition
    issues: list[_SemanticAuditIssue] = Field(default_factory=list)


@dataclass(frozen=True)
class _CoverLetterClaimIssue:
    claim: str
    category: str
    severity: str
    reason: str
    expected_evidence_ids: tuple[str, ...] = ()
    source_type: str | None = None
    source_id: str | None = None


@dataclass(frozen=True)
class _CoverLetterValidationResult:
    disposition: _CoverLetterValidationDisposition
    issues: tuple[_CoverLetterClaimIssue, ...] = ()

    @property
    def passed(self) -> bool:
        return self.disposition == _CoverLetterValidationDisposition.SAFE


class DocumentGenerator:
    """Render ATS-safe resume and cover-letter documents from structured plans."""

    _VISIBLE_DASHES = "\u002d\u2010\u2011\u2012\u2013\u2014\u2015"

    @classmethod
    def _normalize_cover_letter_prose(cls, text: str) -> str:
        return text.translate(
            {ord(character): " " for character in cls._VISIBLE_DASHES}
        )

    def __init__(self, *, output_root: str | Path = "generated") -> None:
        self.output_root = ensure_generated_output_root(output_root)

    def generate_application_documents(
        self,
        *,
        job_snapshot: JobSnapshot,
        master_profile: MasterCandidateProfile,
        tailoring_strategy: ResumeTailoringStrategy,
        document_plan: DocumentGenerationPlan | None = None,
        company_research: CompanyResearch | None = None,
        provider: AIProvider | None = None,
        application_id: str | None = None,
    ) -> dict[str, Any]:
        """Generate a local application package with versioned metadata."""
        effective_plan = document_plan or build_document_generation_plan(
            job_snapshot,
            master_profile,
            tailoring_strategy,
            company_research,
        )

        selected_application_id = application_id or self._create_application_id()
        app_dir = (
            self.output_root / "generated" / "applications" / selected_application_id
        )
        app_dir.mkdir(parents=True, exist_ok=False)

        resume_path = app_dir / "resume.docx"
        cover_letter_path = app_dir / "cover_letter.docx"
        metadata_path = app_dir / "metadata.json"

        cover_letter_content = self._build_cover_letter_document_content(
            job_snapshot=job_snapshot,
            master_profile=master_profile,
            tailoring_strategy=tailoring_strategy,
            document_plan=effective_plan,
            company_research=company_research,
            provider=provider,
        )
        resume_text = self._render_resume_text(
            job_snapshot=job_snapshot,
            master_profile=master_profile,
            tailoring_strategy=tailoring_strategy,
            document_plan=effective_plan,
        )
        cover_letter_text = self._render_cover_letter_text(
            job_snapshot=job_snapshot,
            master_profile=master_profile,
            tailoring_strategy=tailoring_strategy,
            document_plan=effective_plan,
            company_research=company_research,
            provider=provider,
            cover_letter_content=cover_letter_content,
        )

        resume_content = self._build_resume_document_content(
            job_snapshot=job_snapshot,
            master_profile=master_profile,
            tailoring_strategy=tailoring_strategy,
            document_plan=effective_plan,
            provider=provider,
        )
        render_resume(resume_content, resume_path)
        render_cover_letter(cover_letter_content, cover_letter_path)
        content_evidence_ids = self._collect_content_evidence_ids(
            resume_content,
            cover_letter_content,
        )
        all_evidence_ids = list(
            dict.fromkeys(
                [
                    *self._collect_evidence_ids(tailoring_strategy, effective_plan),
                    *content_evidence_ids,
                ]
            )
        )

        validation = self._validate_outputs(
            job_snapshot=job_snapshot,
            master_profile=master_profile,
            effective_plan=effective_plan,
            resume_text=resume_text,
            cover_letter_text=cover_letter_text,
            resume_path=resume_path,
            cover_letter_path=cover_letter_path,
        )
        if not validation.passed:
            raise ValueError("Generated document package failed validation")

        metadata = {
            "application_id": selected_application_id,
            "profile_version": master_profile.profile_version,
            "strategy_version": "resume_tailoring_v1",
            "generation_version": "d3.8",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "job_id": job_snapshot.id,
            "job_title": job_snapshot.job_title,
            "company": job_snapshot.company,
            "job_url": job_snapshot.job_url,
            "resume_path": str(resume_path),
            "cover_letter_path": str(cover_letter_path),
            "metadata_path": str(metadata_path),
            "evidence_ids": all_evidence_ids,
            "prohibited_claims": list(dict.fromkeys(effective_plan.prohibited_claims)),
            "company_research": company_research.model_dump(mode="json")
            if company_research
            else None,
        }
        metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

        candidate_match = JobCandidateMatch(
            career_track=tailoring_strategy.primary_track.value,
            primary_track=tailoring_strategy.primary_track.value,
            secondary_tracks=[
                track.value for track in tailoring_strategy.secondary_tracks
            ],
            matched_skills=[
                MatchedRequirement(
                    name=item.skill,
                    status="verified_match",
                    evidence_ids=item.evidence_ids,
                    details=item.relevance or "Verified skill evidence.",
                )
                for item in tailoring_strategy.prioritized_skills
            ],
            matched_experience=[
                MatchedRequirement(
                    name=selection.company_name or selection.experience_id,
                    status="transferable_match",
                    evidence_ids=selection.evidence_ids,
                    details=selection.why_selected,
                )
                for selection in tailoring_strategy.prioritized_experience
            ],
            matched_projects=[
                MatchedRequirement(
                    name=project.project_id,
                    status="verified_match",
                    evidence_ids=project.evidence_ids,
                    details=project.why_selected,
                )
                for project in tailoring_strategy.prioritized_projects
            ],
            matched_education=[
                MatchedRequirement(
                    name=item.degree,
                    status="verified_match",
                    evidence_ids=item.evidence_ids,
                    details=item.institution,
                )
                for item in master_profile.education
            ],
            evidence_ids=all_evidence_ids,
            required_gaps=[],
            preferred_gaps=[],
            unknown_requirements=list(
                dict.fromkeys(tailoring_strategy.unknown_requirements)
            ),
        )

        app_snapshot = ApplicationSnapshot(
            application_id=selected_application_id,
            job_snapshot=job_snapshot,
            candidate_match=candidate_match,
            company_research=company_research
            or CompanyResearch(
                company_name=job_snapshot.company,
                description=(
                    "No public company research was available for this vacancy."
                ),
                research_sources=["local generation fallback"],
            ),
            application_strategy=ApplicationStrategy(
                recommended_resume_focus=job_snapshot.job_title,
                recommended_experience=[
                    selection.company_name or selection.experience_id
                    for selection in tailoring_strategy.prioritized_experience
                ],
                recommended_projects=[
                    project.project_id
                    for project in tailoring_strategy.prioritized_projects
                ],
                recommended_skills=[
                    skill.skill for skill in tailoring_strategy.prioritized_skills
                ],
                recommended_keywords=[
                    keyword.normalized_term for keyword in effective_plan.keyword_plan
                ],
                evidence_to_emphasize=all_evidence_ids,
                positioning_notes=(
                    effective_plan.resume_plan.positioning
                    if effective_plan.resume_plan is not None
                    else []
                ),
            ),
            resume_version="d3.8",
            cover_letter_version="d3.8",
            profile_version=master_profile.profile_version,
            exact_resume_path=str(resume_path),
            exact_cover_letter_path=str(cover_letter_path),
            generated_at=datetime.now(timezone.utc),
            application_status=ApplicationStatus.tailored,
        )

        return {
            "application_id": selected_application_id,
            "resume_path": resume_path,
            "cover_letter_path": cover_letter_path,
            "metadata_path": metadata_path,
            "resume_text": resume_text,
            "cover_letter_text": cover_letter_text,
            "application_snapshot": app_snapshot,
            "metadata": metadata,
            "job_snapshot": job_snapshot,
            "validation": validation,
        }

    def generate_from_job_file(
        self,
        *,
        job_file: str | Path,
        company: str | None = None,
        job_title: str | None = None,
        provider: AIProvider | None = None,
    ) -> dict[str, Any]:
        """Create a local job snapshot from a saved job description file."""
        path = Path(job_file)
        raw_text = path.read_text(encoding="utf-8")
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
        parsed_fields: dict[str, str] = {}
        for raw_line in lines:
            if ":" not in raw_line:
                continue
            key, value = raw_line.split(":", 1)
            label = key.strip().lower()
            cleaned = value.strip()
            if label and cleaned:
                parsed_fields[label] = cleaned

        parsed_title = (
            job_title
            or parsed_fields.get("role")
            or parsed_fields.get("title")
            or (lines[0] if lines else "Local Role")
        )
        parsed_company = (
            company
            or parsed_fields.get("company")
            or parsed_fields.get("organization")
            or (lines[1] if len(lines) > 1 else "Local Company")
        )
        parsed_location = parsed_fields.get("location") or parsed_fields.get("city")
        parsed_employment_type = (
            parsed_fields.get("employment type")
            or parsed_fields.get("employment_type")
            or "Full-time"
        )
        if ":" in parsed_title:
            parsed_title = parsed_title.split(":", 1)[1].strip()
        if ":" in parsed_company:
            parsed_company = parsed_company.split(":", 1)[1].strip()
        description = raw_text.strip() or "Local application description."

        job_snapshot = JobSnapshot(
            id=f"local-{abs(hash(path.name + parsed_title + parsed_company))}",
            company=parsed_company,
            job_title=parsed_title,
            source="local_file",
            job_url=parsed_fields.get("job url") or f"file://{path.as_posix()}",
            original_url=parsed_fields.get("job url") or f"file://{path.as_posix()}",
            location=parsed_location,
            employment_type=parsed_employment_type,
            original_description=description,
            requirements=extract_job_requirements(description),
        )
        strategy = build_resume_tailoring_strategy(
            job_snapshot, MASTER_CANDIDATE_PROFILE
        )
        plan = build_document_generation_plan(
            job_snapshot,
            MASTER_CANDIDATE_PROFILE,
            strategy,
        )
        return self.generate_application_documents(
            job_snapshot=job_snapshot,
            master_profile=MASTER_CANDIDATE_PROFILE,
            tailoring_strategy=strategy,
            document_plan=plan,
            provider=provider,
        )

    def _build_resume_document_content(
        self,
        *,
        job_snapshot: JobSnapshot,
        master_profile: MasterCandidateProfile,
        tailoring_strategy: ResumeTailoringStrategy,
        document_plan: DocumentGenerationPlan,
        provider: AIProvider | None = None,
    ) -> ResumeDocumentContent:
        skill_items = self._select_resume_skill_items(
            job_snapshot,
            tailoring_strategy,
            master_profile,
        )
        experience_items = self._select_resume_experience_items(
            tailoring_strategy,
            master_profile,
            provider,
        )
        project_items = self._select_resume_project_items(
            tailoring_strategy,
            master_profile,
            provider,
        )
        research_project = self._select_resume_research_project(
            tailoring_strategy,
            master_profile,
            provider,
        )
        if research_project is not None:
            project_items.insert(0, research_project)
        education_items = self._select_resume_education_items(master_profile)

        skill_evidence_ids: list[str] = []
        for skill_name in skill_items:
            match = next(
                (
                    item
                    for item in master_profile.skills
                    if item.name.strip().lower() == skill_name.strip().lower()
                    or any(
                        alias.strip().lower() == skill_name.strip().lower()
                        for alias in item.aliases
                    )
                ),
                None,
            )
            if match is not None:
                skill_evidence_ids.extend(match.evidence_ids)
        skill_evidence_ids = list(dict.fromkeys(skill_evidence_ids))

        certifications, professional_training, safety_credentials = (
            self._select_resume_credentials(tailoring_strategy, master_profile)
        )
        languages = [
            {
                "language": entry.language,
                "proficiency": entry.proficiency,
                "evidence_ids": list(entry.evidence_ids),
            }
            for entry in master_profile.languages[:2]
        ]

        return ResumeDocumentContent(
            header=ResumeHeaderContent(
                candidate_name=master_profile.contact.full_name,
                target_title=self._professional_positioning_title(
                    job_snapshot,
                    tailoring_strategy,
                    master_profile,
                ),
                email=master_profile.contact.email,
                phone=master_profile.contact.phone,
                location=master_profile.contact.city,
                linkedin_url=master_profile.contact.linkedin_url,
                github_url=master_profile.contact.github_url,
            ),
            professional_summary=self._build_summary(
                job_snapshot,
                master_profile,
                tailoring_strategy,
                document_plan,
            ),
            technical_skills=[
                ResumeSkillGroupContent(
                    label="TECHNICAL SKILLS",
                    items=skill_items,
                    evidence_ids=skill_evidence_ids,
                )
            ],
            professional_experience=experience_items,
            projects=project_items,
            education=education_items,
            certifications=certifications,
            professional_training=professional_training,
            safety_credentials=safety_credentials,
            languages=languages,
        )

    def _create_application_id(self) -> str:
        existing = []
        app_root = self.output_root / "generated" / "applications"
        if app_root.exists():
            existing = [
                child.name
                for child in app_root.iterdir()
                if child.is_dir() and child.name.startswith("A-")
            ]
        return generate_application_reference(existing)

    @staticmethod
    def _professional_positioning_title(
        job_snapshot: JobSnapshot,
        tailoring_strategy: ResumeTailoringStrategy,
        profile: MasterCandidateProfile,
    ) -> str:
        if job_snapshot.job_title.strip():
            return job_snapshot.job_title.strip()
        track_titles = {
            "backend_software_engineering": "Junior Backend Engineer",
            "technical_support": "Support Engineer",
            "customer_support": "Support Engineer",
            "software_engineering": "Junior Software Engineer",
        }
        return track_titles.get(
            tailoring_strategy.primary_track.value,
            profile.headline.strip(),
        )

    @staticmethod
    def _has_verified_company_fact(company_research: CompanyResearch | None) -> bool:
        if company_research is None:
            return False

        if (
            not company_research.company_name
            or not company_research.company_name.strip()
        ):
            return False

        fallback_markers = {
            "no public company research",
            "no verified public company research",
            "local generation fallback",
            "local opportunity",
            "fallback",
        }
        source_text = " ".join(company_research.research_sources).lower()
        if any(marker in source_text for marker in fallback_markers):
            return False

        meaningful_fields = [
            company_research.mission,
            company_research.description,
            *company_research.products_services,
            *company_research.values,
            *company_research.team_information,
            *company_research.relevant_technology,
            company_research.location_context,
        ]
        if any(
            field is not None
            and str(field).strip()
            and any(marker in str(field).lower() for marker in fallback_markers)
            for field in meaningful_fields
        ):
            return False

        has_meaningful_fact = any(
            field is not None and str(field).strip() for field in meaningful_fields
        )
        return has_meaningful_fact

    @staticmethod
    def _cover_letter_evidence_context(
        *,
        job_snapshot: JobSnapshot,
        master_profile: MasterCandidateProfile,
        tailoring_strategy: ResumeTailoringStrategy,
        company_research: CompanyResearch | None,
    ) -> _CoverLetterEvidenceContext:
        selection = select_candidate_evidence(
            job_snapshot,
            master_profile,
            tailoring_strategy,
        )
        requirement_items = [
            *job_snapshot.requirements.required_skills,
            *job_snapshot.requirements.preferred_skills,
            *job_snapshot.requirements.observed_skills,
            *job_snapshot.requirements.required_qualifications,
            *job_snapshot.requirements.preferred_qualifications,
            *job_snapshot.requirements.observed_qualifications,
            *job_snapshot.requirements.responsibilities,
            *job_snapshot.requirements.technologies,
            *job_snapshot.requirements.experience_requirements,
        ]
        strategy_experiences = {
            item.experience_id: item
            for item in tailoring_strategy.prioritized_experience
        }
        strategy_projects = {
            item.project_id: item for item in tailoring_strategy.prioritized_projects
        }

        selected_experiences: list[_CoverLetterEvidenceItem] = []
        for item in selection.selected_experiences:
            experience = next(
                (
                    candidate
                    for candidate in master_profile.experience
                    if candidate.organization == item.organization
                    or candidate.source == item.experience_id
                    or item.experience_id in candidate.evidence_ids
                ),
                None,
            )
            if experience is None:
                continue
            strategy_item = strategy_experiences.get(item.experience_id)
            if strategy_item is None:
                strategy_item = next(
                    (
                        candidate
                        for candidate in tailoring_strategy.prioritized_experience
                        if candidate.company_name == experience.organization
                        or candidate.experience_id == experience.source
                        or candidate.experience_id in experience.evidence_ids
                    ),
                    None,
                )
            capabilities = tuple(
                strategy_item.capabilities_to_emphasize
                if strategy_item is not None
                else ()
            )
            if not capabilities:
                continue
            selected_experiences.append(
                _CoverLetterEvidenceItem(
                    source_type="experience",
                    source_id=experience.source or experience.organization,
                    display_name=f"{experience.title} at {experience.organization}",
                    relevance=item.relevance.value,
                    evidence_ids=tuple(dict.fromkeys(experience.evidence_ids)),
                    capabilities=capabilities,
                    responsibilities=tuple(experience.responsibilities),
                    achievements=tuple(experience.achievements),
                    measurable_facts=tuple(
                        strategy_item.measurable_facts_available
                        if strategy_item is not None
                        else ()
                    ),
                    technologies=tuple(experience.technologies),
                    skills=tuple(experience.skills),
                    summary=experience.summary,
                    employment_type=experience.employment_type,
                )
            )

        selected_projects: list[_CoverLetterEvidenceItem] = []
        for item in selection.selected_projects:
            project = next(
                (
                    candidate
                    for candidate in master_profile.projects
                    if candidate.name.lower() == item.project_id.lower()
                    or item.project_id in candidate.evidence_ids
                ),
                None,
            )
            if project is None:
                continue
            strategy_item = strategy_projects.get(
                project.name.lower().replace(" ", "_")
            )
            capabilities = tuple(
                strategy_item.capabilities_to_emphasize
                if strategy_item is not None
                else ()
            )
            if not capabilities:
                continue
            selected_projects.append(
                _CoverLetterEvidenceItem(
                    source_type="project",
                    source_id=project.source or project.name,
                    display_name=project.name,
                    relevance=item.relevance.value,
                    evidence_ids=tuple(dict.fromkeys(project.evidence_ids)),
                    capabilities=capabilities,
                    responsibilities=tuple(project.responsibilities),
                    achievements=tuple(project.achievements),
                    technologies=tuple(project.technologies),
                    skills=tuple(project.skills),
                    role=project.role,
                    status=project.status,
                    summary=project.description,
                )
            )

        selected_skills = tuple(
            _CoverLetterEvidenceItem(
                source_type="skill",
                source_id=item.skill,
                display_name=item.skill,
                relevance=item.relevance.value,
                evidence_ids=tuple(dict.fromkeys(item.evidence_ids)),
                skills=(item.skill,),
            )
            for item in selection.selected_skills
        )
        direct_relevance = {
            RelevanceCategory.required_relevant,
            RelevanceCategory.preferred_relevant,
            RelevanceCategory.strongly_relevant,
        }
        adjacent_relevance = {
            RelevanceCategory.moderately_relevant,
            RelevanceCategory.low_relevance,
        }
        selected_direct_requirements = tuple(
            dict.fromkeys(
                item.requirement_reference
                for item in selection.selected_skills
                if item.requirement_reference and item.relevance in direct_relevance
            )
        )
        selected_transferable_requirements = tuple(
            dict.fromkeys(
                item.requirement_reference
                for item in selection.selected_skills
                if item.requirement_reference
                and item.relevance == RelevanceCategory.transferable
            )
        )
        selected_adjacent_requirements = tuple(
            dict.fromkeys(
                item.requirement_reference
                for item in selection.selected_skills
                if item.requirement_reference and item.relevance in adjacent_relevance
            )
        )
        selected_evidence = [*selected_experiences, *selected_projects]
        selected_capabilities = tuple(
            dict.fromkeys(
                capability
                for item in selected_evidence
                for capability in item.capabilities
                if capability
            )
        )
        selected_achievements = tuple(
            dict.fromkeys(
                achievement
                for item in selected_evidence
                for achievement in item.achievements
                if achievement
            )
        )
        selected_quantitative_facts = tuple(
            dict.fromkeys(
                fact
                for item in selected_evidence
                for fact in item.measurable_facts
                if fact and re.search(r"\d", fact)
            )
        )
        primary_dimension = tailoring_strategy.primary_track.value
        secondary_dimensions = tuple(
            track.value
            for track in tailoring_strategy.secondary_tracks
            if track.value != primary_dimension
        )
        aggregate_evidence_ids = tuple(
            dict.fromkeys(
                evidence_id
                for item in [
                    *selected_skills,
                    *selected_experiences,
                    *selected_projects,
                ]
                for evidence_id in item.evidence_ids
            )
        )
        company_facts: list[str] = []
        company_sources: list[str] = []
        if DocumentGenerator._has_verified_company_fact(company_research):
            assert company_research is not None
            company_facts.extend(
                item
                for item in [
                    company_research.description,
                    company_research.mission,
                    *company_research.products_services,
                    *company_research.values,
                    *company_research.team_information,
                    *company_research.relevant_technology,
                    company_research.location_context,
                ]
                if item and item.strip()
            )
            company_sources.extend(company_research.research_sources)

        candidate_identity = tuple(
            education.degree.split("(", 1)[0].strip()
            for education in master_profile.education[:2]
        )
        vacancy_sentences = tuple(
            sentence.strip()
            for sentence in re.split(r"[\n.!?]+", job_snapshot.original_description)
            if sentence.strip()
        )
        challenge_terms = (
            "automate",
            "automation",
            "build",
            "cloud",
            "develop",
            "infrastructure",
            "integrat",
            "lifecycle",
            "network",
            "open source",
            "orchestrat",
            "persist",
            "service",
            "test",
            "validat",
        )
        challenge_candidates = [
            sentence
            for sentence in vacancy_sentences
            if sentence.lower() not in {"test vacancy", "test job description"}
            and not any(
                marker in sentence.lower()
                for marker in (
                    "skip to",
                    "job details",
                    "language",
                    "view profile",
                    "loading",
                    "privacy",
                    "global commerce",
                    "unique talents",
                )
            )
            and len(sentence.split()) >= 8
            and any(term in sentence.lower() for term in challenge_terms)
        ]
        vacancy_challenge = ""
        if challenge_candidates:
            selected_challenge = max(
                challenge_candidates,
                key=lambda sentence: sum(
                    term in sentence.lower() for term in challenge_terms
                ),
            )
            selected_challenge = re.sub(
                r"^(?:what you(?:'|’)ll do|what you bring|meet the team)\s+",
                "",
                selected_challenge,
                flags=re.IGNORECASE,
            ).strip()
            vacancy_challenge = selected_challenge.rstrip(". ")

        return _CoverLetterEvidenceContext(
            job_title=job_snapshot.job_title,
            company_name=job_snapshot.company,
            requirements=tuple(item.name for item in requirement_items),
            responsibilities=tuple(
                item.name for item in job_snapshot.requirements.responsibilities
            ),
            technologies=tuple(
                item.name for item in job_snapshot.requirements.technologies
            ),
            selected_direct_requirements=selected_direct_requirements,
            selected_transferable_requirements=selected_transferable_requirements,
            selected_adjacent_requirements=selected_adjacent_requirements,
            selected_skills=selected_skills,
            selected_experiences=tuple(selected_experiences),
            selected_projects=tuple(selected_projects),
            selected_capabilities=selected_capabilities,
            selected_achievements=selected_achievements,
            selected_quantitative_facts=selected_quantitative_facts,
            primary_evidence_dimension=primary_dimension,
            secondary_evidence_dimension=(
                secondary_dimensions[0] if secondary_dimensions else None
            ),
            bridge_capabilities=selected_capabilities,
            excluded_requirements=tuple(selection.excluded_requirements),
            missing_requirements=tuple(selection.missing_requirements),
            unknown_requirements=tuple(selection.unknown_requirements),
            excluded_claims=tuple(
                dict.fromkeys(
                    [
                        *selection.excluded_requirements,
                        *selection.missing_requirements,
                        *selection.unknown_requirements,
                    ]
                )
            ),
            evidence_ids=aggregate_evidence_ids,
            company_facts=tuple(dict.fromkeys(company_facts)),
            company_sources=tuple(dict.fromkeys(company_sources)),
            candidate_identity=candidate_identity,
            vacancy_challenge=vacancy_challenge,
        )

    @staticmethod
    def _cover_letter_dimension(
        tailoring_strategy: ResumeTailoringStrategy,
    ) -> tuple[str, str | None]:
        dimension_by_track = {
            CareerTrack.BACKEND_SOFTWARE_ENGINEERING: "software",
            CareerTrack.SOFTWARE_ENGINEERING: "software",
            CareerTrack.QA_TESTING: "quality",
            CareerTrack.DATA_AUTOMATION: "data",
            CareerTrack.TECHNICAL_SUPPORT: "technical support",
            CareerTrack.CUSTOMER_SUPPORT: "customer support",
            CareerTrack.CUSTOMER_SERVICE: "customer service",
            CareerTrack.BIOMEDICAL_ENGINEERING: "biomedical",
            CareerTrack.LABORATORY_BIOTECH: "laboratory",
            CareerTrack.QUALITY_OPERATIONS: "quality",
            CareerTrack.LOGISTICS_OPERATIONS: "logistics",
            CareerTrack.ADMINISTRATIVE_OPERATIONS: "operations",
            CareerTrack.OPERATIONS: "operations",
            CareerTrack.GRADUATE_INTERNSHIP: "graduate development",
        }
        primary = dimension_by_track.get(
            tailoring_strategy.primary_track, "verified delivery"
        )
        secondary = next(
            (
                dimension_by_track[track]
                for track in tailoring_strategy.secondary_tracks
                if track in dimension_by_track and dimension_by_track[track] != primary
            ),
            None,
        )
        return primary, secondary

    @staticmethod
    def _cover_letter_narrative_plan(
        *,
        context: _CoverLetterEvidenceContext,
        tailoring_strategy: ResumeTailoringStrategy,
    ) -> _CoverLetterNarrativePlan:
        def normalized(values: tuple[str, ...]) -> set[str]:
            return {_Normalizer.normalize(value) for value in values if value}

        primary_dimension, secondary_dimension = (
            DocumentGenerator._cover_letter_dimension(tailoring_strategy)
        )
        direct = normalized(context.selected_direct_requirements)
        transferable = normalized(context.selected_transferable_requirements)
        adjacent = normalized(context.selected_adjacent_requirements)
        all_supported = direct | transferable | adjacent
        direct_relevance = {
            RelevanceCategory.required_relevant.value,
            RelevanceCategory.preferred_relevant.value,
            RelevanceCategory.strongly_relevant.value,
        }
        technical_vacancy = primary_dimension in {"software", "quality", "data"}

        def item_score(
            item: _CoverLetterEvidenceItem, source_position: int
        ) -> tuple[int, int, int, int, int, int, int, int]:
            capabilities = normalized(item.capabilities)
            direct_overlap = len(capabilities & direct)
            transferable_overlap = len(capabilities & transferable)
            adjacent_overlap = len(capabilities & adjacent)
            if direct_overlap or item.relevance in direct_relevance:
                tier = 3
            elif transferable_overlap or (
                item.relevance == RelevanceCategory.transferable.value
            ):
                tier = 2
            elif adjacent_overlap or item.relevance in {
                RelevanceCategory.moderately_relevant.value,
                RelevanceCategory.low_relevance.value,
            }:
                tier = 1
            else:
                tier = 0
            supported_overlap = len(capabilities & all_supported)
            quantitative = len(
                set(item.measurable_facts) & set(context.selected_quantitative_facts)
            )
            evidence_text = " ".join(
                [
                    *item.responsibilities,
                    *item.achievements,
                    *item.technologies,
                    *item.skills,
                ]
            ).lower()
            implementation_signal = int(
                technical_vacancy
                and any(
                    term in evidence_text
                    for term in (
                        "api",
                        "service",
                        "backend",
                        "database",
                        "persistence",
                        "ingestion",
                        "normalization",
                        "filtering",
                        "validation",
                        "orchestration",
                        "software",
                    )
                )
            )
            project_signal = int(technical_vacancy and item.source_type == "project")
            training_penalty = int(
                technical_vacancy
                and (item.employment_type or "").strip().lower() == "training"
            )
            return (
                tier,
                implementation_signal,
                project_signal,
                -training_penalty,
                direct_overlap + transferable_overlap + adjacent_overlap,
                supported_overlap,
                quantitative,
                -source_position,
            )

        evidence = [*context.selected_experiences, *context.selected_projects]
        ranked = sorted(
            enumerate(evidence),
            key=lambda pair: item_score(pair[1], pair[0]),
            reverse=True,
        )
        ranked_evidence = [item for _, item in ranked if item_score(item, 0)[0] > 0]
        strongest = ranked_evidence[0] if ranked_evidence else None
        supporting = ranked_evidence[1] if len(ranked_evidence) > 1 else None

        def item_capabilities(item: _CoverLetterEvidenceItem | None) -> tuple[str, ...]:
            return tuple(item.capabilities[:3]) if item is not None else ()

        primary_theme = item_capabilities(strongest)
        secondary_theme = item_capabilities(supporting)
        shared_bridge = (
            tuple(
                capability
                for capability in primary_theme
                if _Normalizer.normalize(capability)
                in {_Normalizer.normalize(item) for item in secondary_theme}
            )
            if supporting is not None
            else ()
        )
        bridge_theme = shared_bridge or tuple(context.bridge_capabilities[:1])
        quantitative_proof = tuple(
            fact
            for item in [strongest, supporting]
            if item is not None
            for fact in item.measurable_facts
            if fact in context.selected_quantitative_facts
        )
        strongest_achievement = (
            quantitative_proof[0]
            if quantitative_proof
            else (
                strongest.achievements[0]
                if strongest is not None and strongest.achievements
                else None
            )
        )
        requirements_to_address = tuple(
            dict.fromkeys(
                [
                    *context.selected_direct_requirements,
                    *context.selected_transferable_requirements,
                    *context.selected_adjacent_requirements,
                ]
            )
        )
        omitted_requirements = tuple(
            dict.fromkeys(
                [
                    *context.excluded_requirements,
                    *context.missing_requirements,
                    *context.unknown_requirements,
                ]
            )
        )
        grounding_status = (
            "grounded_direct"
            if strongest is not None and item_score(strongest, 0)[0] == 3
            else "grounded_transferable"
            if strongest is not None
            else "insufficient"
        )

        def interpretation(
            item: _CoverLetterEvidenceItem,
        ) -> _CoverLetterEvidenceInterpretation:
            evidence_lines = (
                *item.responsibilities,
                *item.achievements,
            )
            action = next(
                (
                    line
                    for line in evidence_lines
                    if any(
                        term in line.lower()
                        for term in (
                            "api",
                            "build",
                            "collect",
                            "design",
                            "implement",
                            "integrat",
                            "maintain",
                            "process",
                            "test",
                            "use",
                        )
                    )
                ),
                item.summary or item.display_name,
            ).rstrip(". ")
            result = next(
                (line for line in item.achievements if line != action),
                next(
                    (line for line in item.responsibilities if line != action),
                    "",
                ),
            ).rstrip(". ")
            evidence_text = " ".join(
                [
                    action,
                    *item.responsibilities,
                    *item.achievements,
                    *item.technologies,
                    *item.skills,
                ]
            ).lower()
            if primary_dimension in {"technical support", "customer support"}:
                capability = "structured troubleshooting and issue investigation"
            elif primary_dimension == "customer service":
                capability = "clear communication and practical problem solving"
            elif item.source_type == "project" and any(
                term in evidence_text
                for term in ("api", "service", "backend", "orchestration")
            ):
                capability = "building backend services and interfaces"
            elif item.source_type == "project" and any(
                term in evidence_text
                for term in ("ingestion", "normalization", "persistence", "validation")
            ):
                capability = "turning incoming information into validated, usable data"
            elif any(term in evidence_text for term in ("api", "service", "backend")):
                capability = "building backend services and interfaces"
            elif any(
                term in evidence_text for term in ("test", "validation", "verify")
            ):
                capability = "checking work systematically before delivery"
            elif any(term in evidence_text for term in ("data", "record", "sample")):
                capability = "organizing and interpreting structured information"
            elif any(
                term in evidence_text for term in ("research", "analysis", "report")
            ):
                capability = "planning work and interpreting measured results"
            else:
                capability = "turning defined work into a clear result"
            direct = item_score(item, 0)[0] == 3
            relevance_by_dimension = {
                "software": (
                    "That matters here because the role involves building "
                    "dependable software systems."
                ),
                "quality": (
                    "That matters here because careful verification helps "
                    "prevent defects."
                ),
                "data": (
                    "That matters here because reliable analysis depends on "
                    "structured, validated information."
                ),
                "technical support": (
                    "That matters here because structured investigation helps "
                    "resolve technical issues."
                ),
                "customer support": (
                    "That matters here because clear problem solving supports "
                    "a good customer experience."
                ),
                "customer service": (
                    "That matters here because clear communication supports a "
                    "good customer experience."
                ),
                "biomedical": (
                    "That matters here because the role depends on careful "
                    "technical work and evidence."
                ),
                "laboratory": (
                    "That matters here because careful handling and "
                    "documentation support reliable laboratory work."
                ),
                "operations": (
                    "That matters here because dependable processes support "
                    "accurate operations."
                ),
                "logistics": (
                    "That matters here because dependable coordination supports "
                    "consistent delivery."
                ),
                "graduate development": (
                    "That matters here because it shows a grounded way to "
                    "contribute while continuing to develop."
                ),
            }
            relevance = relevance_by_dimension.get(
                primary_dimension,
                "That offers a grounded connection to the work described for "
                "this vacancy.",
            )
            if not direct:
                relevance = relevance.replace(
                    "That matters", "This transferable experience matters"
                )
            return _CoverLetterEvidenceInterpretation(
                evidence_ids=item.evidence_ids,
                source_type=item.source_type,
                candidate_action=action[:1].lower() + action[1:],
                concrete_result=result[:1].lower() + result[1:] if result else "",
                demonstrated_capability=capability,
                vacancy_relevance=relevance,
                direct_or_transferable="direct" if direct else "transferable",
            )

        evidence_interpretations = tuple(
            interpretation(item) for item in [strongest, supporting] if item is not None
        )
        return _CoverLetterNarrativePlan(
            primary_dimension=primary_dimension,
            secondary_dimension=secondary_dimension,
            strongest_evidence=strongest,
            supporting_evidence=supporting,
            strongest_achievement=strongest_achievement,
            bridge_capability=bridge_theme[0] if bridge_theme else None,
            omitted_requirements=omitted_requirements,
            primary_theme=primary_theme,
            secondary_theme=secondary_theme,
            bridge_theme=bridge_theme,
            relevant_experiences=tuple(
                item for item in ranked_evidence if item.source_type == "experience"
            ),
            relevant_projects=tuple(
                item for item in ranked_evidence if item.source_type == "project"
            ),
            quantitative_proof=quantitative_proof,
            company_connection=context.company_facts[:1],
            requirements_to_address=requirements_to_address,
            evidence_to_avoid=omitted_requirements,
            narrative_order=(
                "opening_positioning",
                "strongest_evidence",
                "supporting_evidence",
                "quantitative_proof",
                "company_connection",
            ),
            grounding_status=grounding_status,
            evidence_interpretations=evidence_interpretations,
        )

    @staticmethod
    def _cover_letter_paragraphs(
        *,
        context: _CoverLetterEvidenceContext,
        plan: _CoverLetterNarrativePlan,
    ) -> tuple[list[CoverLetterParagraphContent], CoverLetterParagraphContent | None]:
        def evidence_ids(item: _CoverLetterEvidenceItem | None) -> list[str]:
            return list(item.evidence_ids) if item is not None else []

        strongest = plan.strongest_evidence
        supporting = plan.supporting_evidence

        def source_phrase(item: _CoverLetterEvidenceItem) -> str:
            if item.source_type == "project":
                return f"the {item.display_name} project"
            return f"my work as {item.display_name.split(' at ', 1)[0]}"

        def sentence_source(item: _CoverLetterEvidenceItem) -> str:
            phrase = source_phrase(item)
            return phrase[:1].upper() + phrase[1:]

        interpretations = {
            interpretation.evidence_ids: interpretation
            for interpretation in plan.evidence_interpretations
        }

        def interpreted_text(item: _CoverLetterEvidenceItem | None) -> str:
            if item is None:
                return "The available experience supports a focused contribution."
            interpretation = interpretations.get(item.evidence_ids)
            if interpretation is None:
                return f"{sentence_source(item)} provides relevant evidence."
            method_preferences = (
                ("FastAPI", "PostgreSQL", "SQLModel", "Pydantic", "pytest")
                if item.source_type == "project"
                else (
                    "REST APIs",
                    "Database design",
                    "Testing and debugging",
                    "GitHub",
                )
            )
            available_details = {
                detail.lower(): detail for detail in (*item.technologies, *item.skills)
            }
            methods = [
                available_details[detail.lower()]
                for detail in method_preferences
                if detail.lower() in available_details
            ][:2]
            method_clause = (
                f" using {', '.join(methods[:-1])} and {methods[-1]}"
                if len(methods) > 1
                else f" using {methods[0]}"
                if methods
                else ""
            )
            result = interpretation.concrete_result
            if result.lower().startswith("built "):
                remainder = result[6:]
                result = (
                    remainder
                    if remainder.startswith(("a ", "an ", "the "))
                    else f"a {remainder}"
                )
                result_clause = f" This produced {result}."
            elif result.lower().startswith(("achieved ", "produced ", "presented ")):
                result_clause = f" I {result}."
            else:
                result_clause = f" The outcome was {result}." if result else ""
            ownership = (
                "I implemented"
                if item.source_type == "project"
                and interpretation.candidate_action.startswith("implemented")
                else "I built"
                if item.source_type == "project"
                else "During my software engineering training, I"
            )
            action = interpretation.candidate_action
            if item.source_type == "project":
                ownership = f"In the {item.display_name} project I"
            else:
                action = action.removeprefix("integrated ")
            relevance_clause = (
                (
                    "This gives me a practical basis for contributing to the role."
                    if plan.primary_dimension in {"software", "data", "quality"}
                    else "This gives me a concrete basis for contributing to the role."
                )
                if item.source_type == "project"
                else "Those projects demonstrate complementary API, database, "
                "and integration practice, providing a concrete basis for "
                "contributing to the role."
            )
            return (
                f"{ownership} {action}{method_clause}.{result_clause} "
                f"It shows {interpretation.demonstrated_capability}. "
                f"{relevance_clause}"
            )

        source = (
            sentence_source(strongest) if strongest is not None else "My experience"
        )
        identity = " and ".join(context.candidate_identity[:1])
        challenge_text = context.vacancy_challenge.rstrip(". ")
        challenge_lower = (
            challenge_text[:1].lower() + challenge_text[1:]
            if challenge_text
            else "contributing carefully to the work described in this vacancy"
        )
        for prefix, replacement in (
            ("build ", "building "),
            ("develop ", "developing "),
            ("automate ", "automating "),
            ("integrate ", "integrating "),
            ("design ", "designing "),
        ):
            if challenge_lower.startswith(prefix):
                challenge_lower = replacement + challenge_lower[len(prefix) :]
                break
        if plan.primary_dimension == "software" and identity:
            opening = (
                f"With {identity} and software project work, I am drawn to the "
                f"{context.job_title} role because it involves {challenge_lower} "
                "and dependable, evidence-grounded implementation."
            )
        else:
            hook_theme = (
                plan.primary_theme[0] if plan.primary_theme else plan.primary_dimension
            )
            opening = (
                f"{source} connects with the {context.job_title} "
                f"role through {hook_theme}."
            )
        challenge = challenge_lower
        challenge = (
            f"The {context.job_title} role calls for {challenge} as a central "
            "engineering challenge."
        )
        strongest_text = interpreted_text(strongest)
        supporting_text = interpreted_text(supporting)
        paragraphs = [
            CoverLetterParagraphContent(
                text=opening,
                evidence_ids=evidence_ids(strongest),
            ),
            CoverLetterParagraphContent(
                text=challenge,
                evidence_ids=list(context.evidence_ids),
            ),
            CoverLetterParagraphContent(
                text=strongest_text,
                evidence_ids=evidence_ids(strongest),
            ),
        ]
        company_paragraph = None
        if plan.company_connection:
            company_text = (
                f"{supporting_text} {context.company_name} is described as "
                f"{plan.company_connection[0]}. That verified context connects "
                "with the vacancy's stated responsibilities."
            )
            company_paragraph = CoverLetterParagraphContent(
                text=company_text,
                evidence_ids=list(context.evidence_ids),
                source_references=list(context.company_sources),
            )
        else:
            paragraphs.append(
                CoverLetterParagraphContent(
                    text=supporting_text,
                    evidence_ids=evidence_ids(supporting) or list(context.evidence_ids),
                )
            )
        paragraphs = [
            paragraph.model_copy(
                update={
                    "text": DocumentGenerator._normalize_cover_letter_prose(
                        paragraph.text
                    )
                }
            )
            for paragraph in paragraphs
        ]
        if company_paragraph is not None:
            company_paragraph = company_paragraph.model_copy(
                update={
                    "text": DocumentGenerator._normalize_cover_letter_prose(
                        company_paragraph.text
                    )
                }
            )
        return paragraphs, company_paragraph

    @staticmethod
    def _validate_cover_letter_prose(
        *,
        prose: str,
        context: _CoverLetterEvidenceContext,
        narrative_plan: _CoverLetterNarrativePlan,
    ) -> _CoverLetterValidationResult:
        """Validate prose without expanding the approved evidence boundary."""
        lowered = prose.lower()
        claim_text = lowered.replace(context.job_title.lower(), "")
        issues: list[_CoverLetterClaimIssue] = []
        if any(character in prose for character in DocumentGenerator._VISIBLE_DASHES):
            issues.append(
                _CoverLetterClaimIssue(
                    claim="visible dash punctuation",
                    category="formatting",
                    severity="error",
                    reason=(
                        "Candidate facing prose must not contain hyphen or dash "
                        "punctuation."
                    ),
                    expected_evidence_ids=context.evidence_ids,
                )
            )
        requirement_labels = [
            _Normalizer.normalize(requirement)
            for requirement in context.requirements
            if requirement.strip()
        ]
        for sentence in re.split(r"[.!?\n]", lowered):
            matched_labels = [
                label for label in requirement_labels if label and label in sentence
            ]
            if len(matched_labels) >= 2 and (
                re.search(r",\s*", sentence)
                or re.search(
                    r"\b(?:calls for|needs|focus(?:es)? on|connected to)\b",
                    sentence,
                )
            ):
                issues.append(
                    _CoverLetterClaimIssue(
                        claim=sentence.strip(),
                        category="metadata_serialization",
                        severity="error",
                        reason=(
                            "Candidate facing prose serializes multiple vacancy "
                            "requirement labels instead of expressing the need "
                            "naturally."
                        ),
                        expected_evidence_ids=context.evidence_ids,
                    )
                )
                break
        internal_reasoning_patterns = (
            r"\bdocumented\s+(?:work|experience)\b",
            r"\brecord\s+also\s+reports\b",
            r"\breliable\s+execution\s+of\b",
            r"\bassigning\s+an\s+unsupported\b",
            r"\bunsupported\s+role\s+identity\b",
        )
        internal_match = next(
            (
                re.search(pattern, lowered)
                for pattern in internal_reasoning_patterns
                if re.search(pattern, lowered)
            ),
            None,
        )
        if internal_match is not None:
            issues.append(
                _CoverLetterClaimIssue(
                    claim=internal_match.group(0),
                    category="internal_reasoning",
                    severity="error",
                    reason=(
                        "Candidate facing prose contains internal narrative "
                        "reasoning language."
                    ),
                    expected_evidence_ids=context.evidence_ids,
                )
            )
        approved_evidence = [
            *context.selected_skills,
            *context.selected_experiences,
            *context.selected_projects,
        ]
        approved_ids = tuple(context.evidence_ids)
        approved_text = " ".join(
            value.lower()
            for item in approved_evidence
            for value in [
                item.display_name,
                *item.capabilities,
                *item.responsibilities,
                *item.achievements,
                *item.measurable_facts,
                *item.technologies,
                *item.skills,
            ]
        )

        def normalize_number(value: str) -> str:
            normalized = value.replace(" ", "").lower()
            if normalized.endswith("fold") and not normalized.endswith("-fold"):
                normalized = normalized[:-4] + "-fold"
            return normalized

        approved_numbers = {
            normalize_number(token)
            for token in re.findall(
                r"\b\d+(?:\.\d+)?\s*(?:[%+]|-?\s*fold)?", approved_text
            )
        }
        prose_numbers = re.findall(r"\b\d+(?:\.\d+)?\s*(?:[%+]|-?\s*fold)?", lowered)
        for number in prose_numbers:
            normalized = normalize_number(number)
            if normalized not in approved_numbers:
                issues.append(
                    _CoverLetterClaimIssue(
                        claim=number,
                        category="quantitative",
                        severity="error",
                        reason="Numeric claim is absent from approved evidence.",
                        expected_evidence_ids=approved_ids,
                    )
                )

        known_technology_terms = {
            "kubernetes",
            "docker",
            "tensorflow",
            "pytorch",
            "salesforce",
            "aws",
            "azure",
            "gcp",
            "java",
            "ruby",
            "golang",
        }
        for technology in known_technology_terms:
            if technology in lowered and technology not in approved_text:
                issues.append(
                    _CoverLetterClaimIssue(
                        claim=technology,
                        category="technology",
                        severity="error",
                        reason="Technology is not present in approved evidence.",
                        expected_evidence_ids=approved_ids,
                    )
                )

        known_scientific_terms = {
            "pcr",
            "sem",
            "ftir",
            "atr-ftir",
            "biomaterials",
            "molecular biology",
            "agarose gel electrophoresis",
            "electrospinning",
            "biomineralization",
        }
        for term in known_scientific_terms:
            if term in lowered and term not in approved_text:
                issues.append(
                    _CoverLetterClaimIssue(
                        claim=term,
                        category="scientific",
                        severity="error",
                        reason="Scientific claim is not present in approved evidence.",
                        expected_evidence_ids=approved_ids,
                    )
                )

        approved_organizations = {
            context.company_name.lower(),
            *(
                item.display_name.lower()
                for item in [
                    *context.selected_experiences,
                    *context.selected_projects,
                ]
            ),
        }
        for match in re.finditer(
            r"\b(?:worked|employed|training|role|position)\s+(?:at|for)\s+"
            r"([A-Z][A-Za-z0-9&-]*(?:\s+[A-Z][A-Za-z0-9&-]*)*)",
            prose,
        ):
            organization = match.group(1).strip(" .,;").lower()
            if not any(
                organization == allowed
                or organization in allowed
                or allowed in organization
                for allowed in approved_organizations
            ):
                issues.append(
                    _CoverLetterClaimIssue(
                        claim=match.group(0),
                        category="organization",
                        severity="error",
                        reason="Organization is absent from approved evidence.",
                        expected_evidence_ids=approved_ids,
                    )
                )

        for requirement in [
            *context.missing_requirements,
            *context.unknown_requirements,
        ]:
            if requirement.lower() in claim_text:
                issues.append(
                    _CoverLetterClaimIssue(
                        claim=requirement,
                        category="missing_requirement",
                        severity="error",
                        reason="Missing or unknown requirement was claimed.",
                    )
                )

        project_names = {
            item.display_name.lower() for item in context.selected_projects
        }
        for project_name in project_names:
            if project_name in lowered and re.search(
                rf"(?:worked|employed|role|position)\b.{{0,40}}\bat\s+"
                rf"{re.escape(project_name)}"
                rf"|\bat\s+{re.escape(project_name)}\b.{{0,40}}\bworked\b",
                lowered,
            ):
                project = next(
                    item
                    for item in context.selected_projects
                    if item.display_name.lower() == project_name
                )
                issues.append(
                    _CoverLetterClaimIssue(
                        claim=project_name,
                        category="project_employment",
                        severity="error",
                        reason="Project evidence was converted into employment.",
                        expected_evidence_ids=project.evidence_ids,
                        source_type=project.source_type,
                        source_id=project.source_id,
                    )
                )

        if "alx" in lowered and re.search(
            r"(?:professional role|previous role|worked at|employed at|position at)",
            lowered,
        ):
            alx = next(
                (
                    item
                    for item in context.selected_experiences
                    if "alx" in item.display_name.lower()
                ),
                None,
            )
            issues.append(
                _CoverLetterClaimIssue(
                    claim="ALX",
                    category="training_employment",
                    severity="error",
                    reason="Training evidence was converted into employment.",
                    expected_evidence_ids=alx.evidence_ids if alx else approved_ids,
                    source_type=alx.source_type if alx else None,
                    source_id=alx.source_id if alx else None,
                )
            )

        direct_support = any(
            "support" in item.display_name.lower() or "support" in item.skills
            for item in context.selected_experiences
        )
        if (
            re.search(
                r"(?:previous|prior)\s+(?:customer[- ]support|customer service)\s+role",
                lowered,
            )
            and not direct_support
        ):
            issues.append(
                _CoverLetterClaimIssue(
                    claim="customer-support role",
                    category="customer_support",
                    severity="error",
                    reason=(
                        "Transferable evidence was converted into customer employment."
                    ),
                    expected_evidence_ids=approved_ids,
                )
            )

        if not context.company_facts and re.search(
            r"(?:your\s+company(?:\s+is)?|the\s+company(?:'s|s))\s+"
            r"(?:known\s+for\s+|culture|values|customers|strategy|innovation)",
            lowered,
        ):
            issues.append(
                _CoverLetterClaimIssue(
                    claim="company context",
                    category="company",
                    severity="error",
                    reason="Company claim has no verified company fact.",
                )
            )

        escalation_terms = {
            "independently designed",
            "independently executed",
            "led production",
            "owned production",
            "senior expert",
            "extensive experience",
            "managed a team",
            "independently",
            "owned",
            "led",
            "managed",
            "production",
            "senior",
            "expert",
        }
        for phrase in escalation_terms:
            if phrase in claim_text and phrase not in approved_text:
                issues.append(
                    _CoverLetterClaimIssue(
                        claim=phrase,
                        category="claim_escalation",
                        severity="warning",
                        reason="Wording may materially exceed approved evidence.",
                        expected_evidence_ids=approved_ids,
                    )
                )

        title_escalation = re.search(
            r"\bas a (?:senior |expert )?(?:laboratory technician|"
            r"molecular biologist|biomedical engineer)\b",
            lowered,
        )
        if title_escalation and title_escalation.group(0) not in approved_text:
            issues.append(
                _CoverLetterClaimIssue(
                    claim=title_escalation.group(0),
                    category="title",
                    severity="error",
                    reason="Generated title is not an approved experience title.",
                    expected_evidence_ids=approved_ids,
                )
            )

        if issues:
            disposition = (
                _CoverLetterValidationDisposition.HARD_UNSAFE
                if any(issue.severity == "error" for issue in issues)
                else _CoverLetterValidationDisposition.RETRYABLE_UNSAFE
            )
            return _CoverLetterValidationResult(disposition, tuple(issues))
        return _CoverLetterValidationResult(_CoverLetterValidationDisposition.SAFE)

    @staticmethod
    def _semantic_risk_present(prose: str) -> bool:
        risk_patterns = (
            r"\bindependently\b",
            r"\b(?:led|owned|managed)\b",
            r"\b(?:production|enterprise|senior|expert|extensive)\b",
            r"\bprevious customer[- ]support role\b",
            r"\b(?:at|for)\s+ai career agent\b",
            r"\bprofessional role at alx\b",
            r"\blaboratory technician\b",
        )
        return any(
            re.search(pattern, prose, re.IGNORECASE) for pattern in risk_patterns
        )

    @staticmethod
    def _semantic_claim_audit(
        *,
        provider: AIProvider,
        prose: str,
        context: _CoverLetterEvidenceContext,
        narrative_plan: _CoverLetterNarrativePlan,
        deterministic_result: _CoverLetterValidationResult,
    ) -> _CoverLetterValidationResult:
        evidence = [
            asdict(item)
            for item in [
                *context.selected_skills,
                *context.selected_experiences,
                *context.selected_projects,
            ]
        ]
        deterministic_issues = json.dumps(
            [asdict(issue) for issue in deterministic_result.issues],
            ensure_ascii=True,
        )
        prompt = (
            "Audit the generated cover-letter prose for factual faithfulness. "
            "Return only the structured audit schema. Do not rewrite prose, "
            "select evidence, or add facts. Judge only against the supplied "
            "evidence and plan. Flag action-strength, ownership, employment-type, "
            "project/employment, training/employment, research-role, direct/"
            "transferable, seniority, production, and company-fact escalation.\n\n"
            f"Generated prose:\n{prose}\n\n"
            f"Evidence JSON: {json.dumps(evidence, ensure_ascii=True)}\n"
            f"Narrative plan: {asdict(narrative_plan)}\n"
            f"Deterministic issues: {deterministic_issues}"
        )
        request = AIRequest(
            prompt=prompt,
            system_instruction=(
                "You are a claim-to-evidence auditor only. Never rewrite prose "
                "and never search for alternative evidence."
            ),
            temperature=0.0,
            max_tokens=1000,
        )
        try:
            response = provider.generate_structured_output(request, _SemanticClaimAudit)
            if hasattr(response, "__await__"):
                response = asyncio.run(response)
            if not isinstance(response, _SemanticClaimAudit):
                return _CoverLetterValidationResult(
                    _CoverLetterValidationDisposition.HARD_UNSAFE,
                    (
                        _CoverLetterClaimIssue(
                            claim=prose,
                            category="semantic_audit",
                            severity="error",
                            reason="Semantic audit returned an invalid result.",
                            expected_evidence_ids=context.evidence_ids,
                        ),
                    ),
                )
            issues = tuple(
                _CoverLetterClaimIssue(
                    claim=issue.claim,
                    category=issue.category,
                    severity=issue.severity,
                    reason=issue.reason,
                    expected_evidence_ids=tuple(issue.expected_evidence_ids),
                    source_type=issue.source_type,
                    source_id=issue.source_id,
                )
                for issue in response.issues
            )
            return _CoverLetterValidationResult(response.disposition, issues)
        except Exception:
            return _CoverLetterValidationResult(
                _CoverLetterValidationDisposition.HARD_UNSAFE,
                (
                    _CoverLetterClaimIssue(
                        claim=prose,
                        category="semantic_audit",
                        severity="error",
                        reason="Semantic audit failed closed.",
                        expected_evidence_ids=context.evidence_ids,
                    ),
                ),
            )

    @staticmethod
    def _provider_cover_letter_draft(
        *,
        provider: AIProvider,
        context: _CoverLetterEvidenceContext,
        narrative_plan: _CoverLetterNarrativePlan,
    ) -> _ProviderCoverLetterDraft | None:
        evidence = [
            asdict(item)
            for item in [
                *context.selected_skills,
                *context.selected_experiences,
                *context.selected_projects,
            ]
        ]
        primary_theme = ", ".join(narrative_plan.primary_theme)
        if not primary_theme:
            primary_theme = narrative_plan.primary_dimension
        secondary_theme = ", ".join(narrative_plan.secondary_theme) or "None"
        bridge_theme = ", ".join(narrative_plan.bridge_theme) or "None"
        requirements_to_address = (
            ", ".join(narrative_plan.requirements_to_address) or "None"
        )
        quantitative_proof = ", ".join(narrative_plan.quantitative_proof) or "None"
        evidence_interpretations = json.dumps(
            [asdict(item) for item in narrative_plan.evidence_interpretations],
            ensure_ascii=True,
        )
        prompt = (
            "Compose 2 to 4 concise cover-letter body paragraphs. Return only "
            "JSON matching the requested schema. Use only the supplied evidence. "
            "Do not claim unsupported direct experience, technologies, metrics, "
            "customers, company facts, seniority, or years of experience. "
            "Distinguish transferable evidence from direct evidence. Keep the "
            "body between 150 and 350 words.\n\n"
            f"Vacancy: {context.job_title} at {context.company_name}\n"
            f"Requirements: {', '.join(context.requirements) or 'None'}\n"
            f"Responsibilities: {', '.join(context.responsibilities) or 'None'}\n"
            f"Primary theme: {primary_theme}\n"
            f"Secondary theme: {secondary_theme}\n"
            f"Bridge theme: {bridge_theme}\n"
            f"Narrative order: {', '.join(narrative_plan.narrative_order)}\n"
            f"Grounding status: {narrative_plan.grounding_status}\n"
            f"Requirements to address: {requirements_to_address}\n"
            f"Quantitative proof: {quantitative_proof}\n"
            f"Evidence interpretations: {evidence_interpretations}\n"
            f"Evidence JSON: {json.dumps(evidence, ensure_ascii=True)}\n"
            f"Verified company facts: {', '.join(context.company_facts) or 'None'}\n"
            f"Requirements and evidence to omit: "
            f"{', '.join(narrative_plan.evidence_to_avoid) or 'None'}"
        )
        for attempt in range(2):
            retry_instruction = (
                "\nA previous draft failed grounding checks. Remove the unsupported "
                "claim and return a corrected draft using exactly the same evidence."
                if attempt
                else ""
            )
            request = AIRequest(
                prompt=prompt + retry_instruction,
                system_instruction=(
                    "You are a constrained professional-writing component. Return "
                    "only the requested structured output and never invent facts."
                ),
                temperature=0.0,
                max_tokens=1600,
            )
            try:
                response = provider.generate_structured_output(
                    request, _ProviderCoverLetterDraft
                )
                if hasattr(response, "__await__"):
                    response = asyncio.run(response)
                if not isinstance(response, _ProviderCoverLetterDraft):
                    continue
                normalized_paragraphs = [
                    DocumentGenerator._normalize_cover_letter_prose(paragraph)
                    for paragraph in response.paragraphs
                ]
                validation = DocumentGenerator._validate_cover_letter_prose(
                    prose=" ".join(normalized_paragraphs),
                    context=context,
                    narrative_plan=narrative_plan,
                )
                if validation.passed and not DocumentGenerator._semantic_risk_present(
                    " ".join(response.paragraphs)
                ):
                    return _ProviderCoverLetterDraft(paragraphs=normalized_paragraphs)
                if (
                    validation.disposition
                    == _CoverLetterValidationDisposition.HARD_UNSAFE
                ):
                    continue
                semantic_validation = DocumentGenerator._semantic_claim_audit(
                    provider=provider,
                    prose=" ".join(response.paragraphs),
                    context=context,
                    narrative_plan=narrative_plan,
                    deterministic_result=validation,
                )
                if semantic_validation.passed:
                    return _ProviderCoverLetterDraft(
                        paragraphs=[
                            DocumentGenerator._normalize_cover_letter_prose(paragraph)
                            for paragraph in response.paragraphs
                        ]
                    )
            except Exception:
                continue
        return None

    @staticmethod
    def _provider_draft_is_safe(
        draft: _ProviderCoverLetterDraft,
        context: _CoverLetterEvidenceContext,
    ) -> bool:
        validation = DocumentGenerator._validate_cover_letter_prose(
            prose=" ".join(draft.paragraphs),
            context=context,
            narrative_plan=_CoverLetterNarrativePlan(
                primary_dimension=context.primary_evidence_dimension,
                secondary_dimension=context.secondary_evidence_dimension,
                strongest_evidence=None,
                supporting_evidence=None,
                strongest_achievement=None,
                bridge_capability=None,
                omitted_requirements=context.excluded_claims,
            ),
        )
        if not validation.passed:
            return False
        text = " ".join(draft.paragraphs).strip()
        lowered = text.lower()
        forbidden_phrases = {
            "candidate profile",
            "evidence id",
            "matched requirement",
            "according to the match",
            "proven track record",
            "extensive experience",
            "years of experience",
        }
        if any(phrase in lowered for phrase in forbidden_phrases):
            return False
        excluded = [
            *context.missing_requirements,
            *context.unknown_requirements,
        ]
        if any(item.lower() in lowered for item in excluded if item.strip()):
            return False
        allowed_anchors = {
            item.lower()
            for item in [
                context.job_title,
                *context.requirements,
                *context.technologies,
                *context.responsibilities,
                *context.company_facts,
                *[
                    capability
                    for item in [
                        *context.selected_experiences,
                        *context.selected_projects,
                    ]
                    for capability in item.capabilities
                ],
                *[skill.display_name for skill in context.selected_skills],
            ]
            if item and item.strip()
        }
        return all(
            any(anchor in paragraph.lower() for anchor in allowed_anchors)
            for paragraph in draft.paragraphs
        )

    @staticmethod
    def _build_company_connection_paragraph(
        *,
        job_snapshot: JobSnapshot,
        master_profile: MasterCandidateProfile,
        tailoring_strategy: ResumeTailoringStrategy,
        company_research: CompanyResearch | None,
    ) -> CoverLetterParagraphContent | None:
        if not DocumentGenerator._has_verified_company_fact(company_research):
            return None

        selection = select_candidate_evidence(
            job_snapshot,
            master_profile,
            tailoring_strategy,
        )
        evidence_ids = list(
            dict.fromkeys(
                [
                    evidence_id
                    for item in selection.selected_skills
                    + selection.selected_experiences
                    + selection.selected_projects
                    + selection.selected_education
                    for evidence_id in item.evidence_ids
                ]
            )
        )
        if not evidence_ids:
            return None

        company_name = company_research.company_name.strip()
        mission = (company_research.mission or "").strip()
        tech = [
            item.strip()
            for item in company_research.relevant_technology
            if item and item.strip()
        ]
        products = [
            item.strip()
            for item in company_research.products_services
            if item and item.strip()
        ]
        description = (company_research.description or "").strip()

        skill_names = [item.skill for item in selection.selected_skills][:3]
        skill_text = (
            ", ".join(skill_names) if skill_names else "practical technical delivery"
        )
        candidate_line = (
            "My experience with "
            f"{skill_text} supports work on reliable technical delivery in a "
            "role like this."
            if skill_names
            else (
                "My experience in practical technical delivery supports work in "
                "this role."
            )
        )

        if mission:
            text = (
                f"The work at {company_name} on {mission.lower()} aligns with my "
                f"background in {skill_text}. {candidate_line}"
            )
        elif tech:
            matching_tech = [
                item
                for item in tech
                if any(item.lower() in skill.lower() for skill in skill_names)
            ]
            if matching_tech:
                text = (
                    f"The company’s work with {matching_tech[0]} is consistent "
                    f"with my experience in {skill_text}. {candidate_line}"
                )
            else:
                text = (
                    "The company’s technical context is consistent with my "
                    f"experience in {skill_text}. {candidate_line}"
                )
        elif products:
            text = (
                f"The company’s work in {products[0].lower()} aligns with my "
                f"experience in {skill_text}. {candidate_line}"
            )
        elif description:
            text = (
                f"The work described at {company_name} around {description.lower()} "
                f"aligns with my background in {skill_text}. {candidate_line}"
            )
        else:
            return None

        return CoverLetterParagraphContent(
            text=text,
            evidence_ids=evidence_ids,
            source_references=company_research.research_sources or [company_name],
        )

    def _build_cover_letter_document_content(
        self,
        *,
        job_snapshot: JobSnapshot,
        master_profile: MasterCandidateProfile,
        tailoring_strategy: ResumeTailoringStrategy,
        document_plan: DocumentGenerationPlan,
        company_research: CompanyResearch | None,
        provider: AIProvider | None = None,
    ) -> CoverLetterDocumentContent:
        company_name = (
            company_research.company_name
            if company_research and company_research.company_name
            else job_snapshot.company
        )
        recipient_name = (
            company_research.company_name
            if company_research and company_research.company_name
            else None
        )
        context = self._cover_letter_evidence_context(
            job_snapshot=job_snapshot,
            master_profile=master_profile,
            tailoring_strategy=tailoring_strategy,
            company_research=company_research,
        )
        narrative_plan = self._cover_letter_narrative_plan(
            context=context,
            tailoring_strategy=tailoring_strategy,
        )
        paragraphs, company_connection = self._cover_letter_paragraphs(
            context=context,
            plan=narrative_plan,
        )
        fallback_paragraphs = list(paragraphs)

        def final_prose(
            body: list[CoverLetterParagraphContent],
        ) -> str:
            return " ".join(
                [
                    *(paragraph.text for paragraph in body),
                    *(
                        [company_connection.text]
                        if company_connection is not None
                        else []
                    ),
                ]
            )

        fallback_text = final_prose(fallback_paragraphs)
        fallback_validation = self._validate_cover_letter_prose(
            prose=fallback_text,
            context=context,
            narrative_plan=narrative_plan,
        )
        if not fallback_validation.passed:
            raise ValueError(
                "Deterministic cover-letter fallback failed claim validation."
            )
        if provider is not None and provider.is_configured():
            provider_draft = self._provider_cover_letter_draft(
                provider=provider,
                context=context,
                narrative_plan=narrative_plan,
            )
            if provider_draft is not None:
                all_evidence_ids = list(
                    dict.fromkeys(
                        evidence_id
                        for item in [
                            *context.selected_skills,
                            *context.selected_experiences,
                            *context.selected_projects,
                        ]
                        for evidence_id in item.evidence_ids
                    )
                )
                paragraphs = [
                    CoverLetterParagraphContent(
                        text=text,
                        evidence_ids=all_evidence_ids,
                    )
                    for text in provider_draft.paragraphs
                ]
                final_validation = self._validate_cover_letter_prose(
                    prose=final_prose(paragraphs),
                    context=context,
                    narrative_plan=narrative_plan,
                )
                if not final_validation.passed:
                    paragraphs = fallback_paragraphs
        opening_paragraph = paragraphs[0]
        value_paragraphs = paragraphs[1:]
        closing_evidence_ids = list(
            dict.fromkeys(
                evidence_id
                for item in [
                    narrative_plan.strongest_evidence,
                    narrative_plan.supporting_evidence,
                ]
                if item is not None
                for evidence_id in item.evidence_ids
            )
        )
        closing_capability = (
            narrative_plan.evidence_interpretations[0].demonstrated_capability
            if narrative_plan.evidence_interpretations
            else "contribute to the role"
        )
        combined_capabilities = ", ".join(
            dict.fromkeys(
                interpretation.demonstrated_capability
                for interpretation in narrative_plan.evidence_interpretations
            )
        )
        closing_paragraph = CoverLetterParagraphContent(
            text=(
                f"I would welcome the opportunity to discuss how my experience "
                f"{combined_capabilities or closing_capability} could contribute "
                "to the work described for "
                f"the {job_snapshot.job_title} "
                "team. "
                "Thank you for your time and consideration."
            ),
            evidence_ids=closing_evidence_ids,
        )
        visible_prose = " ".join(
            paragraph.text
            for paragraph in [
                opening_paragraph,
                *value_paragraphs,
                *([company_connection] if company_connection is not None else []),
                closing_paragraph,
            ]
        )
        if any(character in visible_prose for character in self._VISIBLE_DASHES):
            normalized_paragraphs = [
                paragraph.model_copy(
                    update={"text": self._normalize_cover_letter_prose(paragraph.text)}
                )
                for paragraph in [
                    opening_paragraph,
                    *value_paragraphs,
                ]
            ]
            opening_paragraph = normalized_paragraphs[0]
            value_paragraphs = normalized_paragraphs[1:]
            if company_connection is not None:
                company_connection = company_connection.model_copy(
                    update={
                        "text": self._normalize_cover_letter_prose(
                            company_connection.text
                        )
                    }
                )
            closing_paragraph = closing_paragraph.model_copy(
                update={
                    "text": self._normalize_cover_letter_prose(closing_paragraph.text)
                }
            )
            visible_prose = self._normalize_cover_letter_prose(visible_prose)
        if any(character in visible_prose for character in self._VISIBLE_DASHES):
            raise ValueError(
                "Candidate facing cover letter prose contains an ASCII hyphen."
            )
        return CoverLetterDocumentContent(
            header=ResumeHeaderContent(
                candidate_name=master_profile.contact.full_name,
                target_title=job_snapshot.job_title,
                email=master_profile.contact.email,
                phone=master_profile.contact.phone,
                location=master_profile.contact.city,
                linkedin_url=master_profile.contact.linkedin_url,
                github_url=master_profile.contact.github_url,
            ),
            date=datetime.now(timezone.utc).strftime("%d %B %Y"),
            company=company_name,
            recipient=CoverLetterRecipientContent(
                name=recipient_name,
                role=None,
                company=company_name,
            ),
            job_title=job_snapshot.job_title,
            salutation="Dear Hiring Manager,",
            opening_paragraph=opening_paragraph,
            value_paragraphs=value_paragraphs,
            company_connection_paragraph=company_connection,
            closing_paragraph=closing_paragraph,
            signature=master_profile.contact.full_name,
        )

    @staticmethod
    def _build_role_relevance_paragraphs(
        *,
        job_snapshot: JobSnapshot,
        selection: object,
    ) -> tuple[str, str, str, list[str]] | None:
        requirement_items = [
            *job_snapshot.requirements.required_skills,
            *job_snapshot.requirements.preferred_skills,
            *job_snapshot.requirements.observed_skills,
            *job_snapshot.requirements.required_qualifications,
            *job_snapshot.requirements.preferred_qualifications,
            *job_snapshot.requirements.observed_qualifications,
            *job_snapshot.requirements.responsibilities,
            *job_snapshot.requirements.technologies,
            *job_snapshot.requirements.experience_requirements,
        ]
        responsibility_text = " ".join(
            item.name + " " + (item.details or "")
            for item in job_snapshot.requirements.responsibilities
        ).lower()
        support_evidence_text = " ".join(
            [
                job_snapshot.job_title,
                *(item.name for item in requirement_items),
                *(item.details or "" for item in requirement_items),
                *(item.skill for item in getattr(selection, "selected_skills", [])),
            ]
        ).lower()
        support_evidence = (
            "technical support" in support_evidence_text
            or "customer support" in support_evidence_text
            or "support specialist" in support_evidence_text
            or "support engineer" in support_evidence_text
            or "troubleshoot" in support_evidence_text
            or "incident management" in support_evidence_text
            or "service desk" in support_evidence_text
            or "help desk" in support_evidence_text
            or bool(
                re.search(
                    r"\b(?:support|assist|resolve|handle)\b.{0,50}"
                    r"\b(?:users|customers|issues|incidents|tickets)\b",
                    responsibility_text,
                )
            )
        )
        if not support_evidence:
            return None

        evidence_ids = list(
            dict.fromkeys(
                evidence_id
                for item in (
                    getattr(selection, "selected_skills", [])
                    + getattr(selection, "selected_experiences", [])
                    + getattr(selection, "selected_projects", [])
                    + getattr(selection, "selected_education", [])
                )
                for evidence_id in item.evidence_ids
            )
        )
        skill_names = [
            item.skill
            for item in getattr(selection, "selected_skills", [])
            if item.skill.lower() not in {"customer support", "customer service"}
        ][:5]
        skill_text = ", ".join(skill_names) or "technical problem solving"
        return (
            (
                f"I am writing to apply for the {job_snapshot.job_title} role. "
                "My software engineering project experience has developed "
                "structured problem-solving habits relevant to technical support, "
                "including troubleshooting, investigation of technical issues, "
                "and clear "
                "communication."
            ),
            (
                "Through the AI Career Agent project and software engineering "
                f"training, I have worked with {skill_text}, built service and "
                "API workflows, and used testing and debugging to validate "
                "technical behavior."
            ),
            (
                "That experience has strengthened a transferable way of working: "
                "investigate an issue, document what is happening, collaborate on "
                "a solution, and validate the result. I would bring these habits "
                "to a support role while continuing to learn the employer's systems."
            ),
            evidence_ids,
        )

    def _render_resume_text(
        self,
        *,
        job_snapshot: JobSnapshot,
        master_profile: MasterCandidateProfile,
        tailoring_strategy: ResumeTailoringStrategy,
        document_plan: DocumentGenerationPlan,
    ) -> str:
        summary = self._build_summary(
            job_snapshot,
            master_profile,
            tailoring_strategy,
            document_plan,
        )
        summary_lines = self._split_summary(summary)
        summary_block = " ".join(summary_lines)
        skill_text = self._format_skills_section(
            job_snapshot,
            tailoring_strategy,
            master_profile,
        )

        lines = [
            master_profile.contact.full_name.upper(),
            job_snapshot.job_title,
            self._contact_line(master_profile),
            "",
            "PROFESSIONAL SUMMARY",
            "────────────────────────────────────────────────────────",
            summary_block,
            "",
            "TECHNICAL SKILLS",
            "────────────────────────────────────────────────────────",
            *skill_text,
            "",
            "PROFESSIONAL EXPERIENCE",
            "────────────────────────────────────────────────────────",
        ]

        for entry in self._select_experience_entries(
            tailoring_strategy, master_profile
        ):
            lines.extend(entry.split("\n"))

        project_entries = self._select_project_entries(
            tailoring_strategy, master_profile
        )
        if project_entries:
            lines.extend(
                [
                    "",
                    "PROJECTS",
                    "────────────────────────────────────────────────────────",
                ]
            )
            for entry in project_entries:
                lines.extend(entry.split("\n"))

        lines.extend(
            [
                "",
                "EDUCATION",
                "────────────────────────────────────────────────────────",
            ]
        )
        for item in master_profile.education[:2]:
            date_range = self._format_education_date_range(
                item.start_date,
                item.end_date,
            )
            degree_text = item.degree
            if item.field_of_study.lower() not in item.degree.lower():
                degree_text = f"{item.degree} / {item.field_of_study}"
            lines.append(f"{degree_text}\t{date_range or 'Dates not specified'}")
            location = f" — {item.location}" if item.location else ""
            lines.append(f"{item.institution}{location}")

        if master_profile.certifications:
            lines.extend(
                [
                    "",
                    "CERTIFICATIONS",
                    "────────────────────────────────────────────────────────",
                ]
            )
            for item in master_profile.certifications[:3]:
                issue_text = f" — {item.issue_date}" if item.issue_date else ""
                lines.append(
                    f"{item.name} — {item.issuer or 'Issuer not provided'}{issue_text}"
                )

        if master_profile.languages:
            lines.extend(
                [
                    "",
                    "LANGUAGES",
                    "────────────────────────────────────────────────────────",
                ]
            )
            for item in master_profile.languages:
                lines.append(f"{item.language} — {item.proficiency}")

        return "\n".join(lines).strip() + "\n"

    def _render_cover_letter_text(
        self,
        *,
        job_snapshot: JobSnapshot,
        master_profile: MasterCandidateProfile,
        tailoring_strategy: ResumeTailoringStrategy,
        document_plan: DocumentGenerationPlan,
        company_research: CompanyResearch | None,
        provider: AIProvider | None,
        cover_letter_content: CoverLetterDocumentContent | None = None,
    ) -> str:
        content = cover_letter_content or self._build_cover_letter_document_content(
            job_snapshot=job_snapshot,
            master_profile=master_profile,
            tailoring_strategy=tailoring_strategy,
            document_plan=document_plan,
            company_research=company_research,
            provider=provider,
        )
        paragraphs = [content.opening_paragraph, *content.value_paragraphs]
        if content.company_connection_paragraph is not None:
            paragraphs.append(content.company_connection_paragraph)
        paragraphs.append(content.closing_paragraph)
        contact = content.header
        lines = [
            contact.candidate_name,
            " | ".join(
                item
                for item in [
                    contact.location,
                    contact.email,
                    contact.phone,
                ]
                if item
            ),
            "",
            content.date or "",
            "",
            content.company or "Hiring Team",
            "",
            content.salutation or "Dear Hiring Manager,",
            "",
            *[paragraph.text for paragraph in paragraphs for _ in (0,)],
            "",
            "Sincerely,",
            content.signature,
        ]
        return "\n".join(lines).strip() + "\n"

    @staticmethod
    def _select_resume_skill_items(
        job_snapshot: JobSnapshot,
        tailoring_strategy: ResumeTailoringStrategy,
        profile: MasterCandidateProfile,
    ) -> list[str]:
        items = DocumentGenerator._selected_evidence_skill_names(
            job_snapshot,
            profile,
            tailoring_strategy,
        )
        if tailoring_strategy.primary_track.value == "backend_software_engineering":
            backend_evidence_names = {
                "Python",
                "FastAPI",
                "PostgreSQL",
                "MySQL",
                "SQL",
                "REST APIs",
                "Git",
                "GitHub",
                "pytest",
                "SQLModel",
                "Alembic",
                "Pydantic",
                "Testing and Debugging",
            }
            items.extend(
                skill.name
                for skill in profile.skills
                if tailoring_strategy.primary_track in skill.career_tracks
                and skill.name in backend_evidence_names
            )
            return list(dict.fromkeys(items))
        if items:
            return items

        seen: set[str] = set()
        for skill_name in DocumentGenerator._select_skills(tailoring_strategy):
            normalized = skill_name.strip()
            if normalized and normalized.lower() not in seen:
                items.append(normalized)
                seen.add(normalized.lower())
        if items:
            return items

        return [
            skill.name
            for skill in profile.skills
            if tailoring_strategy.primary_track in skill.career_tracks
            and skill.category.value != "soft_skill"
        ][:6]

    @staticmethod
    def _selected_evidence_skill_names(
        job_snapshot: JobSnapshot,
        profile: MasterCandidateProfile,
        tailoring_strategy: ResumeTailoringStrategy,
    ) -> list[str]:
        selection = select_candidate_evidence(
            job_snapshot,
            profile,
            tailoring_strategy,
        )
        return [item.skill for item in selection.selected_skills]

    @staticmethod
    def _selected_capability_paragraph(
        job_snapshot: JobSnapshot,
        profile: MasterCandidateProfile,
        tailoring_strategy: ResumeTailoringStrategy,
    ) -> str:
        skills = DocumentGenerator._selected_evidence_skill_names(
            job_snapshot,
            profile,
            tailoring_strategy,
        )
        if skills:
            return (
                "My background includes "
                f"{', '.join(skills[:4])}, developed through hands-on experience "
                "and project work."
            )
        return "My background includes practical work relevant to this role."

    # Deterministic bullet budget by selection rank (0 = primary). Never pads;
    # only truncates the existing responsibilities+achievements bullet pool.
    _BULLET_BUDGET_BY_RANK: tuple[int, ...] = (4, 3)
    _BULLET_BUDGET_DEFAULT = 2

    @staticmethod
    def _bullet_budget_for_rank(rank: int) -> int:
        budgets = DocumentGenerator._BULLET_BUDGET_BY_RANK
        if rank < len(budgets):
            return budgets[rank]
        return DocumentGenerator._BULLET_BUDGET_DEFAULT

    @staticmethod
    def _order_bullets_by_capability(
        bullets: list[ResumeBulletContent], capabilities: list[str]
    ) -> list[ResumeBulletContent]:
        """Stable-sort existing bullets by grounded capability relevance."""
        if not capabilities:
            return bullets
        capability_terms = [
            tuple(
                token
                for token in re.findall(r"[a-z0-9]+", _Normalizer.normalize(capability))
                if len(token) > 2
            )
            for capability in capabilities
            if capability
        ]

        def relevance(bullet: ResumeBulletContent) -> int:
            bullet_tokens = tuple(re.findall(r"[a-z0-9]+", bullet.text.lower()))
            bullet_text = " ".join(bullet_tokens)
            scores = []
            for term_tokens in capability_terms:
                if not term_tokens:
                    continue
                phrase = " ".join(term_tokens)
                phrase_pattern = rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])"
                if re.search(phrase_pattern, bullet_text):
                    scores.append(2)
                elif any(token in bullet_tokens for token in term_tokens):
                    scores.append(1)
            return max(scores, default=0)

        return sorted(bullets, key=relevance, reverse=True)

    @staticmethod
    def _rewrite_resume_bullet(
        *,
        bullet: ResumeBulletContent,
        capabilities: list[str],
        source_type: str,
        source_id: str,
        technologies: list[str],
        provider: AIProvider | None,
    ) -> ResumeBulletContent:
        if provider is None or not provider.is_configured() or not capabilities:
            return bullet
        approved_terms = [*capabilities, *technologies]
        prompt = (
            "Rewrite exactly one resume bullet for vacancy-specific emphasis. "
            "Return only the requested structured response. Preserve the exact "
            "factual meaning, scope, numbers, units, technologies, ownership, "
            "seniority, and source classification. Do not add facts, metrics, "
            "tools, employers, responsibilities, or evidence. The source bullet "
            "is the complete factual boundary. If a safe rewrite is not possible, "
            "return the source wording unchanged.\n\n"
            f"Source type: {source_type}\n"
            f"Source ID: {source_id}\n"
            f"Evidence IDs: {', '.join(bullet.evidence_ids)}\n"
            f"Source bullet: {bullet.text}\n"
            f"Approved capabilities: {', '.join(capabilities)}\n"
            f"Approved technologies: {', '.join(technologies)}\n"
            f"Approved terms only: {', '.join(approved_terms)}"
        )
        for attempt in range(2):
            request = AIRequest(
                prompt=prompt
                + (
                    "\nThe previous rewrite failed validation. Return the exact "
                    "source wording unless a faithful rewrite is certain."
                    if attempt
                    else ""
                ),
                system_instruction=(
                    "You are a constrained resume bullet rewriting component. "
                    "Never select evidence or rewrite beyond the source bullet."
                ),
                temperature=0.0,
                max_tokens=300,
            )
            try:
                response = provider.generate_structured_output(
                    request, _ResumeBulletRewriteResponse
                )
                if hasattr(response, "__await__"):
                    response = asyncio.run(response)
                if not isinstance(response, _ResumeBulletRewriteResponse):
                    continue
                if response.preserved_evidence_ids != bullet.evidence_ids:
                    continue
                if DocumentGenerator._resume_bullet_rewrite_is_safe(
                    original=bullet.text,
                    rewritten=response.rewritten_bullet,
                    approved_terms=approved_terms,
                    source_type=source_type,
                ):
                    return ResumeBulletContent(
                        text=response.rewritten_bullet,
                        evidence_ids=list(bullet.evidence_ids),
                    )
            except Exception:
                continue
        return bullet

    @staticmethod
    def _resume_bullet_rewrite_is_safe(
        *,
        original: str,
        rewritten: str,
        approved_terms: list[str],
        source_type: str,
    ) -> bool:
        original_numbers = re.findall(r"\b\d+(?:\.\d+)?\s*(?:[%+]|-fold)?", original)
        rewritten_numbers = re.findall(r"\b\d+(?:\.\d+)?\s*(?:[%+]|-fold)?", rewritten)
        if [item.replace(" ", "") for item in original_numbers] != [
            item.replace(" ", "") for item in rewritten_numbers
        ]:
            return False
        original_lower = original.lower()
        rewritten_lower = rewritten.lower()
        unsupported_technology_terms = {
            "kubernetes",
            "docker",
            "tensorflow",
            "pytorch",
            "salesforce",
            "aws",
            "azure",
            "gcp",
        }
        approved_lower = {term.lower() for term in approved_terms}
        if any(
            term in rewritten_lower and term not in approved_lower
            for term in unsupported_technology_terms
        ):
            return False
        scientific_terms = {
            "pcr",
            "sem",
            "ftir",
            "atr-ftir",
            "biomaterials",
            "molecular biology",
            "agarose gel electrophoresis",
            "electrospinning",
            "biomineralization",
            "laboratory",
            "biosafety",
            "glp",
        }
        scientific_source_text = " ".join(
            [original_lower, *(term.lower() for term in approved_terms)]
        )
        if any(
            term in rewritten_lower and term not in scientific_source_text
            for term in scientific_terms
        ):
            return False
        if source_type == "project" and re.search(
            r"\b(?:worked|employed|role|position)\b.{0,40}\bat\b",
            rewritten_lower,
        ):
            return False
        if source_type == "training" and re.search(
            r"\b(?:professional role|employed|worked at|position at)\b",
            rewritten_lower,
        ):
            return False
        escalation = {
            "managed",
            "led",
            "owned",
            "independently",
            "production",
            "enterprise",
            "senior",
            "expert",
        }
        original_words = set(re.findall(r"[a-z0-9-]+", original_lower))
        if any(
            word in rewritten_lower and word not in original_words
            for word in escalation
        ):
            return False
        return bool(rewritten.strip())

    @staticmethod
    def _select_resume_experience_items(
        tailoring_strategy: ResumeTailoringStrategy,
        profile: MasterCandidateProfile,
        provider: AIProvider | None = None,
    ) -> list[ResumeExperienceContent]:
        entries: list[ResumeExperienceContent] = []
        seen: set[tuple[str, str]] = set()
        target_experiences = tailoring_strategy.prioritized_experience or [
            type(
                "_FallbackSelection",
                (),
                {
                    "company_name": exp.organization,
                    "experience_id": exp.source or exp.organization,
                    "evidence_ids": exp.evidence_ids,
                    "why_selected": "",
                },
            )()
            for exp in profile.experience[:2]
        ]
        non_education_selections = [
            selection
            for selection in target_experiences
            if not getattr(selection, "education_id", None)
        ]
        # Only bridge Master's research to the separate research-project entry
        # when doing so would not leave the experience section empty (the
        # resume validator requires at least one professional experience entry).
        should_bridge_msc_research = (
            tailoring_strategy.primary_track
            in {
                CareerTrack.BIOMEDICAL_ENGINEERING,
                CareerTrack.LABORATORY_BIOTECH,
                CareerTrack.QUALITY_OPERATIONS,
                CareerTrack.DATA_AUTOMATION,
                CareerTrack.GRADUATE_INTERNSHIP,
            }
            and len(non_education_selections) > 1
        )
        for selection in target_experiences:
            if selection.education_id:
                continue
            if (
                selection.experience_id == "ev_exp_msc_research"
                and should_bridge_msc_research
            ):
                continue
            candidate = next(
                (
                    experience
                    for experience in profile.experience
                    if (
                        experience.organization == selection.company_name
                        or experience.source == selection.experience_id
                        or selection.experience_id in experience.evidence_ids
                    )
                ),
                None,
            )
            if candidate is None and selection.company_name:
                selection_tokens = {
                    token
                    for token in re.split(
                        r"[^a-z0-9]+",
                        (selection.company_name or "").lower(),
                    )
                    if token
                }
                candidate = next(
                    (
                        experience
                        for experience in profile.experience
                        if selection_tokens
                        and {
                            token
                            for token in re.split(
                                r"[^a-z0-9]+",
                                (
                                    (
                                        f"{experience.organization or ''} "
                                        f"{experience.title or ''}"
                                    )
                                    + (
                                        f" {experience.summary or ''}"
                                        if experience.summary
                                        else ""
                                    )
                                ).lower(),
                            )
                            if token
                        }
                        & selection_tokens
                    ),
                    None,
                )
            if candidate is None:
                continue
            identity = (
                (candidate.organization or "").strip().lower(),
                (candidate.title or "").strip().lower(),
            )
            if identity in seen:
                continue
            seen.add(identity)
            bullets = [
                ResumeBulletContent(text=item, evidence_ids=candidate.evidence_ids)
                for item in [*candidate.responsibilities, *candidate.achievements]
            ]
            if not bullets and candidate.summary:
                bullets = [
                    ResumeBulletContent(
                        text=candidate.summary,
                        evidence_ids=candidate.evidence_ids,
                    )
                ]
            if not bullets:
                bullets = [
                    ResumeBulletContent(
                        text=f"Professional experience at {candidate.organization}.",
                        evidence_ids=candidate.evidence_ids,
                    )
                ]
            bullets = DocumentGenerator._order_bullets_by_capability(
                bullets, getattr(selection, "capabilities_to_emphasize", [])
            )
            budget = DocumentGenerator._bullet_budget_for_rank(len(entries))
            bullets = bullets[:budget]
            source_type = (
                "training"
                if candidate.employment_type == "Training"
                else "research"
                if candidate.employment_type == "Research"
                else "experience"
            )
            bullets = [
                DocumentGenerator._rewrite_resume_bullet(
                    bullet=bullet,
                    capabilities=getattr(selection, "capabilities_to_emphasize", []),
                    source_type=source_type,
                    source_id=candidate.source or candidate.organization,
                    technologies=candidate.technologies,
                    provider=provider,
                )
                for bullet in bullets
            ]
            entries.append(
                ResumeExperienceContent(
                    organization=candidate.organization,
                    title=candidate.title,
                    location=candidate.location,
                    start_date=candidate.start_date,
                    end_date=candidate.end_date,
                    bullets=bullets,
                    technologies=candidate.technologies,
                    evidence_ids=candidate.evidence_ids,
                )
            )
        return entries

    @staticmethod
    def _select_resume_research_project(
        tailoring_strategy: ResumeTailoringStrategy,
        profile: MasterCandidateProfile,
        provider: AIProvider | None = None,
    ) -> ResumeProjectContent | None:
        non_education_selections = [
            item
            for item in tailoring_strategy.prioritized_experience
            if not item.education_id
        ]
        if (
            tailoring_strategy.primary_track
            not in {
                CareerTrack.BIOMEDICAL_ENGINEERING,
                CareerTrack.LABORATORY_BIOTECH,
                CareerTrack.QUALITY_OPERATIONS,
                CareerTrack.DATA_AUTOMATION,
                CareerTrack.GRADUATE_INTERNSHIP,
            }
            or len(non_education_selections) <= 1
        ):
            return None
        selection = next(
            (
                item
                for item in tailoring_strategy.prioritized_experience
                if item.experience_id == "ev_exp_msc_research"
            ),
            None,
        )
        research = next(
            (
                item
                for item in profile.experience
                if item.source == "biomedical_cv" and "Research" in item.title
            ),
            None,
        )
        if selection is None or research is None:
            return None
        bullets = [
            ResumeBulletContent(text=text, evidence_ids=research.evidence_ids)
            for text in [*research.responsibilities, *research.achievements]
        ]
        bullets = DocumentGenerator._order_bullets_by_capability(
            bullets, selection.capabilities_to_emphasize
        )
        # Always inserted at index 0 of the final projects list -- rank 0 budget.
        bullets = bullets[: DocumentGenerator._bullet_budget_for_rank(0)]
        bullets = [
            DocumentGenerator._rewrite_resume_bullet(
                bullet=bullet,
                capabilities=selection.capabilities_to_emphasize,
                source_type="research",
                source_id=research.source or "biomedical_cv",
                technologies=research.technologies,
                provider=provider,
            )
            for bullet in bullets
        ]
        return ResumeProjectContent(
            name="Biomaterials Characterization Research",
            status="Graduate Research, Biomedical Engineering",
            description=research.summary,
            bullets=bullets,
            technologies=research.technologies,
            evidence_ids=list(dict.fromkeys(selection.evidence_ids)),
        )

    @staticmethod
    def _select_resume_project_items(
        tailoring_strategy: ResumeTailoringStrategy,
        profile: MasterCandidateProfile,
        provider: AIProvider | None = None,
    ) -> list[ResumeProjectContent]:
        selected: list[ResumeProjectContent] = []
        for project_selection in tailoring_strategy.prioritized_projects:
            match = next(
                (
                    project
                    for project in profile.projects
                    if project.name.lower()
                    == project_selection.project_id.replace("_", " ")
                ),
                None,
            )
            if match is None:
                continue
            bullets = [
                ResumeBulletContent(text=item, evidence_ids=match.evidence_ids)
                for item in [*match.responsibilities, *match.achievements]
            ]
            if not bullets and match.description:
                bullets = [
                    ResumeBulletContent(
                        text=match.description,
                        evidence_ids=match.evidence_ids,
                    )
                ]
            if not bullets and match.description:
                bullets = [
                    ResumeBulletContent(
                        text=match.description,
                        evidence_ids=match.evidence_ids,
                    )
                ]
            bullets = DocumentGenerator._order_bullets_by_capability(
                bullets, project_selection.capabilities_to_emphasize
            )
            budget = DocumentGenerator._bullet_budget_for_rank(len(selected))
            bullets = bullets[:budget]
            bullets = [
                DocumentGenerator._rewrite_resume_bullet(
                    bullet=bullet,
                    capabilities=project_selection.capabilities_to_emphasize,
                    source_type="project",
                    source_id=match.source or match.name,
                    technologies=match.technologies,
                    provider=provider,
                )
                for bullet in bullets
            ]
            selected.append(
                ResumeProjectContent(
                    name=match.name,
                    status=match.status,
                    description=match.description,
                    bullets=bullets,
                    technologies=match.technologies,
                    evidence_ids=match.evidence_ids,
                )
            )
        if selected:
            return selected
        if tailoring_strategy.primary_track in {
            CareerTrack.BIOMEDICAL_ENGINEERING,
            CareerTrack.LABORATORY_BIOTECH,
            CareerTrack.QUALITY_OPERATIONS,
        }:
            return []
        for project in profile.projects[:2]:
            bullets = [
                ResumeBulletContent(text=item, evidence_ids=project.evidence_ids)
                for item in [*project.responsibilities, *project.achievements]
            ]
            if not bullets and project.description:
                bullets = [
                    ResumeBulletContent(
                        text=project.description,
                        evidence_ids=project.evidence_ids,
                    )
                ]
            budget = DocumentGenerator._bullet_budget_for_rank(len(selected))
            bullets = bullets[:budget]
            selected.append(
                ResumeProjectContent(
                    name=project.name,
                    status=project.status,
                    description=project.description,
                    bullets=bullets,
                    technologies=project.technologies,
                    evidence_ids=project.evidence_ids,
                )
            )
        return selected

    @staticmethod
    def _select_resume_education_items(
        profile: MasterCandidateProfile,
    ) -> list[ResumeEducationContent]:
        return [
            ResumeEducationContent(
                institution=item.institution,
                degree=item.degree,
                field_of_study=item.field_of_study,
                location=item.location,
                start_date=item.start_date,
                end_date=item.end_date,
                description=item.description,
                evidence_ids=item.evidence_ids,
            )
            for item in profile.education[:2]
        ]

    @staticmethod
    def _select_resume_credentials(
        tailoring_strategy: ResumeTailoringStrategy,
        profile: MasterCandidateProfile,
    ) -> tuple[
        list[ResumeCertificationContent],
        list[ResumeCertificationContent],
        list[ResumeCertificationContent],
    ]:
        relevant_tracks = {tailoring_strategy.primary_track}
        if tailoring_strategy.primary_track.value == "logistics_operations":
            relevant_tracks.update(
                {
                    CareerTrack.OPERATIONS,
                    CareerTrack.ADMINISTRATIVE_OPERATIONS,
                }
            )
        selected = {
            CredentialCategory.CERTIFICATION: [],
            CredentialCategory.PROFESSIONAL_TRAINING: [],
            CredentialCategory.SAFETY_TRAINING: [],
        }
        evidence_by_id = {evidence.id: evidence for evidence in profile.evidence}
        for credential in profile.certifications:
            if not relevant_tracks.intersection(credential.career_tracks):
                continue
            supporting_evidence = [
                evidence_by_id[evidence_id]
                for evidence_id in credential.evidence_ids
                if evidence_id in evidence_by_id
            ]
            if credential.category == CredentialCategory.CERTIFICATION and (
                not supporting_evidence
                or not all(item.verified for item in supporting_evidence)
            ):
                continue
            selected[credential.category].append(
                ResumeCertificationContent(
                    name=credential.name,
                    issuer=credential.issuer,
                    issue_date=credential.issue_date,
                    evidence_ids=list(credential.evidence_ids),
                )
            )
        return (
            selected[CredentialCategory.CERTIFICATION],
            selected[CredentialCategory.PROFESSIONAL_TRAINING],
            selected[CredentialCategory.SAFETY_TRAINING],
        )

    def _write_docx(self, path: Path, text: str) -> None:
        doc = Document()
        doc.styles["Normal"].font.name = "Calibri"
        doc.styles["Normal"].font.size = None

        for raw_line in text.split("\n"):
            line = raw_line.strip()
            if not line:
                doc.add_paragraph("")
                continue

            if line.startswith("────────────────"):
                doc.add_paragraph(line)
                continue

            if line.startswith("• "):
                doc.add_paragraph(line[2:], style="List Bullet")
                continue

            if line.upper() in {
                "PROFESSIONAL SUMMARY",
                "TECHNICAL SKILLS",
                "PROFESSIONAL EXPERIENCE",
                "PROJECTS",
                "EDUCATION",
                "CERTIFICATIONS",
                "LANGUAGES",
            }:
                paragraph = doc.add_paragraph()
                run = paragraph.add_run(line)
                run.bold = True
                continue

            if "\t" in raw_line:
                paragraph = doc.add_paragraph()
                left, right = raw_line.split("\t", 1)
                paragraph.add_run(left)
                paragraph.add_run(" ")
                paragraph.add_run(right)
                continue

            paragraph = doc.add_paragraph()
            if line.isupper() and len(line) <= 80 and " " not in line:
                paragraph.alignment = 1
            elif line == "CHRISTIAN OCHENEHI PETER":
                paragraph.alignment = 1
            elif line.count("|") >= 1:
                paragraph.alignment = 1
            paragraph.add_run(line)

        doc.save(path)

    def _validate_outputs(
        self,
        *,
        job_snapshot: JobSnapshot,
        master_profile: MasterCandidateProfile,
        effective_plan: DocumentGenerationPlan,
        resume_text: str,
        cover_letter_text: str,
        resume_path: Path,
        cover_letter_path: Path,
    ) -> DocumentValidationResult:
        issues: list = []
        if not master_profile.contact.full_name or not master_profile.contact.email:
            issues.append(
                {
                    "check_id": "resume.header.identity",
                    "severity": "error",
                    "document_type": "resume",
                    "message": "Missing candidate contact details.",
                    "section": "header",
                }
            )
        if not job_snapshot.company or not job_snapshot.job_title:
            issues.append(
                {
                    "check_id": "job.metadata.present",
                    "severity": "error",
                    "document_type": "resume",
                    "message": "Missing job company or title.",
                    "section": "job",
                }
            )
        if not resume_text.strip() or not cover_letter_text.strip():
            issues.append(
                {
                    "check_id": "documents.content.present",
                    "severity": "error",
                    "document_type": "application",
                    "message": "Generated document text is empty.",
                    "section": "content",
                }
            )
        resume_path = Path(resume_path)
        cover_letter_path = Path(cover_letter_path)
        if not resume_path.exists() or not cover_letter_path.exists():
            issues.append(
                {
                    "check_id": "documents.output.missing",
                    "severity": "error",
                    "document_type": "application",
                    "message": "One or more generated DOCX files are missing.",
                    "section": "output",
                }
            )
        if not self._is_readable(resume_path) or not self._is_readable(
            cover_letter_path
        ):
            issues.append(
                {
                    "check_id": "documents.output.unreadable",
                    "severity": "error",
                    "document_type": "application",
                    "message": "Generated DOCX files could not be read.",
                    "section": "output",
                }
            )
        text = f"{resume_text}\n{cover_letter_text}".lower()
        for forbidden in [
            "fabricated metrics",
            "fabricated employment",
            "invented certification",
            "unsupported technologies",
            "generic ai-style language",
            "evidence-backed",
            "candidate profile",
            "candidate match",
            "matched requirement",
            "evidence id",
            "generation plan",
            "strategy version",
            "profile indicates",
            "according to the match",
            "credible fit based on the profile",
            "unapproved technologies",
            "unapproved responsibilities",
            "stated research scope",
            "source classification",
            "project, training, or research evidence",
            "selected evidence",
            "evidence addresses",
            "scientific proof point",
        ]:
            if forbidden in text:
                issues.append(
                    {
                        "check_id": "documents.forbidden_phrase",
                        "severity": "error",
                        "document_type": "application",
                        "message": f"Forbidden phrase detected: {forbidden}.",
                        "section": "content",
                    }
                )

        tailoring_strategy = build_resume_tailoring_strategy(
            job_snapshot,
            master_profile,
        )
        resume_validation = validate_resume_document(
            self._build_resume_document_content(
                job_snapshot=job_snapshot,
                master_profile=master_profile,
                tailoring_strategy=tailoring_strategy,
                document_plan=effective_plan,
            )
        )
        cover_letter_validation = validate_cover_letter_document(
            self._build_cover_letter_document_content(
                job_snapshot=job_snapshot,
                master_profile=master_profile,
                tailoring_strategy=tailoring_strategy,
                document_plan=effective_plan,
                company_research=None,
            )
        )
        should_validate_rendered_docx = (
            render_resume.__module__ == "app.services.assistance.resume_renderer"
            and render_cover_letter.__module__
            == "app.services.assistance.cover_letter_renderer"
        )

        resume_docx_validation = (
            validate_rendered_docx(resume_path, document_type="resume")
            if should_validate_rendered_docx
            else DocumentValidationResult(
                document_type="resume", passed=True, issues=[]
            )
        )
        cover_letter_docx_validation = (
            validate_rendered_docx(cover_letter_path, document_type="cover_letter")
            if should_validate_rendered_docx
            else DocumentValidationResult(
                document_type="cover_letter",
                passed=True,
                issues=[],
            )
        )
        page_issues = self._validate_resume_page_count(resume_path)

        combined = DocumentValidationResult(
            document_type="application",
            passed=False,
            issues=[
                *resume_validation.issues,
                *cover_letter_validation.issues,
                *resume_docx_validation.issues,
                *cover_letter_docx_validation.issues,
                *page_issues,
                *[
                    DocumentValidationIssue(
                        check_id=item["check_id"],
                        severity=item["severity"],
                        document_type=item["document_type"],
                        message=item["message"],
                        section=item.get("section"),
                    )
                    for item in issues
                ],
            ],
        )
        combined.passed = not combined.issues
        return combined

    @staticmethod
    def _validate_resume_page_count(
        resume_path: Path,
    ) -> list[DocumentValidationIssue]:
        libreoffice = shutil.which("libreoffice") or shutil.which("soffice")
        pdfinfo = shutil.which("pdfinfo")
        pdftotext = shutil.which("pdftotext")
        if libreoffice is None or pdfinfo is None or pdftotext is None:
            return [
                DocumentValidationIssue(
                    check_id="resume.pagination.tools",
                    severity="error",
                    document_type="resume",
                    message="LibreOffice and pdfinfo are required for page validation.",
                    section="pagination",
                )
            ]
        page_two_text = ""
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_directory = Path(temporary_directory)
            try:
                subprocess.run(
                    [
                        libreoffice,
                        "--headless",
                        "--convert-to",
                        "pdf",
                        "--outdir",
                        str(output_directory),
                        str(resume_path),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                pdf_path = output_directory / f"{resume_path.stem}.pdf"
                info = subprocess.run(
                    [pdfinfo, str(pdf_path)],
                    check=True,
                    capture_output=True,
                    text=True,
                ).stdout
                match = re.search(r"^Pages:\s+(\d+)", info, re.MULTILINE)
                page_count = int(match.group(1)) if match else 0
                if page_count == 2:
                    page_two_text = subprocess.run(
                        [
                            pdftotext,
                            "-f",
                            "2",
                            "-l",
                            "2",
                            "-layout",
                            str(pdf_path),
                            "-",
                        ],
                        check=True,
                        capture_output=True,
                        text=True,
                    ).stdout
            except (OSError, subprocess.CalledProcessError) as error:
                return [
                    DocumentValidationIssue(
                        check_id="resume.pagination.render",
                        severity="error",
                        document_type="resume",
                        message=f"Resume PDF pagination validation failed: {error}",
                        section="pagination",
                    )
                ]
        if page_count < 1 or page_count > 2:
            return [
                DocumentValidationIssue(
                    check_id="resume.pagination.maximum",
                    severity="error",
                    document_type="resume",
                    message=(
                        f"Resume must render to one or two pages, got {page_count}."
                    ),
                    section="pagination",
                )
            ]
        if page_count == 2 and not DocumentGenerator._has_substantive_second_page(
            page_two_text
        ):
            return [
                DocumentValidationIssue(
                    check_id="resume.pagination.second_page_quality",
                    severity="error",
                    document_type="resume",
                    message=("Resume page two contains no substantive resume content."),
                    section="pagination",
                )
            ]
        return []

    @staticmethod
    def _has_substantive_second_page(page_text: str) -> bool:
        headings = {
            "SUMMARY",
            "PROFESSIONAL SUMMARY",
            "TECHNICAL SKILLS",
            "EXPERIENCE",
            "PROFESSIONAL EXPERIENCE",
            "PROJECTS",
            "EDUCATION",
            "CERTIFICATIONS",
            "PROFESSIONAL TRAINING",
            "SAFETY CREDENTIALS",
            "LANGUAGES",
        }
        lines = [line.strip() for line in page_text.splitlines() if line.strip()]
        substantive_lines = [
            line
            for line in lines
            if line.upper() not in headings
            and not set(line) <= {"-", "_", "="}
            and len(line.split()) >= 4
        ]
        if substantive_lines:
            return True
        language_lines = [
            line
            for line in lines
            if "LANGUAGES" in headings
            and "(" in line
            and ")" in line
            and line.upper() not in headings
        ]
        return len(language_lines) >= 2

    @staticmethod
    def _is_readable(path: Path) -> bool:
        try:
            path.stat()
            return path.exists() and path.is_file()
        except OSError:
            return False

    @staticmethod
    def _contact_line(profile: MasterCandidateProfile) -> str:
        contact = profile.contact
        items = [
            contact.city or "",
            contact.phone or "",
            contact.email,
            contact.linkedin_url or "",
            contact.github_url or "",
        ]
        return " | ".join(part for part in items if part).strip()

    @staticmethod
    def _split_summary(summary: str) -> list[str]:
        cleaned = " ".join(summary.strip().split())
        if not cleaned:
            return []
        parts = [part.strip() for part in cleaned.split(". ") if part.strip()]
        if len(parts) <= 1 and "." in cleaned:
            parts = [part.strip() for part in cleaned.split(".") if part.strip()]
        if not parts:
            return [cleaned]
        return [
            f"{part}." if part and not part.endswith(".") else part for part in parts
        ]

    @staticmethod
    def _format_date_range(start_date: str | None, end_date: str | None) -> str:
        if start_date and end_date:
            return f"{start_date} — {end_date}"
        if start_date:
            return start_date
        if end_date:
            return end_date
        return "Ongoing"

    @staticmethod
    def _format_education_date_range(
        start_date: str | None, end_date: str | None
    ) -> str:
        def format_month(value: str | None) -> str | None:
            if value is None:
                return None
            year, separator, month = value.partition("-")
            if separator and len(year) == 4 and len(month) == 2:
                month_names = [
                    "Jan",
                    "Feb",
                    "Mar",
                    "Apr",
                    "May",
                    "Jun",
                    "Jul",
                    "Aug",
                    "Sep",
                    "Oct",
                    "Nov",
                    "Dec",
                ]
                month_index = int(month)
                if 1 <= month_index <= 12:
                    return f"{month_names[month_index - 1]} {year}"
            return value

        formatted_start = format_month(start_date)
        formatted_end = format_month(end_date)
        return (
            " – ".join(part for part in [formatted_start, formatted_end] if part)
            or "Dates not specified"
        )

    @staticmethod
    def _infer_keywords(description: str) -> list[str]:
        keywords = [
            "python",
            "fastapi",
            "postgresql",
            "testing",
            "api",
            "backend",
            "automation",
        ]
        lower = description.lower()
        return [keyword for keyword in keywords if keyword in lower]

    @staticmethod
    def _collect_evidence_ids(
        tailoring_strategy: ResumeTailoringStrategy,
        document_plan: DocumentGenerationPlan,
    ) -> list[str]:
        evidence_ids: list[str] = []
        for item in tailoring_strategy.prioritized_skills:
            evidence_ids.extend(item.evidence_ids)
        for item in tailoring_strategy.keyword_recommendations:
            evidence_ids.extend(item.evidence_ids)
        for item in tailoring_strategy.requirement_matches:
            evidence_ids.extend(item.evidence_ids)
        for item in tailoring_strategy.prioritized_projects:
            evidence_ids.extend(item.evidence_ids)
        for item in tailoring_strategy.prioritized_experience:
            evidence_ids.extend(item.evidence_ids)
        if document_plan.resume_plan is not None:
            for claim in document_plan.resume_plan.claims:
                evidence_ids.extend(claim.evidence_ids)
        if document_plan.cover_letter_plan is not None:
            evidence_ids.extend(document_plan.cover_letter_plan.evidence_ids)
        return list(dict.fromkeys(evidence_ids))

    @staticmethod
    def _collect_content_evidence_ids(
        resume_content: ResumeDocumentContent,
        cover_letter_content: CoverLetterDocumentContent,
    ) -> list[str]:
        evidence_ids: list[str] = []
        for group in resume_content.technical_skills:
            evidence_ids.extend(group.evidence_ids)
        for experience in resume_content.professional_experience:
            evidence_ids.extend(experience.evidence_ids)
            for bullet in experience.bullets:
                evidence_ids.extend(bullet.evidence_ids)
        for project in resume_content.projects:
            evidence_ids.extend(project.evidence_ids)
            for bullet in project.bullets:
                evidence_ids.extend(bullet.evidence_ids)
        for education in resume_content.education:
            evidence_ids.extend(education.evidence_ids)
        for credential in [
            *resume_content.certifications,
            *resume_content.professional_training,
            *resume_content.safety_credentials,
        ]:
            evidence_ids.extend(credential.evidence_ids)
        for language in resume_content.languages:
            evidence_ids.extend(language.evidence_ids)
        evidence_ids.extend(cover_letter_content.opening_paragraph.evidence_ids)
        for paragraph in cover_letter_content.value_paragraphs:
            evidence_ids.extend(paragraph.evidence_ids)
        if cover_letter_content.company_connection_paragraph:
            evidence_ids.extend(
                cover_letter_content.company_connection_paragraph.evidence_ids
            )
        evidence_ids.extend(cover_letter_content.closing_paragraph.evidence_ids)
        return list(dict.fromkeys(evidence_ids))

    @staticmethod
    def _select_skills(tailoring_strategy: ResumeTailoringStrategy) -> list[str]:
        skills = [
            item.skill
            for item in [
                *tailoring_strategy.prioritized_skills,
                *tailoring_strategy.secondary_skills,
            ]
            if item.skill.lower() not in {"customer support", "customer service"}
        ]
        return list(dict.fromkeys(skills))

    @staticmethod
    def _format_skills_section(
        job_snapshot: JobSnapshot,
        tailoring_strategy: ResumeTailoringStrategy,
        profile: MasterCandidateProfile,
    ) -> list[str]:
        selected = DocumentGenerator._selected_evidence_skill_names(
            job_snapshot,
            profile,
            tailoring_strategy,
        ) or DocumentGenerator._select_skills(tailoring_strategy)
        selected_set = {skill.lower() for skill in selected}

        backend_default = [
            "Python",
            "JavaScript",
            "SQL",
            "FastAPI",
            "REST APIs",
            "PostgreSQL",
            "MySQL",
            "SQLModel",
            "Alembic",
            "Pydantic",
            "pytest",
            "Ruff",
            "uv",
            "Git",
            "GitHub",
            "CLI development",
        ]

        backend_allowed = {
            "python",
            "javascript",
            "sql",
            "fastapi",
            "rest api",
            "rest apis",
            "postgresql",
            "mysql",
            "sqlmodel",
            "alembic",
            "pydantic",
            "pytest",
            "ruff",
            "uv",
            "git",
            "github",
            "cli development",
        }

        if tailoring_strategy.primary_track.value == "backend_software_engineering":
            for skill in backend_default:
                if skill.lower() in {item.name.lower() for item in profile.skills}:
                    selected_set.add(skill.lower())
            selected = [
                item
                for item in profile.skills
                if item.name.lower() in backend_allowed
                and item.name.lower() in selected_set
            ]
            if not selected:
                selected = [
                    item for item in backend_default if item.lower() in selected_set
                ]
            ordered = [
                "Python",
                "JavaScript",
                "SQL",
                "FastAPI",
                "REST APIs",
                "PostgreSQL",
                "MySQL",
                "SQLModel",
                "Alembic",
                "Pydantic",
                "pytest",
                "Ruff",
                "uv",
                "Git",
                "GitHub",
                "CLI development",
            ]
            chosen = [
                skill
                for skill in ordered
                if skill.lower() in {item.name.lower() for item in profile.skills}
                and skill.lower() in selected_set
            ]
            if not chosen:
                chosen = list(dict.fromkeys(selected))

            groups: list[str] = []
            languages = [
                skill
                for skill in chosen
                if skill.lower() in {"python", "javascript", "sql"}
            ]
            backend = [
                skill
                for skill in chosen
                if skill.lower() in {"fastapi", "rest apis", "rest api", "sqlmodel"}
            ]
            databases = [
                skill for skill in chosen if skill.lower() in {"postgresql", "mysql"}
            ]
            testing = [
                skill
                for skill in chosen
                if skill.lower() in {"pytest", "ruff", "uv", "git", "github"}
            ]
            other = [
                skill
                for skill in chosen
                if skill.lower() in {"alembic", "pydantic", "cli development"}
            ]

            for label, items in [
                ("Languages:", languages),
                ("Backend:", backend),
                ("Databases:", databases),
                ("Testing & Tooling:", testing),
                ("Other:", other),
            ]:
                if items:
                    groups.append(f"{label} {', '.join(items)}")
            if groups:
                return groups

        if selected:
            return [", ".join(selected)]
        return ["No direct skill match identified."]

    @staticmethod
    def _experience_date_range(experience: ExperienceEntry) -> str:
        start = experience.start_date
        end = experience.end_date
        if start and end:
            return f"{start} — {end}"
        if start:
            return start
        if end:
            return end
        return ""

    @staticmethod
    def _select_experience_entries(
        tailoring_strategy: ResumeTailoringStrategy,
        profile: MasterCandidateProfile,
    ) -> list[str]:
        entries: list[str] = []
        if not tailoring_strategy.prioritized_experience:
            for experience in profile.experience[:2]:
                bullets = []
                for item in [*experience.responsibilities, *experience.achievements]:
                    bullets.append(f"• {item}")
                if not bullets and experience.summary:
                    bullets.append(f"• {experience.summary}")
                line_block = [
                    f"{experience.organization}\t{DocumentGenerator._experience_date_range(experience)}",
                    f"{experience.title}\t{experience.location or 'Remote'}",
                    *bullets,
                ]
                entries.append("\n".join(line_block))
            return entries
        for selection in tailoring_strategy.prioritized_experience:
            candidate = None
            for experience in profile.experience:
                if (
                    experience.organization == selection.company_name
                    or experience.source == selection.experience_id
                    or selection.experience_id in experience.evidence_ids
                ):
                    candidate = experience
                    break
            if candidate is None:
                entries.append(
                    f"{selection.company_name or 'Relevant experience'}\n"
                    f"• {selection.why_selected}"
                )
                continue
            if candidate.organization == "ALX Africa":
                bullets = [
                    (
                        "• Built Python-based project work covering backend "
                        "services, API logic, and application workflows."
                    ),
                    (
                        "• Worked with PostgreSQL and MySQL and used Git/GitHub "
                        "for iterative project delivery and debugging."
                    ),
                    (
                        "• Applied pytest-based validation and structured problem "
                        "solving to improve reliability in project execution."
                    ),
                    (
                        "• Completed project-based software training that "
                        "strengthened backend, persistence, and service-oriented "
                        "development skills."
                    ),
                ]
                date_text = DocumentGenerator._experience_date_range(candidate)
                location_text = candidate.location or ""
                line_block = [
                    f"{candidate.organization}\t{date_text}",
                    f"{candidate.title}\t{location_text}",
                    *bullets,
                ]
                entries.append("\n".join(line_block))
                continue
            bullets = []
            for item in [*candidate.responsibilities, *candidate.achievements]:
                bullets.append(f"• {item}")
            if not bullets and candidate.summary:
                bullets.append(f"• {candidate.summary}")
            date_text = DocumentGenerator._experience_date_range(candidate)
            location_text = candidate.location or ""
            line_block = [
                f"{candidate.organization}\t{date_text}",
                f"{candidate.title}\t{location_text}",
                *bullets,
            ]
            entries.append("\n".join(line_block))
        return entries

    @staticmethod
    def _select_project_entries(
        tailoring_strategy: ResumeTailoringStrategy,
        profile: MasterCandidateProfile,
    ) -> list[str]:
        entries: list[str] = []
        if not tailoring_strategy.prioritized_projects:
            for project in profile.projects[:2]:
                bullets = []
                for item in [*project.responsibilities, *project.achievements]:
                    bullets.append(f"• {item}")
                if not bullets and project.description:
                    bullets.append(f"• {project.description}")
                line_block = [
                    f"{project.name}\t{project.status or 'Ongoing'}",
                    *bullets,
                ]
                entries.append("\n".join(line_block))
            return entries
        for project_selection in tailoring_strategy.prioritized_projects:
            for project in profile.projects:
                if project.name.lower() == project_selection.project_id.replace(
                    "_", " "
                ):
                    if project.name.lower() == "ai career agent":
                        bullets = [
                            (
                                "• Built a Python/FastAPI backend for local job "
                                "discovery, normalization, and application support "
                                "workflows."
                            ),
                            (
                                "• Stored and structured job and matching data with "
                                "PostgreSQL, SQLModel, and Alembic-backed database "
                                "workflows."
                            ),
                            (
                                "• Added CLI-driven service orchestration and "
                                "job-source integration logic to improve data "
                                "processing and candidate assistance."
                            ),
                            (
                                "• Verified system behavior with pytest and kept "
                                "the project consistent using Ruff and uv in a local "
                                "development workflow."
                            ),
                        ]
                    else:
                        bullets = []
                        for item in [
                            *project.responsibilities,
                            *project.achievements,
                        ]:
                            bullets.append(f"• {item}")
                        if not bullets and project.description:
                            bullets.append(f"• {project.description}")
                    line_block = [
                        f"{project.name}\t{project.status or 'Ongoing'}",
                        *bullets,
                    ]
                    entries.append("\n".join(line_block))
                    break
            else:
                entries.append(
                    f"{project_selection.project_id.replace('_', ' ').title()}\n"
                    f"• {project_selection.why_selected}"
                )
        return entries

    _SUMMARY_TECHNICAL_CATEGORIES = {
        SkillCategory.PROGRAMMING_LANGUAGE,
        SkillCategory.FRAMEWORK,
        SkillCategory.LIBRARY,
        SkillCategory.DATABASE,
        SkillCategory.API,
        SkillCategory.TESTING,
        SkillCategory.DEVOPS,
        SkillCategory.TOOLING,
        SkillCategory.FRONTEND,
        SkillCategory.BACKEND,
        SkillCategory.DATA,
    }

    @staticmethod
    def _build_summary(
        job_snapshot: JobSnapshot,
        master_profile: MasterCandidateProfile,
        tailoring_strategy: ResumeTailoringStrategy,
        document_plan: DocumentGenerationPlan,
    ) -> str:
        """Compose a vacancy-grounded summary from Task 1's ranked evidence.

        Candidate dimensions are derived only from the already vacancy-gated
        `select_candidate_evidence()` output -- never from CareerTrack alone --
        so the summary cannot leak an unrelated career family into an
        unfamiliar or hybrid vacancy.
        """
        selection = select_candidate_evidence(
            job_snapshot,
            master_profile,
            tailoring_strategy,
        )
        category_by_name = {
            skill.name: skill.category for skill in master_profile.skills
        }

        technical_skills = [
            item.skill
            for item in selection.selected_skills
            if category_by_name.get(item.skill)
            in DocumentGenerator._SUMMARY_TECHNICAL_CATEGORIES
        ]
        scientific_skills = [
            item.skill
            for item in selection.selected_skills
            if category_by_name.get(item.skill)
            in {SkillCategory.SCIENTIFIC, SkillCategory.LABORATORY}
        ]
        operations_skills = [
            item.skill
            for item in selection.selected_skills
            if category_by_name.get(item.skill) == SkillCategory.OPERATIONS
            and item.relevance == RelevanceCategory.transferable
        ]
        support_skills = [
            item.skill
            for item in selection.selected_skills
            if item.skill in {"Problem Solving", "Technical Documentation"}
            and item.relevance == RelevanceCategory.transferable
        ]
        has_masters_research = any(
            education.degree.lower().startswith("m.sc")
            for education in selection.selected_education
        )

        identity_parts: list[str] = []
        capability_sentences: list[str] = []

        if technical_skills:
            identity_parts.append("software engineering")
            testing_tools = {"pytest", "Testing and Debugging", "Ruff", "uv"}
            core_technologies = [
                skill for skill in technical_skills if skill not in testing_tools
            ]
            tech_preview = ", ".join(core_technologies[:3] or technical_skills[:3])
            pytest_clause = (
                ", validated with pytest"
                if any(skill in testing_tools for skill in technical_skills)
                else ""
            )
            capability_sentences.append(
                f"Built {tech_preview} through the AI Career Agent project (job "
                "ingestion, normalization, and persistence workflows) and "
                "project-based software engineering training with ALX Africa"
                f"{pytest_clause}."
            )

        if scientific_skills or has_masters_research:
            identity_parts.append("biomedical research")
            if scientific_skills:
                science_preview = ", ".join(scientific_skills[:2])
                capability_sentences.append(
                    f"Conducted Master's biomaterials research using "
                    f"{science_preview}, achieving a 7-fold performance "
                    "improvement and producing 4 technical reports."
                )
            else:
                capability_sentences.append(
                    "Conducted Master's biomaterials research, achieving a "
                    "7-fold performance improvement and producing 4 technical "
                    "reports."
                )

        if operations_skills:
            identity_parts.append("operational documentation")
            capability_sentences.append(
                "Maintained clinical laboratory records and reduced reporting "
                "discrepancies by 15% through consistent SOP adherence."
            )

        if support_skills:
            identity_parts.append("technical communication")
            capability_sentences.append(
                "Applied troubleshooting and clear technical documentation "
                "habits developed through project and training work."
            )

        if not identity_parts:
            return (
                "I bring project-based technical training through the AI "
                "Career Agent project and ALX Software Engineering coursework. "
                "This background offers a conservative, transferable "
                "foundation for the "
                f"{job_snapshot.job_title} role."
            )

        identity = " and ".join(identity_parts[:3])
        proof = " ".join(capability_sentences[:2])
        value_proposition = (
            "This combination supports contributing to the "
            f"{job_snapshot.job_title} role's technical and problem-solving "
            "requirements."
        )
        return (
            f"I am a candidate with {identity} experience. {proof} {value_proposition}"
        )

    @staticmethod
    def _build_provider_prompt(
        *,
        job_snapshot: JobSnapshot,
        master_profile: MasterCandidateProfile,
        tailoring_strategy: ResumeTailoringStrategy,
        document_plan: DocumentGenerationPlan,
        company_research: CompanyResearch | None,
    ) -> str:
        if company_research is not None:
            product_text = (
                ", ".join(company_research.products_services)
                if company_research.products_services
                else "Not available"
            )
            company_text = (
                f"Company name: {company_research.company_name}\n"
                f"Mission: {company_research.mission or 'Not available'}\n"
                f"Products: {product_text}\n"
            )
        else:
            company_text = (
                f"Company name: {job_snapshot.company}\n"
                "Company details not available.\n"
            )

        keyword_text = ", ".join(
            keyword.normalized_term for keyword in document_plan.keyword_plan
        )
        positioning_text = ", ".join(tailoring_strategy.role_positioning)
        return (
            "Write a concise, professional, vacancy-specific cover letter "
            "in plain text.\n"
            "Use only facts from the provided profile, plan, and company "
            "research.\n"
            "Do not invent education, employment, achievements, metrics, "
            "technologies, or company details.\n\n"
            f"Target role: {job_snapshot.job_title}\n"
            f"{company_text}"
            f"Profile summary: {master_profile.professional_summary}\n"
            f"Tailoring positioning: {positioning_text}\n"
            f"Relevant keywords: {keyword_text}\n"
            "Write 250-450 words and keep the letter direct, natural, and "
            "clear."
        )


__all__ = [
    "DocumentGenerator",
]
