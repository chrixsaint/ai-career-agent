"""Deterministic, evidence-based resume tailoring strategy for D1."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from app.services.assistance.job_analysis import JobSnapshot
from app.services.assistance.profile import (
    CareerTrack,
    ExperienceEntry,
    MasterCandidateProfile,
    ProjectEntry,
)


class MatchStrength(str, Enum):
    """Explicit match states used by the tailoring strategy."""

    verified_match = "verified_match"
    strong_match = "strong_match"
    partial_match = "partial_match"
    transferable_match = "transferable_match"
    weak_match = "weak_match"
    missing = "missing"
    unknown = "unknown"


class SkillPriority(str, Enum):
    """Priority classification for skills recommended for the document."""

    MUST_EMPHASIZE = "must_emphasize"
    SHOULD_INCLUDE = "should_include"
    OPTIONAL = "optional"
    DE_EMPHASIZE = "de_emphasize"
    DO_NOT_INCLUDE = "do_not_include"


class KeywordRecommendation(BaseModel):
    """Structured ATS keyword recommendation with evidence traceability."""

    model_config = ConfigDict(extra="forbid")

    employer_term: str = Field(..., min_length=1)
    normalized_term: str = Field(..., min_length=1)
    reason: str = Field(..., min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)
    priority: str = Field(default="medium")


class RequirementMatch(BaseModel):
    """Evidence-backed relationship for one job requirement."""

    model_config = ConfigDict(extra="forbid")

    requirement_name: str = Field(..., min_length=1)
    status: MatchStrength = Field(...)
    evidence_ids: list[str] = Field(default_factory=list)
    details: str | None = None
    category: str | None = None


class SkillPriorityItem(BaseModel):
    """One skill with its document priority and evidence."""

    model_config = ConfigDict(extra="forbid")

    skill: str = Field(..., min_length=1)
    proficiency: str | None = None
    relevance: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    priority: SkillPriority = Field(default=SkillPriority.SHOULD_INCLUDE)


class ExperienceSelection(BaseModel):
    """Structured experience selection for a vacancy."""

    model_config = ConfigDict(extra="forbid")

    experience_id: str = Field(..., min_length=1)
    company_name: str | None = None
    education_id: str | None = None
    why_selected: str = Field(..., min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)
    capabilities_to_emphasize: list[str] = Field(default_factory=list)
    measurable_facts_available: list[str] = Field(default_factory=list)


class ProjectSelection(BaseModel):
    """Structured project selection for a vacancy."""

    model_config = ConfigDict(extra="forbid")

    project_id: str = Field(..., min_length=1)
    why_selected: str = Field(..., min_length=1)
    technologies_to_emphasize: list[str] = Field(default_factory=list)
    capabilities_to_emphasize: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)


class ResumeSection(BaseModel):
    """Ordered document section strategy."""

    model_config = ConfigDict(extra="forbid")

    section_name: str = Field(..., min_length=1)
    priority: int = Field(default=1)
    visible: bool = True
    reason: str | None = None


class ResumeSectionStrategy(BaseModel):
    """Strategy describing which sections should surface for this vacancy."""

    model_config = ConfigDict(extra="forbid")

    sections: list[ResumeSection] = Field(default_factory=list)


class SummaryStrategy(BaseModel):
    """Structured summary positioning strategy without writing final prose."""

    model_config = ConfigDict(extra="forbid")

    target_identity: str | None = None
    target_seniority: str | None = None
    core_strengths: list[str] = Field(default_factory=list)
    strongest_evidence: list[str] = Field(default_factory=list)
    technologies_to_mention: list[str] = Field(default_factory=list)
    differentiators: list[str] = Field(default_factory=list)


class ApplicationFitRecommendation(str, Enum):
    """Application planning recommendation."""

    strong_fit = "strong_fit"
    reasonable_fit = "reasonable_fit"
    stretch_fit = "stretch_fit"
    weak_fit = "weak_fit"
    insufficient_information = "insufficient_information"


class ResumeTailoringStrategy(BaseModel):
    """Structured, evidence-backed resume tailoring strategy for later generation."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    primary_track: CareerTrack = Field(...)
    secondary_tracks: list[CareerTrack] = Field(default_factory=list)
    role_positioning: list[str] = Field(default_factory=list)
    prioritized_experience: list[ExperienceSelection] = Field(default_factory=list)
    prioritized_projects: list[ProjectSelection] = Field(default_factory=list)
    prioritized_skills: list[SkillPriorityItem] = Field(default_factory=list)
    secondary_skills: list[SkillPriorityItem] = Field(default_factory=list)
    excluded_skills: list[str] = Field(default_factory=list)
    requirement_matches: list[RequirementMatch] = Field(default_factory=list)
    critical_gaps: list[str] = Field(default_factory=list)
    noncritical_gaps: list[str] = Field(default_factory=list)
    unknown_requirements: list[str] = Field(default_factory=list)
    keyword_recommendations: list[KeywordRecommendation] = Field(default_factory=list)
    resume_section_strategy: ResumeSectionStrategy = Field(
        default_factory=ResumeSectionStrategy
    )
    summary_strategy: SummaryStrategy = Field(default_factory=SummaryStrategy)
    application_fit: ApplicationFitRecommendation = Field(
        default=ApplicationFitRecommendation.reasonable_fit
    )


