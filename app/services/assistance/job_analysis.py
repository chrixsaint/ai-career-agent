"""Job-analysis and application-snapshot foundation for later resume and
cover-letter generation.
"""

from __future__ import annotations

import html
import re
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RequirementPriority(str, Enum):
    """Priority type for job requirements as they appear in a vacancy."""

    REQUIRED = "required"
    PREFERRED = "preferred"
    OBSERVED = "observed"


class MatchStatus(str, Enum):
    """Evidence-based match status for comparing the candidate against a job."""

    verified_match = "verified_match"
    strong_match = "strong_match"
    partial_match = "partial_match"
    transferable_match = "transferable_match"
    weak_match = "weak_match"
    missing = "missing"
    unknown = "unknown"


class ApplicationStatus(str, Enum):
    """Lifecycle statuses for a vacancy-specific application snapshot."""

    discovered = "discovered"
    reviewing = "reviewing"
    shortlisted = "shortlisted"
    tailored = "tailored"
    applied = "applied"
    screening = "screening"
    interview = "interview"
    assessment = "assessment"
    offer = "offer"
    accepted = "accepted"
    rejected = "rejected"
    withdrawn = "withdrawn"
    closed = "closed"
    stale = "stale"


class RejectionStage(str, Enum):
    """Possible stages at which the candidate was rejected."""

    application = "application"
    screening = "screening"
    technical_assessment = "technical_assessment"
    interview = "interview"
    final_round = "final_round"
    offer_stage = "offer_stage"
    unknown = "unknown"


class RejectionSource(str, Enum):
    """Source used to communicate that an application was rejected."""

    employer_email = "employer_email"
    recruiter = "recruiter"
    application_portal = "application_portal"
    phone = "phone"
    candidate_decision = "candidate_decision"
    unknown = "unknown"


class EventType(str, Enum):
    """Lifecycle event types for later timeline tracking."""

    discovered = "discovered"
    shortlisted = "shortlisted"
    tailored = "tailored"
    resume_generated = "resume_generated"
    cover_letter_generated = "cover_letter_generated"
    applied = "applied"
    confirmation_received = "confirmation_received"
    recruiter_contact = "recruiter_contact"
    screening = "screening"
    interview_invited = "interview_invited"
    interview_scheduled = "interview_scheduled"
    interview_completed = "interview_completed"
    assessment_received = "assessment_received"
    assessment_submitted = "assessment_submitted"
    follow_up_sent = "follow_up_sent"
    rejection_received = "rejection_received"
    offer_received = "offer_received"
    withdrawn = "withdrawn"
    closed = "closed"
    archived = "archived"


class InterviewType(str, Enum):
    """Interview format information when it is known."""

    phone = "phone"
    video = "video"
    onsite = "onsite"
    panel = "panel"
    technical = "technical"
    behavioral = "behavioral"
    other = "other"


