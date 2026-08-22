"""Deterministic evidence and relevance filtering for D3.4."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from app.services.assistance.job_analysis import JobSnapshot, RequirementPriority
from app.services.assistance.profile import (
    CareerTrack,
    MasterCandidateProfile,
    SkillCategory,
)
from app.services.assistance.resume_tailoring_strategy import (
    MatchStrength,
    ResumeTailoringStrategy,
)

# Reuses the existing profile-dump presentation cap (see document_generator.py's
# prior final fallback) as the sufficiency threshold -- not a new arbitrary number.
_MIN_TECHNICAL_SKILL_TARGET = 6

_BUILD_STACK_CATEGORIES = {
    SkillCategory.FRAMEWORK,
    SkillCategory.DATABASE,
    SkillCategory.API,
    SkillCategory.BACKEND,
    SkillCategory.LIBRARY,
}
_SCIENTIFIC_CATEGORIES = {SkillCategory.SCIENTIFIC, SkillCategory.LABORATORY}
_LANGUAGE_ADJACENT = {
    SkillCategory.TOOLING,
    SkillCategory.DEVOPS,
    SkillCategory.TESTING,
}
_BUILD_STACK_ADJACENT = _BUILD_STACK_CATEGORIES | {
    SkillCategory.TOOLING,
    SkillCategory.DEVOPS,
    SkillCategory.TESTING,
}
_FRONTEND_ADJACENT = {SkillCategory.FRONTEND}
_TESTING_ADJACENT = {SkillCategory.TOOLING, SkillCategory.DEVOPS}
_DATA_ADJACENT = {SkillCategory.DATA}


class RelevanceCategory(str, Enum):
    """Deterministic relevance class for selected candidate evidence."""

    required_relevant = "required_relevant"
    preferred_relevant = "preferred_relevant"
    strongly_relevant = "strongly_relevant"
    moderately_relevant = "moderately_relevant"
    transferable = "transferable"
    low_relevance = "low_relevance"
    unsupported = "unsupported"


_DIRECT_RELEVANCE = {
    RelevanceCategory.required_relevant,
    RelevanceCategory.preferred_relevant,
    RelevanceCategory.strongly_relevant,
    RelevanceCategory.moderately_relevant,
}
_RELEVANCE_RANK = {
    RelevanceCategory.required_relevant: 0,
    RelevanceCategory.preferred_relevant: 1,
    RelevanceCategory.strongly_relevant: 2,
    RelevanceCategory.moderately_relevant: 3,
    RelevanceCategory.transferable: 4,
    RelevanceCategory.low_relevance: 5,
    RelevanceCategory.unsupported: 6,
}


class SelectedSkill(BaseModel):
    """Selected skill with provenance and relevance classification."""

    model_config = ConfigDict(extra="forbid")

    skill: str = Field(..., min_length=1)
    relevance: RelevanceCategory = Field(...)
    requirement_reference: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    reason: str = Field(..., min_length=1)
    category: RelevanceCategory = Field(...)


class SelectedExperience(BaseModel):
    """Selected experience item with requirement traceability."""

    model_config = ConfigDict(extra="forbid")

    experience_id: str = Field(..., min_length=1)
    organization: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    relevance: RelevanceCategory = Field(...)
    requirement_references: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    reason: str = Field(..., min_length=1)


class SelectedProject(BaseModel):
    """Selected project with provenance metadata."""

    model_config = ConfigDict(extra="forbid")

    project_id: str = Field(..., min_length=1)
    relevance: RelevanceCategory = Field(...)
    requirement_references: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    reason: str = Field(..., min_length=1)


class SelectedEducation(BaseModel):
    """Selected education entry with provenance metadata."""

    model_config = ConfigDict(extra="forbid")

    education_id: str = Field(..., min_length=1)
    institution: str = Field(..., min_length=1)
    degree: str = Field(..., min_length=1)
    relevance: RelevanceCategory = Field(...)
    requirement_references: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    reason: str = Field(..., min_length=1)


class EvidenceFilterSelection(BaseModel):
    """Structured evidence selection that feeds the D3.1 content model."""

    model_config = ConfigDict(extra="forbid")

    selected_skills: list[SelectedSkill] = Field(default_factory=list)
    selected_experiences: list[SelectedExperience] = Field(default_factory=list)
    selected_projects: list[SelectedProject] = Field(default_factory=list)
    selected_education: list[SelectedEducation] = Field(default_factory=list)
    excluded_requirements: list[str] = Field(default_factory=list)
    missing_requirements: list[str] = Field(default_factory=list)
    unknown_requirements: list[str] = Field(default_factory=list)


def _norm(value: str) -> str:
    return value.strip().lower()


def _candidate_skill_for_requirement(
    requirement_name: str,
    profile: MasterCandidateProfile,
) -> tuple[str | None, list[str]]:
    normalized = _norm(requirement_name)
    for skill in profile.skills:
        if _norm(skill.name) == normalized:
            return skill.name, skill.evidence_ids
        if any(_norm(alias) == normalized for alias in skill.aliases):
            return skill.name, skill.evidence_ids
    return None, []


def _transferable_skills_for_requirement(
    requirement_name: str,
    profile: MasterCandidateProfile,
    strategy: ResumeTailoringStrategy,
) -> list[tuple[str, list[str]]]:
    normalized = _norm(requirement_name)
    skill_names: list[str] = []

    if strategy.primary_track in {
        CareerTrack.CUSTOMER_SUPPORT,
        CareerTrack.TECHNICAL_SUPPORT,
    }:
        if any(term in normalized for term in {"support", "troubleshooting"}):
            skill_names.append("Problem Solving")
        if "communication" in normalized:
            skill_names.append("Technical Documentation")
    elif strategy.primary_track == CareerTrack.LOGISTICS_OPERATIONS and any(
        term in normalized for term in {"logistics", "coordination", "operations"}
    ):
        skill_names.extend(
            ["Data Entry", "Record Management", "Quality Control", "SOP Adherence"]
        )

    profile_skills = {skill.name: skill.evidence_ids for skill in profile.skills}
    return [
        (skill_name, list(profile_skills[skill_name]))
        for skill_name in skill_names
        if skill_name in profile_skills
    ]


def _requirement_priority_map(
    job_snapshot: JobSnapshot,
) -> dict[str, RequirementPriority]:
    mapping: dict[str, RequirementPriority] = {}
    for section_name in [
        "required_skills",
        "preferred_skills",
        "observed_skills",
        "required_qualifications",
        "preferred_qualifications",
        "observed_qualifications",
    ]:
        items = getattr(job_snapshot.requirements, section_name, [])
        for item in items:
            mapping[_norm(item.name)] = item.priority
    return mapping


def _classify_relevance(
    *,
    status: MatchStrength,
    priority: RequirementPriority | None,
) -> RelevanceCategory:
    if status in {MatchStrength.verified_match, MatchStrength.strong_match}:
        if priority == RequirementPriority.REQUIRED:
            return RelevanceCategory.required_relevant
        return RelevanceCategory.preferred_relevant
    if status == MatchStrength.partial_match:
        if priority == RequirementPriority.REQUIRED:
            return RelevanceCategory.moderately_relevant
        return RelevanceCategory.strongly_relevant
    if status == MatchStrength.transferable_match:
        return RelevanceCategory.transferable
    if status == MatchStrength.weak_match:
        return RelevanceCategory.low_relevance
    return RelevanceCategory.unsupported


def _selected_skill_records(
    job_snapshot: JobSnapshot,
    profile: MasterCandidateProfile,
    strategy: ResumeTailoringStrategy,
) -> tuple[list[SelectedSkill], list[str], list[str]]:
    priority_map = _requirement_priority_map(job_snapshot)
    groups: dict[str, SelectedSkill] = {}
    excluded: set[str] = set()
    missing: set[str] = set()

    for match in strategy.requirement_matches:
        requirement_name = match.requirement_name
        normalized = _norm(requirement_name)
        if match.status in {MatchStrength.missing, MatchStrength.unknown}:
            if match.status == MatchStrength.missing:
                missing.add(requirement_name)
            excluded.add(requirement_name)
            continue

        skill_name, evidence_ids = _candidate_skill_for_requirement(
            requirement_name, profile
        )
        candidate_skills = (
            [(skill_name, evidence_ids)]
            if skill_name is not None
            else _transferable_skills_for_requirement(
                requirement_name,
                profile,
                strategy,
            )
        )
        if not candidate_skills:
            excluded.add(requirement_name)
            continue

        if match.status in {MatchStrength.verified_match, MatchStrength.strong_match}:
            relevance = _classify_relevance(
                status=match.status,
                priority=priority_map.get(normalized),
            )
            reason = f"Verified profile evidence supports {skill_name} for this role."
        elif match.status == MatchStrength.partial_match:
            relevance = _classify_relevance(
                status=match.status,
                priority=priority_map.get(normalized),
            )
            reason = (
                "Partial evidence supports this requirement, but wording stays "
                "truthful and conservative."
            )
        elif match.status == MatchStrength.transferable_match:
            relevance = RelevanceCategory.transferable
            reason = (
                "Transferable evidence supports this requirement without implying "
                "direct experience."
            )
        else:
            relevance = RelevanceCategory.low_relevance
            reason = "Low-evidence guidance remains conservative and role-aligned."

        for skill_name, skill_evidence_ids in candidate_skills:
            existing = groups.get(skill_name.lower())
            if existing is None:
                groups[skill_name.lower()] = SelectedSkill(
                    skill=skill_name,
                    relevance=relevance,
                    requirement_reference=requirement_name,
                    evidence_ids=list(dict.fromkeys(skill_evidence_ids)),
                    reason=reason,
                    category=relevance,
                )
            else:
                existing.evidence_ids = list(
                    dict.fromkeys(existing.evidence_ids + skill_evidence_ids)
                )
                existing.requirement_reference = (
                    existing.requirement_reference or requirement_name
                )
                if relevance in {
                    RelevanceCategory.required_relevant,
                    RelevanceCategory.preferred_relevant,
                }:
                    existing.relevance = relevance
                    existing.category = relevance

    ordered = sorted(
        groups.values(),
        key=lambda item: (
            {
                RelevanceCategory.required_relevant: 0,
                RelevanceCategory.preferred_relevant: 1,
                RelevanceCategory.strongly_relevant: 2,
                RelevanceCategory.moderately_relevant: 3,
                RelevanceCategory.transferable: 4,
                RelevanceCategory.low_relevance: 5,
                RelevanceCategory.unsupported: 6,
            }.get(item.relevance, 99),
            item.skill.lower(),
        ),
    )
    return ordered, sorted(excluded), sorted(missing)


def _experience_relevance(
    experience: object,
    strategy: ResumeTailoringStrategy,
) -> RelevanceCategory:
    if strategy.primary_track in {
        CareerTrack.CUSTOMER_SUPPORT,
        CareerTrack.TECHNICAL_SUPPORT,
    }:
        return RelevanceCategory.transferable
    if strategy.primary_track in {
        CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
        CareerTrack.SOFTWARE_ENGINEERING,
        CareerTrack.QA_TESTING,
    }:
        return RelevanceCategory.required_relevant
    if strategy.primary_track in {
        CareerTrack.BIOMEDICAL_ENGINEERING,
        CareerTrack.LABORATORY_BIOTECH,
        CareerTrack.QUALITY_OPERATIONS,
    }:
        return RelevanceCategory.required_relevant
    return RelevanceCategory.moderately_relevant


def _selected_experience_records(
    profile: MasterCandidateProfile,
    strategy: ResumeTailoringStrategy,
) -> list[SelectedExperience]:
    selected: list[SelectedExperience] = []
    seen: set[str] = set()
    for selection in strategy.prioritized_experience:
        match = next(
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
        if match is None or match.organization in seen:
            continue
        seen.add(match.organization)
        selected.append(
            SelectedExperience(
                experience_id=match.source or match.organization,
                organization=match.organization,
                title=match.title,
                relevance=_experience_relevance(match, strategy),
                requirement_references=[],
                evidence_ids=list(dict.fromkeys(match.evidence_ids)),
                reason=selection.why_selected,
            )
        )

    if selected:
        return selected

    relevant_experiences = []
    for experience in profile.experience:
        normalized_terms = " ".join(experience.skills).lower()
        support_signals = {
            "support",
            "troubleshooting",
            "technical communication",
            "documentation",
            "communication",
        }
        if strategy.primary_track in {
            CareerTrack.CUSTOMER_SUPPORT,
            CareerTrack.TECHNICAL_SUPPORT,
        } and (
            any(signal in normalized_terms for signal in support_signals)
            or "technical project" in experience.organization.lower()
            or "alx" in experience.organization.lower()
        ):
            relevant_experiences.append(experience)

    for experience in relevant_experiences[:2]:
        selected.append(
            SelectedExperience(
                experience_id=experience.source or experience.organization,
                organization=experience.organization,
                title=experience.title,
                relevance=_experience_relevance(experience, strategy),
                requirement_references=[],
                evidence_ids=list(dict.fromkeys(experience.evidence_ids)),
                reason=(
                    "Fallback selection keeps the strongest role-aligned "
                    "evidence when the strategy offers no exact organization "
                    "match."
                ),
            )
        )
    return selected


def _selected_project_records(
    profile: MasterCandidateProfile,
    strategy: ResumeTailoringStrategy,
) -> list[SelectedProject]:
    selected: list[SelectedProject] = []
    seen: set[str] = set()
    for selection in strategy.prioritized_projects:
        match = next(
            (
                project
                for project in profile.projects
                if (
                    project.name.lower() == selection.project_id.replace("_", " ")
                    or selection.project_id in project.evidence_ids
                )
            ),
            None,
        )
        if match is None or match.name in seen:
            continue
        seen.add(match.name)
        selected.append(
            SelectedProject(
                project_id=match.name,
                relevance=RelevanceCategory.required_relevant,
                requirement_references=[],
                evidence_ids=list(dict.fromkeys(match.evidence_ids)),
                reason=selection.why_selected,
            )
        )
    return selected


def _selected_education_records(
    profile: MasterCandidateProfile,
    strategy: ResumeTailoringStrategy,
) -> list[SelectedEducation]:
    selections: list[SelectedEducation] = []
    primary = strategy.primary_track
    for education in profile.education:
        if primary in {
            CareerTrack.BIOMEDICAL_ENGINEERING,
            CareerTrack.LABORATORY_BIOTECH,
        }:
            if (
                education.degree.lower().startswith("m.sc")
                or "biomedical" in education.field_of_study.lower()
            ):
                selections.append(
                    SelectedEducation(
                        education_id=education.evidence_ids[0]
                        if education.evidence_ids
                        else education.degree,
                        institution=education.institution,
                        degree=education.degree,
                        relevance=RelevanceCategory.required_relevant,
                        requirement_references=[],
                        evidence_ids=list(dict.fromkeys(education.evidence_ids)),
                        reason="Education is role-relevant to the target career track.",
                    )
                )
        elif education.degree.lower().startswith("b.sc") and primary not in {
            CareerTrack.LOGISTICS_OPERATIONS,
            CareerTrack.CUSTOMER_SUPPORT,
        }:
            selections.append(
                SelectedEducation(
                    education_id=education.evidence_ids[0]
                    if education.evidence_ids
                    else education.degree,
                    institution=education.institution,
                    degree=education.degree,
                    relevance=RelevanceCategory.moderately_relevant,
                    requirement_references=[],
                    evidence_ids=list(dict.fromkeys(education.evidence_ids)),
                    reason=(
                        "Education provides a relevant academic foundation for "
                        "the role."
                    ),
                )
            )
    return selections


def _lab_signal_active(strategy: ResumeTailoringStrategy) -> bool:
    """Reuse the existing biomedical/laboratory match bucket as a lab signal."""
    return any(
        match.status == MatchStrength.strong_match and match.category == "experience"
        for match in strategy.requirement_matches
    )


def _augment_with_relevant_verified_skills(
    selected: list[SelectedSkill],
    profile: MasterCandidateProfile,
    strategy: ResumeTailoringStrategy,
) -> list[SelectedSkill]:
    """Backfill verified technical/scientific evidence when direct matches are sparse.

    Augmentation is gated strictly by vacancy-derived signals already produced by
    direct requirement matches (or the existing biomedical/laboratory bucket) --
    never by CareerTrack membership alone. A skill category only becomes eligible
    if the vacancy itself already produced a direct match in that same or an
    adjacent evidenced family.
    """
    category_by_name = {skill.name: skill.category for skill in profile.skills}
    direct_categories = {
        category_by_name[item.skill]
        for item in selected
        if item.skill in category_by_name and item.relevance in _DIRECT_RELEVANCE
    }

    allowed: set[SkillCategory] = set()
    if SkillCategory.PROGRAMMING_LANGUAGE in direct_categories:
        allowed |= _LANGUAGE_ADJACENT
    if direct_categories & _BUILD_STACK_CATEGORIES:
        allowed |= _BUILD_STACK_ADJACENT
    if SkillCategory.FRONTEND in direct_categories:
        allowed |= _FRONTEND_ADJACENT
    if SkillCategory.TESTING in direct_categories:
        allowed |= _TESTING_ADJACENT
    if SkillCategory.DATA in direct_categories:
        allowed |= _DATA_ADJACENT
    if direct_categories & _SCIENTIFIC_CATEGORIES or _lab_signal_active(strategy):
        allowed |= _SCIENTIFIC_CATEGORIES

    if not allowed:
        return selected

    non_soft_count = sum(
        1
        for item in selected
        if category_by_name.get(item.skill) != SkillCategory.SOFT_SKILL
    )
    if non_soft_count >= _MIN_TECHNICAL_SKILL_TARGET:
        return selected

    existing_names = {item.skill.lower() for item in selected}
    candidates = sorted(
        (
            skill
            for skill in profile.skills
            if skill.category in allowed
            and skill.name.lower() not in existing_names
            and any(evidence_id.strip() for evidence_id in skill.evidence_ids)
        ),
        key=lambda skill: (skill.category not in direct_categories, skill.name),
    )

    augmented = list(selected)
    for skill in candidates:
        if non_soft_count >= _MIN_TECHNICAL_SKILL_TARGET:
            break
        augmented.append(
            SelectedSkill(
                skill=skill.name,
                relevance=RelevanceCategory.transferable,
                requirement_reference=None,
                evidence_ids=list(
                    dict.fromkeys(
                        evidence_id
                        for evidence_id in skill.evidence_ids
                        if evidence_id.strip()
                    )
                ),
                reason=(
                    "Verified profile evidence in the same technical/scientific "
                    "family as directly matched vacancy requirements."
                ),
                category=RelevanceCategory.transferable,
            )
        )
        non_soft_count += 1
    return augmented


def _cap_soft_skills(
    selected: list[SelectedSkill],
    profile: MasterCandidateProfile,
) -> list[SelectedSkill]:
    """Prevent soft skills from dominating the technical skills selection.

    Only caps soft skills that arrived as bare direct catalog matches on generic
    requirement wording. Deliberately curated transferable soft-skill mappings
    (e.g. the existing support/operations bundles) are already intentionally
    scoped and remain untouched.
    """
    category_by_name = {skill.name: skill.category for skill in profile.skills}
    direct_soft_items = [
        item
        for item in selected
        if category_by_name.get(item.skill) == SkillCategory.SOFT_SKILL
        and item.relevance in _DIRECT_RELEVANCE
    ]
    if len(direct_soft_items) <= 1:
        return selected

    best = min(
        direct_soft_items,
        key=lambda item: (_RELEVANCE_RANK.get(item.relevance, 99), item.skill.lower()),
    )
    dropped = {item.skill.lower() for item in direct_soft_items if item is not best}
    return [item for item in selected if item.skill.lower() not in dropped]


def select_candidate_evidence(
    job_snapshot: JobSnapshot,
    profile: MasterCandidateProfile,
    strategy: ResumeTailoringStrategy,
) -> EvidenceFilterSelection:
    """Select only relevant candidate evidence for a specific application."""

    selected_skills, excluded_requirements, missing_requirements = (
        _selected_skill_records(
            job_snapshot,
            profile,
            strategy,
        )
    )
    selected_skills = _augment_with_relevant_verified_skills(
        selected_skills, profile, strategy
    )
    selected_skills = _cap_soft_skills(selected_skills, profile)
    selected_skills = sorted(
        selected_skills,
        key=lambda item: (
            _RELEVANCE_RANK.get(item.relevance, 99),
            item.skill.lower(),
        ),
    )
    return EvidenceFilterSelection(
        selected_skills=selected_skills,
        selected_experiences=_selected_experience_records(profile, strategy),
        selected_projects=_selected_project_records(profile, strategy),
        selected_education=_selected_education_records(profile, strategy),
        excluded_requirements=sorted(set(excluded_requirements)),
        missing_requirements=sorted(set(missing_requirements)),
        unknown_requirements=sorted(
            set(
                item.requirement_name
                for item in strategy.requirement_matches
                if item.status == MatchStrength.unknown
            )
        ),
    )


__all__ = [
    "EvidenceFilterSelection",
    "RelevanceCategory",
    "SelectedEducation",
    "SelectedExperience",
    "SelectedProject",
    "SelectedSkill",
    "select_candidate_evidence",
]