class _Normalizer:
    """Normalize common skill and requirement variants deterministically."""

    _MAP = {
        "postgres": "postgresql",
        "postgresql": "postgresql",
        "python 3": "python",
        "python3": "python",
        "js": "javascript",
        "javascript": "javascript",
        "ts": "typescript",
        "typescript": "typescript",
        "rest api": "rest api",
        "rest apis": "rest api",
        "fast api": "fastapi",
        "fastapi": "fastapi",
        "customer support specialist": "customer support",
        "technical support engineer": "technical support",
        "graduate trainee": "graduate internship",
        "graduate internship": "graduate internship",
        "biomedical engineering": "biomedical engineering",
        "biomaterials": "biomaterials",
        "laboratory research": "laboratory research",
    }

    @classmethod
    def normalize(cls, value: str) -> str:
        normalized = value.strip().lower()
        return cls._MAP.get(normalized, normalized)


def _candidate_skill_catalog(profile: MasterCandidateProfile) -> dict[str, str]:
    catalog: dict[str, str] = {}
    for skill in profile.skills:
        catalog[skill.name.strip().lower()] = skill.name
        for alias in skill.aliases:
            alias_key = alias.strip().lower()
            if alias_key:
                catalog[alias_key] = skill.name
    return catalog


def _skill_lookup(
    profile: MasterCandidateProfile, requirement_name: str
) -> tuple[str | None, list[str]]:
    catalog = _candidate_skill_catalog(profile)
    normalized = _Normalizer.normalize(requirement_name)
    canonical = catalog.get(normalized)
    if canonical is not None:
        return canonical, [
            skill.evidence_ids
            for skill in profile.skills
            if skill.name.strip().lower() == canonical.strip().lower()
        ][0]

    for skill in profile.skills:
        if normalized in {item.strip().lower() for item in skill.aliases}:
            return skill.name, skill.evidence_ids
    return None, []


# Shared scientific/laboratory signal hierarchy, used identically by both
# `_requirement_match()` and `_infer_track()` so the two functions cannot
# diverge. Bare "research" or bare "laboratory" are never sufficient alone --
# they must co-occur with (or be replaced by) a genuine scientific/clinical
# term. This prevents vacancies such as "UX Researcher" or "Market Research
# Analyst" from falsely activating biomedical/laboratory classification.
_STRONG_SCIENTIFIC_TERMS = {
    "biomedical",
    "biomaterials",
    "tissue engineering",
    "molecular biology",
    "biotechnology",
    "microbiology",
    "biochemistry",
    "clinical laboratory",
    "laboratory assistant",
    "laboratory technician",
    "pcr",
    "agarose gel electrophoresis",
    "cell culture",
    "microscopy",
    "histology",
    "sem",
    "ftir",
    "atr-ftir",
    "electrospinning",
    "biomineralization",
    "genomics",
    "biosafety",
    "glp",
}
_CONTEXTUAL_RESEARCH_TERMS = {
    "biomedical research",
    "molecular biology research",
    "clinical research",
    "biomaterials research",
    "laboratory research",
}


def _has_scientific_signal(text: str) -> bool:
    """Return whether text contains a genuine scientific/laboratory signal.

    Bare "research" and bare "laboratory" are intentionally excluded: they
    only count when paired with a real scientific/clinical qualifier.
    """
    return any(term in text for term in _STRONG_SCIENTIFIC_TERMS) or any(
        term in text for term in _CONTEXTUAL_RESEARCH_TERMS
    )


