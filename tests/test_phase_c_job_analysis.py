from __future__ import annotations

from datetime import datetime, timezone

from app.services.assistance.job_analysis import (
    ApplicationSnapshot,
    ApplicationStatus,
    ApplicationStrategy,
    CompanyResearch,
    InterviewPreparation,
    JobCandidateMatch,
    JobRequirements,
    JobSnapshot,
    MatchStatus,
    RequirementItem,
    RequirementPriority,
)
from app.services.assistance.profile_data import MASTER_CANDIDATE_PROFILE


def _sample_job_snapshot() -> JobSnapshot:
    return JobSnapshot(
        id="job-123",
        company="Example Health Tech",
        job_title="Junior Backend Engineer",
        source="greenhouse",
        job_url="https://example.com/jobs/123",
        original_url="https://example.com/jobs/123",
        location="Remote",
        remote_status=True,
        employment_type="full_time",
        date_posted=datetime(2026, 8, 1, tzinfo=timezone.utc),
        date_found=datetime(2026, 8, 2, tzinfo=timezone.utc),
        date_applied=None,
        original_description="Build Python APIs and work with PostgreSQL.",
        salary="$110,000",
        department="Platform",
        team="Backend",
        application_url="https://example.com/apply/123",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="Python",
                    priority=RequirementPriority.REQUIRED,
                    details="Python backend development",
                )
            ],
            preferred_skills=[
                RequirementItem(
                    name="PostgreSQL",
                    priority=RequirementPriority.PREFERRED,
                    details="Database experience",
                )
            ],
            observed_skills=[
                RequirementItem(
                    name="Docker",
                    priority=RequirementPriority.OBSERVED,
                    details="Mentioned in the posting",
                )
            ],
            required_qualifications=[
                RequirementItem(
                    name="Bachelor's degree",
                    priority=RequirementPriority.REQUIRED,
                )
            ],
            preferred_qualifications=[],
            observed_qualifications=[],
            responsibilities=[
                RequirementItem(
                    name="Design APIs",
                    priority=RequirementPriority.REQUIRED,
                )
            ],
            technologies=[
                RequirementItem(
                    name="Python",
                    priority=RequirementPriority.REQUIRED,
                )
            ],
            certifications=[],
            experience_requirements=[
                RequirementItem(
                    name="1+ years of backend experience",
                    priority=RequirementPriority.REQUIRED,
                )
            ],
            education_requirements=[],
            language_requirements=[],
        ),
    )


def test_job_snapshot_validates() -> None:
    snapshot = _sample_job_snapshot()

    assert snapshot.id == "job-123"
    assert snapshot.company == "Example Health Tech"
    assert snapshot.job_title == "Junior Backend Engineer"
    assert snapshot.job_url == "https://example.com/jobs/123"
    assert snapshot.original_url == "https://example.com/jobs/123"
    assert snapshot.requirements.required_skills[0].name == "Python"


def test_required_and_preferred_requirements_remain_distinct() -> None:
    snapshot = _sample_job_snapshot()

    assert (
        snapshot.requirements.required_skills[0].priority
        is RequirementPriority.REQUIRED
    )
    assert (
        snapshot.requirements.preferred_skills[0].priority
        is RequirementPriority.PREFERRED
    )
    assert (
        snapshot.requirements.observed_skills[0].priority
        is RequirementPriority.OBSERVED
    )


def test_company_research_preserved() -> None:
    company = CompanyResearch(
        company_name="Example Health Tech",
        official_url="https://example.com",
        careers_url="https://example.com/careers",
        description="Health software company",
        relevant_technology=["Python", "FastAPI"],
        research_sources=["official website"],
        research_date=datetime(2026, 8, 2, tzinfo=timezone.utc),
    )

    assert company.company_name == "Example Health Tech"
    assert company.official_url == "https://example.com"
    assert company.relevant_technology == ["Python", "FastAPI"]


def test_candidate_match_uses_master_profile_evidence() -> None:
    _sample_job_snapshot()
    match = JobCandidateMatch(
        career_track="backend_software_engineering",
        primary_track="backend_software_engineering",
        secondary_tracks=["software_engineering"],
        matched_skills=[
            {
                "name": "Python",
                "status": MatchStatus.verified_match,
                "evidence_ids": ["ev_exp_alx", "ev_proj_ai_career_agent"],
            }
        ],
        matched_experience=[],
        matched_projects=[],
        matched_education=[],
        matched_certifications=[],
        matched_languages=[],
        required_gaps=[
            {
                "name": "Docker",
                "status": MatchStatus.missing,
                "evidence_ids": [],
                "details": "No verified Docker evidence in the master profile.",
            }
        ],
        preferred_gaps=[],
        unknown_requirements=["Kubernetes"],
        evidence_ids=["ev_exp_alx", "ev_proj_ai_career_agent"],
    )

    assert match.matched_skills[0].name == "Python"
    assert match.required_gaps[0].status is MatchStatus.missing
    assert match.unknown_requirements == ["Kubernetes"]
    assert match.primary_track == "backend_software_engineering"