class RequirementItem(BaseModel):
    """A single requirement, skill, or obligation preserved by priority."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    priority: RequirementPriority = Field(...)
    details: str | None = None
    source: str | None = None

    @field_validator("name")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("name must not be blank")
        return value.strip()


class JobRequirements(BaseModel):
    """Structured vacancy requirements preserving required vs preferred vs observed."""

    model_config = ConfigDict(extra="forbid")

    required_skills: list[RequirementItem] = Field(default_factory=list)
    preferred_skills: list[RequirementItem] = Field(default_factory=list)
    observed_skills: list[RequirementItem] = Field(default_factory=list)
    required_qualifications: list[RequirementItem] = Field(default_factory=list)
    preferred_qualifications: list[RequirementItem] = Field(default_factory=list)
    observed_qualifications: list[RequirementItem] = Field(default_factory=list)
    responsibilities: list[RequirementItem] = Field(default_factory=list)
    technologies: list[RequirementItem] = Field(default_factory=list)
    certifications: list[RequirementItem] = Field(default_factory=list)
    experience_requirements: list[RequirementItem] = Field(default_factory=list)
    education_requirements: list[RequirementItem] = Field(default_factory=list)
    language_requirements: list[RequirementItem] = Field(default_factory=list)
    workflows: list[RequirementItem] = Field(default_factory=list)
    domain_context: list[RequirementItem] = Field(default_factory=list)
    deliverables: list[RequirementItem] = Field(default_factory=list)
    missing_mandatory_qualifications: list[RequirementItem] = Field(
        default_factory=list
    )


_JOB_TECHNOLOGIES: tuple[tuple[str, str], ...] = (
    ("REST APIs", r"\bRESTful? APIs?\b"),
    ("PostgreSQL", r"\bPostgreSQL\b"),
    ("SQL", r"\bSQL(?: queries?)?\b"),
    ("Java", r"\bJava\b"),
    ("JSON", r"\bJSON\b"),
    ("XML", r"\bXML\b"),
    ("SOAP", r"\bSOAP\b"),
    ("HTML", r"\bHTML\b"),
    ("HTTP", r"\bHTTP\b"),
    ("Python", r"\bPython\b"),
    ("Node.js", r"\bNode(?:\.js|JS)\b"),
    ("Go", r"\bGo\b(?=\s+(?:or|and|language|programming))"),
    ("AWS", r"\bAWS\b"),
    ("Azure", r"\bAzure\b"),
    ("Django", r"\bDjango\b"),
    ("TypeScript", r"\bTypeScript\b"),
    ("React", r"\bReact(?:\.js|JS)?\b"),
    ("Next.js", r"\bNext(?:\.js|JS)\b"),
    ("microservices", r"\bmicroservices?\b"),
    ("cloud-native development", r"\bcloud[- ]native\b"),
    ("distributed systems", r"\bdistributed systems?\b"),
    ("CI/CD", r"\bCI\s*/\s*CD\b|\bcontinuous integration\b"),
    ("automation", r"\bautomation\b|\bautomated\b"),
    ("data modelling", r"\bdata model(?:l?ing)?\b"),
)

_JOB_SOFT_REQUIREMENTS: tuple[tuple[str, str], ...] = (
    ("Communication", r"\bcommunicat(?:e|ion|ing)\w*\b"),
    ("Troubleshooting", r"\btroubleshoot(?:ing)?\b"),
    ("Problem Solving", r"\bproblem[- ]solving\b|\bproblem-solving\b"),
    ("Customer Service", r"\bcustomer service\b|\bcustomer interaction\w*\b"),
    ("Collaboration", r"\bcollaborat(?:e|ion|ing)\w*\b|\bteam environment\w*\b"),
    ("Technical Documentation", r"\btechnical documentation\b"),
)

_JOB_BULLET_RE = re.compile(r"^(?:[•●▪◦*-]|\d+[.)])\s*(.+)$")
_JOB_SECTION_RE = re.compile(
    r"\b(key tasks?|responsibilit(?:y|ies)|what you(?:'|’|´)?ll build|"
    r"what you bring|requirements?|qualifications?|duties|experience|"
    r"deliverables?|what you'll do|about the role)\b",
    re.IGNORECASE,
)

_WORKFLOW_PATTERNS: tuple[tuple[str, str], ...] = (
    (
        "testing and debugging",
        r"\btesting\b.{0,80}\bdebugging\b|\bdebugging\b.{0,80}\btesting\b",
    ),
    ("CI/CD and deployment", r"\bCI\s*/\s*CD\b|\bdeployment pipelines?\b"),
    ("automation", r"\bautomation\b|\bautomated workflows?\b"),
    ("incident response", r"\bincident response\b|\bon[- ]call\b"),
    (
        "API and service workflows",
        r"\bAPIs?\b.{0,80}\bservices?\b|\bservices?\b.{0,80}\bAPIs?\b",
    ),
    ("data processing workflows", r"\bdata (?:processing|modelling|modeling)\b"),
    ("experimental workflows", r"\bexperimental workflows?\b|\bexperimental design\b"),
    (
        "documentation workflows",
        r"\btechnical documentation\b|\bscientific reporting\b",
    ),
)

_DOMAIN_CONTEXT_PATTERNS: tuple[tuple[str, str], ...] = (
    ("Digital Manufacturing", r"\bdigital manufacturing\b|\bmanufacturing execution\b"),
    ("enterprise software", r"\benterprise software\b|\benterprise scale\b"),
    ("healthcare", r"\bhealth(?:care)?\b|\bmedical\b"),
    ("scientific research", r"\bscientific research\b|\bresearch program\b"),
    ("customer support", r"\bcustomer support\b|\bsupport engineers?\b"),
)

_RESPONSIBILITY_VERBS = re.compile(
    r"\b(?:build|builds|built|building|design|designs|designed|designing|"
    r"develop|develops|developed|developing|implement|implements|implemented|"
    r"implementing|maintain|maintains|maintained|maintaining|prepare|prepares|"
    r"prepared|preparing|weigh|weighs|weighed|weighing|check|checks|checked|"
    r"checking|enable|enables|enabled|enabling|report|reports|reported|"
    r"reporting|solve|solves|solved|solving|analyze|analyzes|analyzed|analyzing|"
    r"analyse|analyses|analysed|analysing|support|supports|supported|supporting|"
    r"improve|improves|improved|improving|influence|influences|influenced|"
    r"influencing|mentor|mentors|mentored|mentoring|lead|leads|led|leading|"
    r"deliver|delivers|delivered|delivering|create|creates|created|creating|"
    r"operate|operates|operated|operating|coordinate|coordinates|coordinated|"
    r"coordinating|conduct|conducts|conducted|conducting|debug|debugs|debugged|"
    r"debugging|fix|fixes|fixed|fixing|review|reviews|reviewed|reviewing|"
    r"manage|manages|managed|managing)\b",
    re.IGNORECASE,
)


def extract_job_requirements(description: str | None) -> JobRequirements:
    """Extract conservative structured requirements from vacancy text only."""
    if not description or not description.strip():
        return JobRequirements()

    cleaned = re.sub(r"<[^>]+>", " ", html.unescape(description))
    cleaned = re.sub(r"\s*•\s*", "\n• ", cleaned)
    cleaned = re.sub(
        r"\s+(What you(?:'|´|’)ll build|What you bring|Key tasks include|"
        r"Where you belong)\s*",
        r"\n\1\n",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"(?<=[.!?])\s+(?=[A-Z])", "\n", cleaned)
    lines = [" ".join(line.split()) for line in cleaned.splitlines() if line.strip()]
    full_text = " ".join(lines)
    extracted: dict[str, list[RequirementItem]] = {
        field: []
        for field in (
            "required_skills",
            "preferred_skills",
            "responsibilities",
            "technologies",
            "experience_requirements",
            "education_requirements",
            "language_requirements",
            "workflows",
            "domain_context",
            "deliverables",
            "missing_mandatory_qualifications",
        )
    }
    seen: set[tuple[str, str]] = set()

    def priority_for(text: str) -> RequirementPriority:
        return (
            RequirementPriority.PREFERRED
            if re.search(r"\b(?:plus|preferred|nice to have)\b", text, re.I)
            else RequirementPriority.REQUIRED
        )

    def add(field: str, name: str, context: str) -> None:
        normalized = " ".join(name.split()).strip(" .,;:")
        key = (field, normalized.casefold())
        if not normalized or key in seen:
            return
        seen.add(key)
        extracted[field].append(
            RequirementItem(
                name=normalized,
                priority=priority_for(context),
                details=context,
                source="job_description",
            )
        )

    for name, pattern in _JOB_TECHNOLOGIES:
        match = re.search(pattern, full_text, re.IGNORECASE)
        if match:
            add(
                "technologies",
                name,
                full_text[max(0, match.start() - 80) : match.end() + 120],
            )

    for name, pattern in _JOB_SOFT_REQUIREMENTS:
        match = re.search(pattern, full_text, re.IGNORECASE)
        if match:
            add(
                "required_skills",
                name,
                full_text[max(0, match.start() - 80) : match.end() + 120],
            )

    for line in lines:
        bullet_match = _JOB_BULLET_RE.match(line)
        candidate = bullet_match.group(1) if bullet_match else line
        if (
            _RESPONSIBILITY_VERBS.search(candidate)
            and len(candidate.split()) >= 4
            and not re.match(
                r"^(?:requirements?|qualifications?|what you bring)\s*:?$",
                candidate,
                re.I,
            )
        ):
            add("responsibilities", candidate, line)

        for workflow_name, pattern in _WORKFLOW_PATTERNS:
            if re.search(pattern, candidate, re.IGNORECASE):
                add("workflows", workflow_name, line)

        for context_name, pattern in _DOMAIN_CONTEXT_PATTERNS:
            if re.search(pattern, candidate, re.IGNORECASE):
                add("domain_context", context_name, line)

        if _RESPONSIBILITY_VERBS.search(candidate) and re.search(
            r"\b(?:features?|services?|solutions?|systems?|applications?|APIs?|"
            r"reports?|findings?|pipelines?|workflows?|documentation|resolutions?)\b",
            candidate,
            re.IGNORECASE,
        ):
            add("deliverables", candidate, line)

        education_match = re.search(
            r"\b(?:studying|bachelor(?:'s)?|master(?:'s)?|college|"
            r"university|academic degree|degree in|degree of education|"
            r"computer science|information technology)\b",
            candidate,
            re.IGNORECASE,
        )
        if education_match:
            education_name = candidate[education_match.start() :].split(".", 1)[0]
            add("education_requirements", education_name, line)

        language_match = re.search(
            r"\b(?:English|French|German|Spanish|Romanian|Portuguese)\b[^.]*|"
            r"\bfluent\b[^.]*",
            candidate,
            re.IGNORECASE,
        )
        if language_match:
            language_name = re.search(
                r"\b(English|French|German|Spanish|Romanian|Portuguese)\b",
                language_match.group(0),
                re.IGNORECASE,
            )
            add(
                "language_requirements",
                language_name.group(1) if language_name else language_match.group(0),
                line,
            )

        experience_match = re.search(
            r"\b(?:\d+\+?\s+years?|experience with|experience using|background in)\b",
            candidate,
            re.IGNORECASE,
        )
        if experience_match:
            experience_name = candidate[experience_match.start() :].split(".", 1)[0]
            add("experience_requirements", experience_name, line)

        years_match = re.search(
            r"\b(\d+\+?)\s+years?\b(?:\s+of\s+experience)?",
            candidate,
            re.IGNORECASE,
        )
        if years_match and re.search(
            r"\b(?:required|must|bring|experience)\b", candidate, re.IGNORECASE
        ):
            add("experience_requirements", years_match.group(0), line)

        if re.search(r"\b(?:not required|not needed|optional)\b", candidate, re.I):
            continue

    return JobRequirements(**extracted)


class CompanyResearch(BaseModel):
    """Public-source company context kept for later tailored messaging and
    interview prep.
    """

    model_config = ConfigDict(extra="forbid")

    company_name: str = Field(..., min_length=1)
    official_url: str | None = None
    careers_url: str | None = None
    description: str | None = None
    products_services: list[str] = Field(default_factory=list)
    mission: str | None = None
    values: list[str] = Field(default_factory=list)
    team_information: list[str] = Field(default_factory=list)
    relevant_technology: list[str] = Field(default_factory=list)
    location_context: str | None = None
    research_sources: list[str] = Field(default_factory=list)
    research_date: datetime | None = None

    @field_validator("company_name")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("company_name must not be blank")
        return value.strip()

    @field_validator("official_url", "careers_url", mode="before")
    @classmethod
    def _validate_urls(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = str(value).strip()
        if not normalized:
            return None
        return normalized


class MatchedRequirement(BaseModel):
    """Traceable candidate fit for a requirement, with evidence provenance."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1)
    status: MatchStatus = Field(...)
    evidence_ids: list[str] = Field(default_factory=list)
    details: str | None = None

    @field_validator("name")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("name must not be blank")
        return value.strip()