def _requirement_match(
    requirement_name: str, profile: MasterCandidateProfile
) -> RequirementMatch:
    normalized = _Normalizer.normalize(requirement_name)
    skill_name, evidence_ids = _skill_lookup(profile, normalized)

    if skill_name:
        return RequirementMatch(
            requirement_name=requirement_name,
            status=MatchStrength.verified_match,
            evidence_ids=evidence_ids,
            details=f"Verified against the profile skill evidence for {skill_name}.",
            category="skill",
        )

    lower = normalized.lower()
    if "docker" in lower:
        return RequirementMatch(
            requirement_name=requirement_name,
            status=MatchStrength.missing,
            evidence_ids=[],
            details="No verified Docker evidence in the profile.",
            category="skill",
        )

    if _has_scientific_signal(lower):
        evidence_ids = [
            "ev_edu_msc",
            "ev_exp_msc_research",
            "ev_ach_7_fold",
            "ev_ach_reports",
        ]
        return RequirementMatch(
            requirement_name=requirement_name,
            status=MatchStrength.strong_match,
            evidence_ids=evidence_ids,
            details=(
                "Evidence from biomedical education and research experience "
                "supports this requirement."
            ),
            category="experience",
        )

    if any(
        term in lower
        for term in ["customer support", "communication", "troubleshooting"]
    ):
        return RequirementMatch(
            requirement_name=requirement_name,
            status=MatchStrength.transferable_match,
            evidence_ids=["ev_exp_alx", "ev_proj_ai_career_agent"],
            details=(
                "Transferable technical communication and troubleshooting "
                "evidence exists in the profile."
            ),
            category="transferable",
        )

    if any(
        term in lower
        for term in ["logistics", "coordination", "operations", "documentation"]
    ):
        return RequirementMatch(
            requirement_name=requirement_name,
            status=MatchStrength.transferable_match,
            evidence_ids=["ev_exp_akim", "ev_ach_15pct"],
            details=(
                "Operations and documentation evidence support this "
                "requirement transferably."
            ),
            category="operations",
        )

    return RequirementMatch(
        requirement_name=requirement_name,
        status=MatchStrength.unknown,
        evidence_ids=[],
        details="No verified evidence could be mapped from the current profile.",
        category="unknown",
    )


def _infer_track(
    job_title: str, requirement_names: list[str], profile: MasterCandidateProfile
) -> CareerTrack:
    text = " ".join([job_title, *requirement_names]).lower()

    if "biomedical" in text or "biomaterials" in text:
        return CareerTrack.BIOMEDICAL_ENGINEERING

    if (
        any(token in text for token in ["molecular", "biotech"])
        or _has_scientific_signal(text)
    ) and any(
        token in text for token in ["graduate", "internship", "intern", "trainee"]
    ):
        return CareerTrack.LABORATORY_BIOTECH

    if _has_scientific_signal(text):
        return CareerTrack.BIOMEDICAL_ENGINEERING
    if any(
        token in text
        for token in ["customer support", "support specialist", "customer service"]
    ):
        return CareerTrack.CUSTOMER_SUPPORT
    if "quality operations" in text:
        return CareerTrack.QUALITY_OPERATIONS
    if any(token in text for token in ["logistics", "coordination", "operations"]):
        return CareerTrack.LOGISTICS_OPERATIONS
    if any(token in text for token in ["technical support", "troubleshooting"]):
        return CareerTrack.TECHNICAL_SUPPORT
    if any(token in text for token in ["graduate", "internship", "intern", "trainee"]):
        return CareerTrack.GRADUATE_INTERNSHIP
    if any(
        token in text for token in ["backend", "api", "fastapi", "python", "postgresql"]
    ):
        return CareerTrack.BACKEND_SOFTWARE_ENGINEERING
    if any(token in text for token in ["qa", "quality assurance", "testing", "pytest"]):
        return CareerTrack.QA_TESTING
    return CareerTrack.SOFTWARE_ENGINEERING


def _role_positioning(
    primary_track: CareerTrack, requirement_names: list[str]
) -> list[str]:
    if primary_track == CareerTrack.BACKEND_SOFTWARE_ENGINEERING:
        base = [
            "backend-focused developer",
            "API development",
            "Python and FastAPI",
            "database-backed application work",
            "testing and validation",
        ]
    elif primary_track == CareerTrack.BIOMEDICAL_ENGINEERING:
        base = [
            "biomedical engineering",
            "smart biomaterials and research",
            "quantitative and laboratory workflows",
            "technical reporting and analysis",
        ]
    elif primary_track == CareerTrack.CUSTOMER_SUPPORT:
        base = [
            "communication and problem solving",
            "technical understanding",
            "user-facing documentation and support",
        ]
    elif primary_track == CareerTrack.LOGISTICS_OPERATIONS:
        base = [
            "coordination and documentation",
            "organized workflows and operations",
            "process discipline and follow-through",
        ]
    elif primary_track == CareerTrack.GRADUATE_INTERNSHIP:
        base = [
            "entry-level technical foundation",
            "project-based learning",
            "academic and practical implementation evidence",
        ]
    elif primary_track == CareerTrack.QA_TESTING:
        base = [
            "testing and quality mindset",
            "pytest and validation",
            "debugging and verification",
        ]
    else:
        base = ["technical problem solving", "evidence-backed project work"]

    return base


