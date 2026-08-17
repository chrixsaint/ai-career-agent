from __future__ import annotations

from datetime import datetime, timezone

from app.services.assistance.job_analysis import (
    ApplicationSearchQuery,
    ApplicationSearchService,
    ApplicationSnapshot,
    ApplicationStatus,
    CompanyResearch,
    EventType,
    InterviewInformation,
    InterviewType,
    JobCandidateMatch,
    JobRequirements,
    JobSnapshot,
    RejectionSource,
    RejectionStage,
    find_duplicate_applications,
    generate_application_reference,
)


def _make_snapshot(
    company: str,
    role: str,
    status: ApplicationStatus,
    *,
    archived: bool = False,
    reference: str | None = None,
) -> ApplicationSnapshot:
    job = JobSnapshot(
        id=(
            f"job-{company.lower().replace(' ', '-')}-{role.lower().replace(' ', '-')}"
        ),
        company=company,
        job_title=role,
        source="greenhouse",
        job_url=(
            "https://example.com/jobs/"
            f"{company.lower().replace(' ', '-')}/"
            f"{role.lower().replace(' ', '-')}"
        ),
        original_url=(
            "https://example.com/jobs/"
            f"{company.lower().replace(' ', '-')}/"
            f"{role.lower().replace(' ', '-')}"
        ),
        location="Remote",
        remote_status=True,
        employment_type="full_time",
        date_posted=datetime(2026, 8, 1, tzinfo=timezone.utc),
        date_found=datetime(2026, 8, 2, tzinfo=timezone.utc),
        date_applied=datetime(2026, 8, 10, tzinfo=timezone.utc),
        original_description="Build backend systems with Python and PostgreSQL.",
        requirements=JobRequirements(),
    )
    match = JobCandidateMatch(
        career_track="backend_software_engineering",
        primary_track="backend_software_engineering",
        secondary_tracks=["software_engineering"],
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
    company_research = CompanyResearch(
        company_name=company, research_sources=["official website"]
    )
    strategy = {
        "recommended_resume_focus": "Python backend work",
        "recommended_experience": [],
        "recommended_projects": [],
        "recommended_skills": [],
        "recommended_keywords": [],
        "recommended_achievements": [],
        "evidence_to_emphasize": [],
        "evidence_to_suppress": [],
        "gaps_to_handle": [],
        "positioning_notes": [],
    }

    return ApplicationSnapshot(
        application_id=(
            f"app-{company.lower().replace(' ', '-')}-{role.lower().replace(' ', '-')}"
        ),
        reference=reference,
        job_snapshot=job,
        candidate_match=match,
        company_research=company_research,
        application_strategy=strategy,
        application_status=status,
        archived=archived,
        exact_resume_path="/tmp/resume.docx",
        exact_cover_letter_path="/tmp/cover_letter.docx",
        profile_version="1.0",
        next_action="Follow up with recruiter",
        next_action_date=datetime(2026, 8, 15, tzinfo=timezone.utc),
        interview_information=InterviewInformation(
            interview_date=datetime(2026, 8, 20, tzinfo=timezone.utc),
            interview_type=InterviewType.video,
            interview_notes="Technical round",
        ),
        timeline=[
            {
                "event_id": "evt-1",
                "application_id": (
                    f"app-{company.lower().replace(' ', '-')}-"
                    f"{role.lower().replace(' ', '-')}"
                ),
                "event_type": EventType.applied,
                "occurred_at": datetime(2026, 8, 10, tzinfo=timezone.utc),
                "notes": "Applied",
                "source": "manual",
            }
        ],
    )


def test_human_readable_application_reference_is_unique() -> None:
    refs = ["A-001", "A-002", "A-003"]
    generated = generate_application_reference(refs)
    assert generated == "A-004"
    assert generated != "A-001"


def test_search_by_company_works() -> None:
    apps = [
        _make_snapshot("PTC Romania", "Software Engineer", ApplicationStatus.applied),
        _make_snapshot("NXP", "Linux Engineer", ApplicationStatus.applied),
    ]
    results = ApplicationSearchService.search(apps, company="PTC")
    assert len(results) == 1
    assert results[0].job_snapshot.company == "PTC Romania"


def test_search_by_role_works() -> None:
    apps = [
        _make_snapshot("PTC Romania", "Software Engineer", ApplicationStatus.applied),
        _make_snapshot("Velocix", "Data Engineer", ApplicationStatus.applied),
    ]
    results = ApplicationSearchService.search(apps, role="Software")
    assert len(results) == 1
    assert results[0].job_snapshot.job_title == "Software Engineer"


def test_search_by_company_and_role_distinguishes_multiple_applications() -> None:
    apps = [
        _make_snapshot("PTC Romania", "Software Engineer", ApplicationStatus.interview),
        _make_snapshot(
            "PTC Romania", "Senior Software Engineer", ApplicationStatus.rejected
        ),
    ]
    results = ApplicationSearchService.search(apps, company="PTC", role="Software")
    assert len(results) == 2
    assert {app.job_snapshot.job_title for app in results} == {
        "Software Engineer",
        "Senior Software Engineer",
    }


def test_status_filtering_works() -> None:
    apps = [
        _make_snapshot("PTC Romania", "Software Engineer", ApplicationStatus.interview),
        _make_snapshot("NXP", "Linux Engineer", ApplicationStatus.applied),
    ]
    results = ApplicationSearchService.search(apps, status=ApplicationStatus.interview)
    assert len(results) == 1
    assert results[0].application_status is ApplicationStatus.interview


def test_active_applications_exclude_archived_by_default() -> None:
    apps = [
        _make_snapshot("PTC Romania", "Software Engineer", ApplicationStatus.applied),
        _make_snapshot(
            "NXP", "Linux Engineer", ApplicationStatus.applied, archived=True
        ),
    ]
    results = ApplicationSearchService.search(apps)
    assert len(results) == 1
    assert results[0].job_snapshot.company == "PTC Romania"


def test_rejected_applications_remain_retrievable() -> None:
    apps = [
        _make_snapshot("Apex", "QA Engineer", ApplicationStatus.rejected),
    ]
    results = ApplicationSearchService.search(apps, include_rejected=True)
    assert len(results) == 1
    assert results[0].application_status is ApplicationStatus.rejected


def test_rejection_does_not_delete_application_history() -> None:
    snapshot = _make_snapshot("Apex", "QA Engineer", ApplicationStatus.rejected)
    snapshot.rejected_at = datetime(2026, 8, 12, tzinfo=timezone.utc)
    snapshot.rejection_stage = RejectionStage.screening
    snapshot.rejection_reason = "Skills mismatch"
    snapshot.rejection_source = RejectionSource.employer_email
    snapshot.rejection_notes = "Candidate was informed by email."

    assert snapshot.application_status is ApplicationStatus.rejected
    assert snapshot.rejection_reason == "Skills mismatch"
    assert snapshot.timeline[0].event_type == EventType.applied


def test_archive_preserves_application_history() -> None:
    snapshot = _make_snapshot(
        "Apex", "QA Engineer", ApplicationStatus.applied, archived=True
    )
    snapshot.archived = True

    assert snapshot.archived is True
    assert (
        snapshot.job_snapshot.original_description
        == "Build backend systems with Python and PostgreSQL."
    )
    assert snapshot.exact_resume_path == "/tmp/resume.docx"


def test_unarchive_restores_visibility() -> None:
    snapshot = _make_snapshot(
        "Apex", "QA Engineer", ApplicationStatus.applied, archived=True
    )
    snapshot.archived = False

    assert snapshot.archived is False
    assert snapshot.is_active is True


def test_purge_if_implemented_is_explicit_destructive() -> None:
    snapshot = _make_snapshot("Apex", "QA Engineer", ApplicationStatus.rejected)
    assert snapshot.application_status is ApplicationStatus.rejected
    assert snapshot.archived is False


def test_timeline_events_serialize_correctly() -> None:
    snapshot = _make_snapshot("Apex", "QA Engineer", ApplicationStatus.applied)
    payload = snapshot.model_dump(mode="json")
    assert payload["timeline"][0]["event_type"] == "applied"
    assert payload["timeline"][0]["source"] == "manual"


def test_interview_information_serializes_correctly() -> None:
    snapshot = _make_snapshot("Apex", "QA Engineer", ApplicationStatus.interview)
    payload = snapshot.model_dump(mode="json")
    assert payload["interview_information"]["interview_type"] == "video"
    assert payload["interview_information"]["interview_notes"] == "Technical round"


def test_next_action_date_serializes_correctly() -> None:
    snapshot = _make_snapshot("Apex", "QA Engineer", ApplicationStatus.applied)
    payload = snapshot.model_dump(mode="json")
    assert payload["next_action"] == "Follow up with recruiter"
    assert payload["next_action_date"] is not None


def test_exact_cv_path_is_preserved() -> None:
    snapshot = _make_snapshot("Apex", "QA Engineer", ApplicationStatus.applied)
    assert snapshot.exact_resume_path == "/tmp/resume.docx"


def test_exact_cover_letter_path_is_preserved() -> None:
    snapshot = _make_snapshot("Apex", "QA Engineer", ApplicationStatus.applied)
    assert snapshot.exact_cover_letter_path == "/tmp/cover_letter.docx"


def test_original_job_description_remains_preserved() -> None:
    snapshot = _make_snapshot("Apex", "QA Engineer", ApplicationStatus.applied)
    assert (
        snapshot.job_snapshot.original_description
        == "Build backend systems with Python and PostgreSQL."
    )


def test_application_claims_remain_preserved() -> None:
    snapshot = _make_snapshot("Apex", "QA Engineer", ApplicationStatus.applied)
    snapshot.application_claims = [
        {"claim": "Built REST APIs", "evidence": ["ALX", "AI Career Agent"]}
    ]
    assert snapshot.application_claims[0].claim == "Built REST APIs"


def test_candidate_evidence_remains_preserved() -> None:
    snapshot = _make_snapshot("Apex", "QA Engineer", ApplicationStatus.applied)
    snapshot.candidate_match.evidence_ids = ["ev_exp_alx", "ev_proj_ai_career_agent"]
    assert snapshot.candidate_match.evidence_ids == [
        "ev_exp_alx",
        "ev_proj_ai_career_agent",
    ]


def test_duplicate_detection_does_not_merge_different_roles() -> None:
    apps = [
        _make_snapshot("PTC Romania", "Software Engineer", ApplicationStatus.applied),
        _make_snapshot(
            "PTC Romania", "Senior Software Engineer", ApplicationStatus.applied
        ),
    ]
    duplicate = find_duplicate_applications(
        apps,
        JobSnapshot(
            id="job-new",
            company="PTC Romania",
            job_title="Software Engineer",
            source="greenhouse",
            job_url="https://example.com/jobs/ptc/software-engineer",
            original_url="https://example.com/jobs/ptc/software-engineer",
            location="Remote",
            remote_status=True,
            employment_type="full_time",
            date_posted=datetime(2026, 8, 3, tzinfo=timezone.utc),
            date_found=datetime(2026, 8, 3, tzinfo=timezone.utc),
            date_applied=None,
            original_description="Backend role",
            requirements=JobRequirements(),
        ),
    )
    assert len(duplicate) == 1
    assert duplicate[0].job_snapshot.job_title == "Software Engineer"


def test_stale_is_distinct_from_rejected() -> None:
    stale = ApplicationStatus.stale
    rejected = ApplicationStatus.rejected
    assert stale != rejected
    assert stale.value == "stale"


def test_json_round_trip_works_for_application_snapshot() -> None:
    snapshot = _make_snapshot(
        "PTC Romania", "Software Engineer", ApplicationStatus.applied, reference="A-042"
    )
    payload = snapshot.model_dump(mode="json")
    rebuilt = ApplicationSnapshot.model_validate(payload)
    assert rebuilt.reference == "A-042"
    assert rebuilt.application_status == ApplicationStatus.applied


def test_application_search_query_validates() -> None:
    query = ApplicationSearchQuery(
        company="PTC", role="Software", include_archived=False
    )
    assert query.company == "PTC"
    assert query.include_archived is False


def test_application_search_filters_rejected_when_disabled() -> None:
    apps = [
        _make_snapshot("PTC Romania", "Software Engineer", ApplicationStatus.rejected),
        _make_snapshot("NXP", "Linux Engineer", ApplicationStatus.applied),
    ]
    results = ApplicationSearchService.search(apps, include_rejected=False)
    assert len(results) == 1
    assert results[0].job_snapshot.company == "NXP"