class JobCandidateMatch(BaseModel):
    """Evidence-based comparison of the job against the master profile."""

    model_config = ConfigDict(extra="forbid")

    career_track: str | None = None
    primary_track: str | None = None
    secondary_tracks: list[str] = Field(default_factory=list)
    matched_skills: list[MatchedRequirement] = Field(default_factory=list)
    matched_experience: list[MatchedRequirement] = Field(default_factory=list)
    matched_projects: list[MatchedRequirement] = Field(default_factory=list)
    matched_education: list[MatchedRequirement] = Field(default_factory=list)
    matched_certifications: list[MatchedRequirement] = Field(default_factory=list)
    matched_languages: list[MatchedRequirement] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    required_gaps: list[MatchedRequirement] = Field(default_factory=list)
    preferred_gaps: list[MatchedRequirement] = Field(default_factory=list)
    unknown_requirements: list[str] = Field(default_factory=list)


class JobSnapshot(BaseModel):
    """Vacancy-specific analysis snapshot used to tailor later application materials."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., min_length=1)
    company: str = Field(..., min_length=1)
    job_title: str = Field(..., min_length=1)
    source: str | None = None
    job_url: str = Field(..., min_length=1)
    original_url: str | None = None
    location: str | None = None
    remote_status: bool | None = None
    employment_type: str | None = None
    date_posted: datetime | None = None
    date_found: datetime | None = None
    date_applied: datetime | None = None
    original_description: str = Field(..., min_length=1)
    salary: str | None = None
    department: str | None = None
    team: str | None = None
    application_url: str | None = None
    requirements: JobRequirements = Field(default_factory=JobRequirements)

    @field_validator("id", "company", "job_title", "job_url", "original_description")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("must not be blank")
        return value.strip()

    @field_validator("job_url", "original_url", "application_url", mode="before")
    @classmethod
    def _validate_url_fields(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = str(value).strip()
        if not normalized:
            raise ValueError("URL must not be blank")
        return normalized


class ApplicationStrategy(BaseModel):
    """Vacancy-specific positioning strategy used before drafting the final
    resume or cover letter.
    """

    model_config = ConfigDict(extra="forbid")

    recommended_resume_focus: str | None = None
    recommended_experience: list[str] = Field(default_factory=list)
    recommended_projects: list[str] = Field(default_factory=list)
    recommended_skills: list[str] = Field(default_factory=list)
    recommended_keywords: list[str] = Field(default_factory=list)
    recommended_achievements: list[str] = Field(default_factory=list)
    evidence_to_emphasize: list[str] = Field(default_factory=list)
    evidence_to_suppress: list[str] = Field(default_factory=list)
    gaps_to_handle: list[str] = Field(default_factory=list)
    positioning_notes: list[str] = Field(default_factory=list)


class InterviewPreparation(BaseModel):
    """Foundation for later interview prep without generating fake
    interview questions yet.
    """

    model_config = ConfigDict(extra="forbid")

    technologies_to_review: list[str] = Field(default_factory=list)
    projects_to_review: list[str] = Field(default_factory=list)
    candidate_evidence_to_prepare: list[str] = Field(default_factory=list)
    company_topics_to_review: list[str] = Field(default_factory=list)
    likely_technical_topics: list[str] = Field(default_factory=list)
    likely_behavioral_topics: list[str] = Field(default_factory=list)
    questions_to_ask: list[str] = Field(default_factory=list)
    application_claims_to_revisit: list[str] = Field(default_factory=list)


class InterviewInformation(BaseModel):
    """Structured interview details when the candidate has a live scheduling record."""

    model_config = ConfigDict(extra="forbid")

    interview_date: datetime | None = None
    interview_time: str | None = None
    interview_timezone: str | None = None
    interview_type: InterviewType | str | None = None
    interviewer_name: str | None = None
    interviewer_role: str | None = None
    meeting_url: str | None = None
    interview_notes: str | None = None


class ApplicationEvent(BaseModel):
    """Timeline event used to reconstruct important milestones over time."""

    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(..., min_length=1)
    application_id: str = Field(..., min_length=1)
    event_type: EventType | str = Field(...)
    occurred_at: datetime | None = None
    notes: str | None = None
    source: str | None = None

    @field_validator("event_id", "application_id")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("must not be blank")
        return value.strip()


class ApplicationClaim(BaseModel):
    """Memory of exactly which application claims were used and what
    evidence supports them.
    """

    model_config = ConfigDict(extra="forbid")

    claim: str = Field(..., min_length=1)
    evidence: list[str] = Field(default_factory=list)

    @field_validator("claim")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("claim must not be blank")
        return value.strip()


class ApplicationSearchQuery(BaseModel):
    """Simple, local-first search contract for retrieving applications by
    human terms.
    """

    model_config = ConfigDict(extra="forbid")

    company: str | None = None
    role: str | None = None
    location: str | None = None
    status: ApplicationStatus | str | None = None
    source: str | None = None
    applied_after: datetime | None = None
    applied_before: datetime | None = None
    career_track: str | None = None
    include_archived: bool = False
    include_rejected: bool = True

    @field_validator("company", "role", "location", "source", "career_track")
    @classmethod
    def _strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class ApplicationSearchService:
    """Small searchable application registry used for local-only human retrieval."""

    @staticmethod
    def normalize_term(value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().lower()
        return normalized or None

    @classmethod
    def search(
        cls,
        applications: list[ApplicationSnapshot],
        query: ApplicationSearchQuery | None = None,
        *,
        company: str | None = None,
        role: str | None = None,
        location: str | None = None,
        status: ApplicationStatus | str | None = None,
        source: str | None = None,
        applied_after: datetime | None = None,
        applied_before: datetime | None = None,
        career_track: str | None = None,
        include_archived: bool = False,
        include_rejected: bool = True,
    ) -> list[ApplicationSnapshot]:
        criteria = query or ApplicationSearchQuery(
            company=company,
            role=role,
            location=location,
            status=status,
            source=source,
            applied_after=applied_after,
            applied_before=applied_before,
            career_track=career_track,
            include_archived=include_archived,
            include_rejected=include_rejected,
        )

        company_term = cls.normalize_term(criteria.company)
        role_term = cls.normalize_term(criteria.role)
        location_term = cls.normalize_term(criteria.location)
        source_term = cls.normalize_term(criteria.source)
        career_term = cls.normalize_term(criteria.career_track)
        status_value = criteria.status

        def match(app: ApplicationSnapshot) -> bool:
            if not criteria.include_archived and app.archived:
                return False
            if (
                not criteria.include_rejected
                and app.application_status == ApplicationStatus.rejected
            ):
                return False

            if (
                company_term
                and app.job_snapshot.company.lower().find(company_term) == -1
            ):
                return False
            if role_term and app.job_snapshot.job_title.lower().find(role_term) == -1:
                return False
            if location_term and (
                app.job_snapshot.location is None
                or app.job_snapshot.location.lower().find(location_term) == -1
            ):
                return False
            if source_term and app.job_snapshot.source is not None:
                if app.job_snapshot.source.lower().find(source_term) == -1:
                    return False
            if career_term:
                career_value = (
                    app.candidate_match.primary_track
                    or app.candidate_match.career_track
                )
                if career_value is None or career_value.lower().find(career_term) == -1:
                    return False
            if status_value is not None:
                status_name = (
                    status_value.value
                    if isinstance(status_value, ApplicationStatus)
                    else str(status_value).lower()
                )
                if app.application_status.value != status_name:
                    return False
            if criteria.applied_after and (
                app.job_snapshot.date_applied is None
                or app.job_snapshot.date_applied < criteria.applied_after
            ):
                return False
            if criteria.applied_before and (
                app.job_snapshot.date_applied is None
                or app.job_snapshot.date_applied > criteria.applied_before
            ):
                return False
            return True

        return [app for app in applications if match(app)]


def generate_application_reference(existing_references: list[str] | None = None) -> str:
    """Create a short human-friendly application reference like A-042."""

    existing = existing_references or []
    current_numbers = []
    for ref in existing:
        candidate = str(ref).strip()
        if not candidate:
            continue
        digits = "".join(ch for ch in candidate if ch.isdigit())
        if digits:
            current_numbers.append(int(digits))
    next_number = max(current_numbers, default=0) + 1
    return f"A-{next_number:03d}"


def find_duplicate_applications(
    applications: list[ApplicationSnapshot],
    job_snapshot: JobSnapshot,
) -> list[ApplicationSnapshot]:
    """Detect likely duplicate applications while avoiding cross-role
    confusion.
    """

    matches: list[ApplicationSnapshot] = []
    for app in applications:
        same_company = app.job_snapshot.company.lower() == job_snapshot.company.lower()
        same_role = app.job_snapshot.job_title.lower() == job_snapshot.job_title.lower()
        same_location = (app.job_snapshot.location or "").lower() == (
            job_snapshot.location or ""
        ).lower()
        same_url = (
            app.job_snapshot.job_url.lower() == job_snapshot.job_url.lower()
            if app.job_snapshot.job_url and job_snapshot.job_url
            else False
        )
        if same_company and same_role and same_location:
            matches.append(app)
        elif same_url:
            matches.append(app)
    return matches


class ApplicationSnapshot(BaseModel):
    """Vacancy-specific application state with exact document version tracking."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    application_id: str = Field(..., min_length=1)
    reference: str | None = None
    job_snapshot: JobSnapshot = Field(...)
    candidate_match: JobCandidateMatch = Field(...)
    company_research: CompanyResearch = Field(...)
    application_strategy: ApplicationStrategy = Field(...)
    resume_version: str | None = None
    cover_letter_version: str | None = None
    profile_version: str | None = None
    exact_resume_path: str | None = None
    exact_cover_letter_path: str | None = None
    generated_at: datetime | None = None
    applied_at: datetime | None = None
    application_status: ApplicationStatus = ApplicationStatus.discovered
    archived: bool = False
    notes: str | None = None
    interview_preparation: InterviewPreparation | None = None
    application_claims: list[ApplicationClaim] = Field(default_factory=list)
    timeline: list[ApplicationEvent] = Field(default_factory=list)
    interview_information: InterviewInformation | None = None
    rejected_at: datetime | None = None
    rejection_stage: RejectionStage | str | None = None
    rejection_reason: str | None = None
    rejection_source: RejectionSource | str | None = None
    rejection_notes: str | None = None
    next_action: str | None = None
    next_action_date: datetime | None = None
    last_activity_at: datetime | None = None

    @field_validator("application_id")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("application_id must not be blank")
        return value.strip()

    @field_validator("reference")
    @classmethod
    def _reference_format(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            return None
        if not normalized.startswith("A-"):
            return normalized
        return normalized

    @property
    def is_active(self) -> bool:
        return not self.archived and self.application_status not in {
            ApplicationStatus.rejected,
            ApplicationStatus.withdrawn,
            ApplicationStatus.closed,
            ApplicationStatus.stale,
        }


__all__ = [
    "ApplicationClaim",
    "ApplicationEvent",
    "ApplicationSearchQuery",
    "ApplicationSearchService",
    "ApplicationSnapshot",
    "ApplicationStatus",
    "ApplicationStrategy",
    "CompanyResearch",
    "EventType",
    "InterviewInformation",
    "InterviewPreparation",
    "InterviewType",
    "JobCandidateMatch",
    "JobRequirements",
    "JobSnapshot",
    "MatchStatus",
    "MatchedRequirement",
    "RejectionSource",
    "RejectionStage",
    "RequirementItem",
    "RequirementPriority",
    "find_duplicate_applications",
    "extract_job_requirements",
    "generate_application_reference",
]