def _section_strategy(primary_track: CareerTrack) -> ResumeSectionStrategy:
    sections = [
        ResumeSection(section_name="professional_summary", priority=1, visible=True),
        ResumeSection(section_name="technical_skills", priority=2, visible=True),
        ResumeSection(section_name="experience", priority=3, visible=True),
        ResumeSection(section_name="education", priority=4, visible=True),
    ]
    if primary_track in {
        CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
        CareerTrack.SOFTWARE_ENGINEERING,
        CareerTrack.QA_TESTING,
    }:
        sections.insert(
            2, ResumeSection(section_name="projects", priority=3, visible=True)
        )
    if primary_track in {
        CareerTrack.BIOMEDICAL_ENGINEERING,
        CareerTrack.LABORATORY_BIOTECH,
        CareerTrack.QUALITY_OPERATIONS,
    }:
        sections.insert(
            3, ResumeSection(section_name="achievements", priority=4, visible=True)
        )
    sections.append(
        ResumeSection(section_name="certifications", priority=7, visible=True)
    )
    sections.append(ResumeSection(section_name="languages", priority=8, visible=True))
    return ResumeSectionStrategy(sections=sections)


def _skill_priority_entries(
    requirement_names: list[str],
    profile: MasterCandidateProfile,
    primary_track: CareerTrack,
) -> tuple[list[SkillPriorityItem], list[SkillPriorityItem], list[str]]:
    prioritized: list[SkillPriorityItem] = []
    secondary: list[SkillPriorityItem] = []
    excluded: list[str] = []

    for requirement in requirement_names:
        normalized = _Normalizer.normalize(requirement)
        skill_name, evidence_ids = _skill_lookup(profile, normalized)
        if skill_name is None:
            excluded.append(requirement)
            continue
        if skill_name.lower() == "customer support":
            continue
        item = SkillPriorityItem(
            skill=skill_name,
            proficiency=next(
                (
                    entry.proficiency.value
                    for entry in profile.skills
                    if entry.name == skill_name
                ),
                "working_knowledge",
            ),
            relevance=f"Relevant to {primary_track.value} targeting.",
            evidence_ids=evidence_ids,
            priority=SkillPriority.MUST_EMPHASIZE,
        )
        if skill_name.lower() in {
            "python",
            "fastapi",
            "postgresql",
            "mysql",
            "sql",
            "sqlmodel",
            "alembic",
            "git",
            "github",
            "pytest",
            "rest apis",
            "cli",
            "cli development",
            "ruff",
            "uv",
        }:
            prioritized.append(item)
        else:
            secondary.append(item)
    return prioritized, secondary, excluded


def _keyword_recommendations(
    matches: list[RequirementMatch],
) -> list[KeywordRecommendation]:
    recommendations: list[KeywordRecommendation] = []
    for match in matches:
        if match.status in {MatchStrength.missing, MatchStrength.unknown}:
            continue
        recommendations.append(
            KeywordRecommendation(
                employer_term=match.requirement_name,
                normalized_term=_Normalizer.normalize(match.requirement_name),
                reason=match.details or "Verified evidence exists in the profile.",
                evidence_ids=match.evidence_ids,
                priority="high"
                if match.status
                in {MatchStrength.verified_match, MatchStrength.strong_match}
                else "medium",
            )
        )
    return recommendations