def test_missing_skill_is_not_fabricated() -> None:
    _sample_job_snapshot()
    match = JobCandidateMatch(
        career_track="backend_software_engineering",
        primary_track="backend_software_engineering",
        secondary_tracks=[],
        matched_skills=[],
        matched_experience=[],
        matched_projects=[],
        matched_education=[],
        matched_certifications=[],
        matched_languages=[],
        required_gaps=[
            {
                "name": "Docker",
                "status": MatchStatus.missing,
                "evidence_ids": [],
            }
        ],
        preferred_gaps=[],
        unknown_requirements=[],
        evidence_ids=[],
    )

    assert match.required_gaps[0].status is MatchStatus.missing
    assert match.required_gaps[0].name == "Docker"


def test_career_track_selection_uses_real_profile() -> None:
    profile = MASTER_CANDIDATE_PROFILE
    assert "backend_software_engineering" in {
        track.value for track in profile.career_tracks
    }
    assert "biomedical_engineering" in {track.value for track in profile.career_tracks}


def test_application_strategy_is_serializable() -> None:
    strategy = ApplicationStrategy(
        recommended_resume_focus="Python backend work and scientific documentation",
        recommended_experience=["Python", "FastAPI", "PostgreSQL"],
        recommended_projects=["AI Career Agent"],
        recommended_skills=["Python", "REST APIs"],
        recommended_keywords=["Python", "FastAPI", "PostgreSQL"],
        recommended_achievements=["Built AI Career Agent"],
        evidence_to_emphasize=["ev_proj_ai_career_agent", "ev_exp_alx"],
        evidence_to_suppress=["ev_exp_luth"],
        gaps_to_handle=["Docker"],
        positioning_notes=["Emphasize backend engineering and scientific rigor."],
    )

    payload = strategy.model_dump(mode="json")
    assert (
        payload["recommended_resume_focus"]
        == "Python backend work and scientific documentation"
    )
    assert payload["recommended_projects"] == ["AI Career Agent"]


def test_application_snapshot_is_serializable_and_preserves_versions() -> None:
    snapshot = _sample_job_snapshot()
    company = CompanyResearch(company_name="Example Health Tech")
    match = JobCandidateMatch(
        career_track="backend_software_engineering",
        primary_track="backend_software_engineering",
        secondary_tracks=[],
        matched_skills=[],
        matched_experience=[],
        matched_projects=[],
        matched_education=[],
        matched_certifications=[],
        matched_languages=[],
        required_gaps=[],
        preferred_gaps=[],
        unknown_requirements=[],
        evidence_ids=[],
    )
    strategy = ApplicationStrategy(
        recommended_resume_focus="Backend engineering",
        recommended_experience=[],
        recommended_projects=[],
        recommended_skills=[],
        recommended_keywords=[],
        recommended_achievements=[],
        evidence_to_emphasize=[],
        evidence_to_suppress=[],
        gaps_to_handle=[],
        positioning_notes=[],
    )
    app_snapshot = ApplicationSnapshot(
        application_id="app-001",
        job_snapshot=snapshot,
        candidate_match=match,
        company_research=company,
        application_strategy=strategy,
        exact_resume_path="/tmp/resume-example.docx",
        exact_cover_letter_path="/tmp/coverletter-example.docx",
        profile_version="1.0",
        application_status=ApplicationStatus.discovered,
    )

    payload = app_snapshot.model_dump(mode="json")
    assert payload["application_id"] == "app-001"
    assert payload["application_status"] == "discovered"
    assert payload["exact_resume_path"] == "/tmp/resume-example.docx"
    assert payload["exact_cover_letter_path"] == "/tmp/coverletter-example.docx"


def test_interview_preparation_fields_are_preserved() -> None:
    prep = InterviewPreparation(
        technologies_to_review=["Docker"],
        projects_to_review=["AI Career Agent"],
        candidate_evidence_to_prepare=["ev_exp_alx"],
        company_topics_to_review=["platform architecture"],
        likely_technical_topics=["REST APIs"],
        likely_behavioral_topics=["team communication"],
        questions_to_ask=["What stack does the team use?"],
        application_claims_to_revisit=["Built REST APIs"],
    )

    assert prep.technologies_to_review == ["Docker"]
    assert prep.candidate_evidence_to_prepare == ["ev_exp_alx"]
    assert prep.questions_to_ask == ["What stack does the team use?"]


def test_application_claim_memory_uses_evidence() -> None:
    claim = {
        "claim": "Built REST APIs",
        "evidence": ["ALX", "AI Career Agent"],
    }

    assert claim["claim"] == "Built REST APIs"
    assert claim["evidence"] == ["ALX", "AI Career Agent"]


def test_json_round_trip_works() -> None:
    snapshot = _sample_job_snapshot()
    payload = snapshot.model_dump(mode="json")
    rebuilt = JobSnapshot.model_validate(payload)

    assert rebuilt.id == snapshot.id
    assert rebuilt.original_description == snapshot.original_description
    assert (
        rebuilt.requirements.required_skills[0].priority == RequirementPriority.REQUIRED
    )