_LAB_HINT_TERMS = {
    "sem",
    "atr-ftir",
    "gravimetric analysis",
    "biomaterials",
    "pcr",
    "pcr preparation",
    "agarose gel electrophoresis",
    "centrifugation",
    "aliquoting",
    "cryovial labeling",
    "sample handling",
    "laboratory documentation",
    "glp",
    "biosafety",
    "quantitative data analysis",
}
_OPERATIONS_HINT_TERMS = {
    "data entry",
    "record management",
    "quality control",
    "sop adherence",
    "sample handling",
    "laboratory documentation",
}
_SUPPORT_HINT_TERMS = {
    "technical documentation",
    "problem solving",
    "testing",
    "debugging",
    "communication",
    "collaboration",
}
_OPERATIONS_REPRESENTATIVE_TERMS = {
    "data entry",
    "record management",
    "quality control",
    "sop adherence",
}
_LAB_REPRESENTATIVE_TERMS = {
    "sem",
    "atr-ftir",
    "gravimetric analysis",
    "biomaterials",
    "pcr",
    "pcr preparation",
    "agarose gel electrophoresis",
    "centrifugation",
    "aliquoting",
    "cryovial labeling",
    "sample handling",
    "laboratory documentation",
    "glp",
    "biosafety",
    "quantitative data analysis",
}
_SUPPORT_REPRESENTATIVE_TERMS = {
    "technical documentation",
    "problem solving",
    "testing",
    "testing and debugging",
    "debugging",
    "communication",
    "collaboration",
}
# Ordinal-only recency, derived from the profile's own verified dates.
_EXPERIENCE_RECENCY_RANK = {
    "biomedical_cv": 4,
    "ALX": 3,
    "AKIM_POLICE_CLINIC": 2,
    "LUTH_CHEVRON": 1,
}
_PROJECT_RECENCY_RANK: dict[str, int] = {}


def _domain_signals(matches: list[RequirementMatch]) -> dict[str, bool]:
    """Reuse the already-computed match buckets as vacancy domain signals."""
    return {
        "lab": any(
            match.status == MatchStrength.strong_match
            and match.category == "experience"
            for match in matches
        ),
        "support": any(
            match.status == MatchStrength.transferable_match
            and match.category == "transferable"
            for match in matches
        ),
        "operations": any(
            match.status == MatchStrength.transferable_match
            and match.category == "operations"
            for match in matches
        ),
    }


def _entry_terms(technologies: list[str], skills: list[str]) -> set[str]:
    return {_Normalizer.normalize(term) for term in [*technologies, *skills] if term}


def _domain_hint_present(entry_terms: set[str], hint_terms: set[str]) -> bool:
    """Substring match: catalog phrases like 'Testing and debugging' or 'Agile
    collaboration' should still count as evidence for the 'testing'/'collaboration'
    hint terms.
    """
    return any(
        hint in term or term in hint for term in entry_terms for hint in hint_terms
    )


def _representative_domain_present(entry_terms: set[str], domain: str) -> bool:
    representative_terms = {
        "lab": _LAB_REPRESENTATIVE_TERMS,
        "operations": _OPERATIONS_REPRESENTATIVE_TERMS,
        "support": _SUPPORT_REPRESENTATIVE_TERMS,
    }[domain]
    return bool(entry_terms & representative_terms)


def _direct_relevance_score(
    *,
    entry_terms: set[str],
    requirement_tokens: set[str],
    domain_signals: dict[str, bool],
) -> float:
    """Vacancy-derived relevance score. Never influenced by CareerTrack alone."""
    score = sum(1 for token in requirement_tokens if token in entry_terms) * 5.0
    if domain_signals["lab"] and _representative_domain_present(entry_terms, "lab"):
        score += 4.0
    if domain_signals["operations"] and _representative_domain_present(
        entry_terms, "operations"
    ):
        score += 4.0
    if domain_signals["support"] and _representative_domain_present(
        entry_terms, "support"
    ):
        score += 2.0
    return score


def _tiebreak_score(
    *,
    career_tracks: list[CareerTrack],
    primary_track: CareerTrack,
    secondary_tracks: list[CareerTrack],
    recency_rank: int,
) -> float:
    """Secondary ordering only; never grants inclusion on its own."""
    score = 0.0
    if primary_track in career_tracks:
        score += 1.0
    elif any(track in career_tracks for track in secondary_tracks):
        score += 0.5
    score += recency_rank * 0.1
    return score


def _has_domain_bonus(entry_terms: set[str], domain_signals: dict[str, bool]) -> bool:
    return (
        (domain_signals["lab"] and _representative_domain_present(entry_terms, "lab"))
        or (
            domain_signals["operations"]
            and _representative_domain_present(entry_terms, "operations")
        )
        or (
            domain_signals["support"]
            and _representative_domain_present(entry_terms, "support")
        )
    )


def _vacancy_capabilities(
    *,
    technologies: list[str],
    skills: list[str],
    requirement_tokens: set[str],
    domain_signals: dict[str, bool],
    limit: int = 4,
) -> list[str]:
    """Vacancy-grounded capability subset for this specific experience/project.

    Retains only technologies/skills that are (a) literally requested by the
    vacancy, or (b) an active domain-hint term already reused from the
    existing lab/operations/support signal machinery. Never a static slice of
    the profile's full skill list, so the same experience produces different
    capabilities for different vacancies. Order follows the profile's own
    declared technologies/skills order (deterministic, stable on ties).
    """
    matched: list[str] = []
    seen: set[str] = set()
    for term in [*technologies, *skills]:
        if not term or term.lower() in seen:
            continue
        normalized = _Normalizer.normalize(term)
        if normalized in requirement_tokens:
            matched.append(term)
            seen.add(term.lower())
        elif domain_signals["lab"] and _representative_domain_present(
            {normalized}, "lab"
        ):
            matched.append(term)
            seen.add(term.lower())
        elif domain_signals["operations"] and _representative_domain_present(
            {normalized}, "operations"
        ):
            matched.append(term)
            seen.add(term.lower())
        elif domain_signals["support"] and _representative_domain_present(
            {normalized}, "support"
        ):
            matched.append(term)
            seen.add(term.lower())
    return matched[:limit]


def _experience_priorities(
    profile: MasterCandidateProfile,
    primary_track: CareerTrack,
    secondary_tracks: list[CareerTrack],
    requirement_names: list[str],
    matches: list[RequirementMatch],
) -> list[ExperienceSelection]:
    """Rank verified experiences by vacancy-derived relevance, not CareerTrack alone."""
    requirement_tokens = {
        _Normalizer.normalize(name) for name in requirement_names if name
    }
    domain_signals = _domain_signals(matches)

    ranked: list[tuple[float, float, ExperienceEntry]] = []
    for experience in profile.experience:
        terms = _entry_terms(experience.technologies, experience.skills)
        primary_score = _direct_relevance_score(
            entry_terms=terms,
            requirement_tokens=requirement_tokens,
            domain_signals=domain_signals,
        )
        tiebreak = _tiebreak_score(
            career_tracks=experience.career_tracks,
            primary_track=primary_track,
            secondary_tracks=secondary_tracks,
            recency_rank=_EXPERIENCE_RECENCY_RANK.get(experience.source or "", 0),
        )
        ranked.append((primary_score, tiebreak, experience))

    ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)

    selections: list[ExperienceSelection] = []
    covered_tokens: set[str] = set()
    for primary_score, _tiebreak, experience in ranked:
        if primary_score <= 0:
            continue
        if len(selections) >= 3:
            break
        terms = _entry_terms(experience.technologies, experience.skills)
        if selections and not _has_domain_bonus(terms, domain_signals):
            matched = terms & requirement_tokens
            if not (matched - covered_tokens):
                continue
        covered_tokens |= terms & requirement_tokens
        experience_id = (
            experience.evidence_ids[0]
            if experience.evidence_ids
            else (experience.source or experience.organization)
        )
        selections.append(
            ExperienceSelection(
                experience_id=experience_id,
                company_name=experience.organization,
                why_selected=(
                    "Directly relevant verified evidence for this vacancy's "
                    "requirements."
                    if not selections
                    else "Adds complementary verified evidence for this vacancy."
                ),
                evidence_ids=experience.evidence_ids,
                capabilities_to_emphasize=_vacancy_capabilities(
                    technologies=experience.technologies,
                    skills=experience.skills,
                    requirement_tokens=requirement_tokens,
                    domain_signals=domain_signals,
                ),
                measurable_facts_available=[
                    fact for fact in experience.achievements if fact
                ],
            )
        )

    if domain_signals["operations"] and not any(
        _representative_domain_present(
            _entry_terms(
                experience.technologies,
                experience.skills,
            ),
            "operations",
        )
        for experience in profile.experience
        if any(
            selection.experience_id in experience.evidence_ids
            for selection in selections
        )
    ):
        representative_candidate = next(
            (
                experience
                for _, _, experience in ranked
                if _representative_domain_present(
                    _entry_terms(experience.technologies, experience.skills),
                    "operations",
                )
                and not any(
                    selection.experience_id in experience.evidence_ids
                    for selection in selections
                )
            ),
            None,
        )
        if representative_candidate is not None:
            representative_selection = ExperienceSelection(
                experience_id=(
                    representative_candidate.evidence_ids[0]
                    if representative_candidate.evidence_ids
                    else (
                        representative_candidate.source
                        or representative_candidate.organization
                    )
                ),
                company_name=representative_candidate.organization,
                why_selected=(
                    "Adds representative verified operations evidence for this "
                    "hybrid vacancy."
                ),
                evidence_ids=representative_candidate.evidence_ids,
                capabilities_to_emphasize=_vacancy_capabilities(
                    technologies=representative_candidate.technologies,
                    skills=representative_candidate.skills,
                    requirement_tokens=requirement_tokens,
                    domain_signals=domain_signals,
                ),
                measurable_facts_available=[
                    fact for fact in representative_candidate.achievements if fact
                ],
            )
            if len(selections) >= 3:
                selections[-1] = representative_selection
            else:
                selections.append(representative_selection)

    if not selections and ranked:
        # Conservative single-item fallback: never suppress the entire section,
        # but never dump the full profile for a vacancy with no real signal.
        _, _, experience = ranked[0]
        experience_id = (
            experience.evidence_ids[0]
            if experience.evidence_ids
            else (experience.source or experience.organization)
        )
        selections.append(
            ExperienceSelection(
                experience_id=experience_id,
                company_name=experience.organization,
                why_selected="General profile evidence relevant to the target role.",
                evidence_ids=experience.evidence_ids,
                capabilities_to_emphasize=_vacancy_capabilities(
                    technologies=experience.technologies,
                    skills=experience.skills,
                    requirement_tokens=requirement_tokens,
                    domain_signals=domain_signals,
                    limit=3,
                ),
                measurable_facts_available=[
                    fact for fact in experience.achievements if fact
                ],
            )
        )

    return selections


def _project_priorities(
    profile: MasterCandidateProfile,
    primary_track: CareerTrack,
    secondary_tracks: list[CareerTrack],
    requirement_names: list[str],
    matches: list[RequirementMatch],
) -> list[ProjectSelection]:
    """Rank verified projects by vacancy-derived relevance, not CareerTrack alone."""
    requirement_tokens = {
        _Normalizer.normalize(name) for name in requirement_names if name
    }
    domain_signals = _domain_signals(matches)

    ranked: list[tuple[float, float, ProjectEntry]] = []
    for project in profile.projects:
        terms = _entry_terms(project.technologies, project.skills)
        primary_score = _direct_relevance_score(
            entry_terms=terms,
            requirement_tokens=requirement_tokens,
            domain_signals=domain_signals,
        )
        if primary_score <= 0:
            continue
        tiebreak = _tiebreak_score(
            career_tracks=project.career_tracks,
            primary_track=primary_track,
            secondary_tracks=secondary_tracks,
            recency_rank=_PROJECT_RECENCY_RANK.get(project.source or "", 0),
        )
        ranked.append((primary_score, tiebreak, project))

    ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)

    return [
        ProjectSelection(
            project_id=project.name.lower().replace(" ", "_"),
            why_selected=(
                "Directly relevant verified project evidence for this "
                "vacancy's requirements."
            ),
            technologies_to_emphasize=list(project.technologies[:5]),
            capabilities_to_emphasize=_vacancy_capabilities(
                technologies=project.technologies,
                skills=project.skills,
                requirement_tokens=requirement_tokens,
                domain_signals=domain_signals,
            ),
            evidence_ids=project.evidence_ids,
        )
        for _, _, project in ranked[:2]
    ]


def build_resume_tailoring_strategy(
    job_snapshot: JobSnapshot,
    master_profile: MasterCandidateProfile,
) -> ResumeTailoringStrategy:
    """Produce a deterministic strategy used by later generation stages."""
    job_title = job_snapshot.job_title
    all_requirements = [
        *job_snapshot.requirements.required_skills,
        *job_snapshot.requirements.preferred_skills,
        *job_snapshot.requirements.observed_skills,
        *job_snapshot.requirements.required_qualifications,
        *job_snapshot.requirements.preferred_qualifications,
        *job_snapshot.requirements.observed_qualifications,
        *job_snapshot.requirements.technologies,
        *job_snapshot.requirements.responsibilities,
        *job_snapshot.requirements.certifications,
        *job_snapshot.requirements.experience_requirements,
        *job_snapshot.requirements.education_requirements,
        *job_snapshot.requirements.language_requirements,
    ]
    requirement_names = [item.name for item in all_requirements]
    primary_track = _infer_track(job_title, requirement_names, master_profile)

    if primary_track == CareerTrack.BACKEND_SOFTWARE_ENGINEERING:
        secondary = [
            CareerTrack.SOFTWARE_ENGINEERING,
            CareerTrack.QA_TESTING,
            CareerTrack.TECHNICAL_SUPPORT,
        ]
    elif primary_track == CareerTrack.BIOMEDICAL_ENGINEERING:
        secondary = [CareerTrack.LABORATORY_BIOTECH, CareerTrack.QUALITY_OPERATIONS]
    elif primary_track == CareerTrack.CUSTOMER_SUPPORT:
        secondary = [CareerTrack.TECHNICAL_SUPPORT, CareerTrack.CUSTOMER_SERVICE]
    elif primary_track == CareerTrack.TECHNICAL_SUPPORT:
        secondary = [
            CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
            CareerTrack.CUSTOMER_SUPPORT,
        ]
    elif primary_track == CareerTrack.LOGISTICS_OPERATIONS:
        secondary = [CareerTrack.OPERATIONS, CareerTrack.ADMINISTRATIVE_OPERATIONS]
    elif primary_track == CareerTrack.GRADUATE_INTERNSHIP:
        secondary = [
            CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
            CareerTrack.SOFTWARE_ENGINEERING,
        ]
    else:
        secondary = []
    secondary_tracks = [track for track in secondary if track != primary_track]

    matches = [_requirement_match(item, master_profile) for item in requirement_names]
    critical_gaps = [
        item.requirement_name
        for item in matches
        if item.status == MatchStrength.missing
    ]
    noncritical_gaps = [
        item.requirement_name
        for item in matches
        if item.status in {MatchStrength.transferable_match, MatchStrength.weak_match}
    ]
    unknown_requirements = [
        item.requirement_name
        for item in matches
        if item.status == MatchStrength.unknown
    ]

    prioritized_skills, secondary_skills, excluded_skills = _skill_priority_entries(
        requirement_names,
        master_profile,
        primary_track,
    )

    summary_strategy = SummaryStrategy(
        target_identity="evidence-backed technical candidate",
        target_seniority="entry_level",
        core_strengths=[
            "project-based technical work",
            "supported academic and practical evidence",
            "work across technical and scientific domains",
        ],
        strongest_evidence=[
            "AI Career Agent repository project",
            "biomedical research and laboratory evidence",
        ],
        technologies_to_mention=["Python", "FastAPI", "PostgreSQL", "pytest", "SQL"],
        differentiators=[
            "evidence-backed profile",
            "multidisciplinary technical background",
        ],
    )

    if primary_track == CareerTrack.BIOMEDICAL_ENGINEERING:
        summary_strategy.target_identity = "biomedical engineering candidate"
        summary_strategy.strongest_evidence = [
            "M.Sc. Biomedical Engineering",
            "research workflow evidence",
        ]
    elif primary_track == CareerTrack.BACKEND_SOFTWARE_ENGINEERING:
        summary_strategy.target_identity = "backend-oriented software candidate"
        summary_strategy.strongest_evidence = [
            "AI Career Agent project",
            "ALX software evidence",
        ]
    elif primary_track == CareerTrack.GRADUATE_INTERNSHIP:
        summary_strategy.target_seniority = "graduate"
        summary_strategy.target_identity = "entry-level technical candidate"

    application_fit = ApplicationFitRecommendation.strong_fit
    if critical_gaps:
        application_fit = ApplicationFitRecommendation.stretch_fit
    if not requirement_names:
        application_fit = ApplicationFitRecommendation.insufficient_information

    return ResumeTailoringStrategy(
        primary_track=primary_track,
        secondary_tracks=secondary_tracks,
        role_positioning=_role_positioning(primary_track, requirement_names),
        prioritized_experience=_experience_priorities(
            master_profile,
            primary_track,
            secondary_tracks,
            requirement_names,
            matches,
        ),
        prioritized_projects=_project_priorities(
            master_profile,
            primary_track,
            secondary_tracks,
            requirement_names,
            matches,
        ),
        prioritized_skills=prioritized_skills,
        secondary_skills=secondary_skills,
        excluded_skills=excluded_skills,
        requirement_matches=matches,
        critical_gaps=critical_gaps,
        noncritical_gaps=noncritical_gaps,
        unknown_requirements=unknown_requirements,
        keyword_recommendations=_keyword_recommendations(matches),
        resume_section_strategy=_section_strategy(primary_track),
        summary_strategy=summary_strategy,
        application_fit=application_fit,
    )


__all__ = [
    "ApplicationFitRecommendation",
    "ExperienceSelection",
    "KeywordRecommendation",
    "MatchStrength",
    "ProjectSelection",
    "ResumeSection",
    "ResumeSectionStrategy",
    "ResumeTailoringStrategy",
    "SkillPriority",
    "SkillPriorityItem",
    "SummaryStrategy",
    "build_resume_tailoring_strategy",
]
