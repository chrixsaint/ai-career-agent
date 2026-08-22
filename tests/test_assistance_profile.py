from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.services.assistance.profile import (
    AchievementEntry,
    CareerTrack,
    CertificationEntry,
    ContactInformation,
    EducationEntry,
    EvidenceItem,
    EvidenceStrength,
    ExperienceEntry,
    LanguageEntry,
    MasterCandidateProfile,
    ProjectEntry,
    SkillCategory,
    SkillEntry,
    SkillProficiency,
    SourceType,
    TargetRolePreferences,
)
from app.services.assistance.profile_data import MASTER_CANDIDATE_PROFILE


def _sample_profile() -> MasterCandidateProfile:
    return MasterCandidateProfile(
        profile_version="1.0",
        contact=ContactInformation(
            full_name="Jane Doe",
            email="jane.doe@example.com",
            phone="+123456789",
            city="Bucharest",
            country="Romania",
            linkedin_url="https://www.linkedin.com/in/janedoe",
            github_url="https://github.com/janedoe",
            portfolio_url="https://janedoe.dev",
        ),
        headline="Biomedical engineer and software-minded problem solver",
        professional_summary=(
            "Applied scientist and engineer with multidisciplinary experience."
        ),
        career_tracks=[
            CareerTrack.BIOMEDICAL_ENGINEERING,
            CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
        ],
        education=[
            EducationEntry(
                institution=(
                    "National University of Science and Technology "
                    "POLITEHNICA Bucharest"
                ),
                degree="M.Sc.",
                field_of_study="Biomedical Engineering",
                location="Bucharest, Romania",
                start_date="2024",
                end_date="2026",
                description="Smart Biomaterials and Applications",
                relevant_coursework=["Biomaterials", "Tissue Engineering"],
                career_tracks=[CareerTrack.BIOMEDICAL_ENGINEERING],
                evidence_ids=["edu-001"],
                source="academic",
            )
        ],
        experience=[
            ExperienceEntry(
                organization="University Lab",
                title="Research Assistant",
                location="Bucharest, Romania",
                start_date="2024",
                end_date="2025",
                employment_type="Part-time",
                summary="Performed biomaterials characterization and data analysis.",
                responsibilities=["Prepared samples", "Recorded data"],
                achievements=["Recorded quantitative experimental results."],
                technologies=["SEM", "ATR-FTIR", "Python"],
                skills=["Data analysis", "Technical documentation"],
                career_tracks=[CareerTrack.BIOMEDICAL_ENGINEERING],
                evidence_ids=["exp-001"],
                source="employment",
            )
        ],
        projects=[
            ProjectEntry(
                name="AI Career Agent",
                description="Local AI-powered job application assistant.",
                role="Lead developer",
                status="active",
                repository_url="https://github.com/janedoe/ai-career-agent",
                live_url=None,
                technologies=["Python", "PostgreSQL", "FastAPI", "pytest"],
                skills=["Backend engineering", "CLI development"],
                achievements=["Built local job ingestion and recommendation logic."],
                responsibilities=["Implemented data model and orchestration."],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.SOFTWARE_ENGINEERING,
                ],
                evidence_ids=["proj-001"],
                source="project_repository",
            )
        ],
        skills=[
            SkillEntry(
                name="Python",
                category=SkillCategory.PROGRAMMING_LANGUAGE,
                proficiency=SkillProficiency.STRONG,
                years_experience=2,
                evidence_ids=["skill-001"],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.DATA_AUTOMATION,
                ],
                aliases=["Python 3", "py"],
            )
        ],
        certifications=[],
        languages=[
            LanguageEntry(
                language="English",
                proficiency="Fluent",
                evidence_ids=["lang-001"],
            )
        ],
        achievements=[
            AchievementEntry(
                title="Experimental reporting",
                description=(
                    "Maintained structured records for analytical testing workflows."
                ),
                metric="15+ clinical specimens daily",
                context="Research lab",
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.QUALITY_OPERATIONS,
                ],
                evidence_ids=["ach-001"],
                source="employment",
            )
        ],
        evidence=[
            EvidenceItem(
                id="exp-001",
                claim=(
                    "Performed biomaterials characterization and quantitative "
                    "data analysis."
                ),
                source_type=SourceType.EMPLOYMENT,
                source_reference="University Lab internship record",
                verified=True,
                allowed_career_tracks=[CareerTrack.BIOMEDICAL_ENGINEERING],
                strength=EvidenceStrength.MODERATE,
                notes="Source-backed lab workflow evidence.",
            )
        ],
        target_role_preferences=TargetRolePreferences(
            preferred_titles=["Backend Engineer", "Software Engineer"],
            preferred_seniority=["entry_level", "junior", "associate"],
            preferred_locations=["Romania", "Remote"],
            remote_preference=True,
            relocation_preference=False,
            industries=["Biotechnology", "Healthcare technology"],
            excluded_industries=[],
            preferred_career_tracks=[
                CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                CareerTrack.SOFTWARE_ENGINEERING,
            ],
        ),
        notes="This is a source-backed candidate profile for later résumé generation.",
    )


def test_minimal_valid_master_candidate_profile() -> None:
    profile = MasterCandidateProfile(
        profile_version="1.0",
        contact=ContactInformation(
            full_name="Jane Doe",
            email="jane.doe@example.com",
        ),
        headline="Candidate",
        professional_summary="Experienced professional.",
        career_tracks=[CareerTrack.GRADUATE_INTERNSHIP],
    )

    assert profile.profile_version == "1.0"
    assert profile.contact.full_name == "Jane Doe"
    assert profile.career_tracks == [CareerTrack.GRADUATE_INTERNSHIP]
    assert profile.education == []
    assert profile.experience == []
    assert profile.projects == []
    assert profile.skills == []
    assert profile.certifications == []
    assert profile.languages == []
    assert profile.achievements == []
    assert profile.evidence == []


def test_full_nested_master_candidate_profile() -> None:
    profile = _sample_profile()

    assert profile.contact.email == "jane.doe@example.com"
    assert str(profile.projects[0].repository_url) == (
        "https://github.com/janedoe/ai-career-agent"
    )
    assert profile.skills[0].aliases == ["Python 3", "py"]
    assert profile.target_role_preferences.remote_preference is True
    assert profile.evidence[0].strength == EvidenceStrength.MODERATE


def test_alx_certificate_provenance_and_training_representation() -> None:
    certificate = next(
        item
        for item in MASTER_CANDIDATE_PROFILE.evidence
        if item.id == "ev_cert_alx_software_engineering"
    )
    alx = next(
        item
        for item in MASTER_CANDIDATE_PROFILE.experience
        if item.organization == "ALX Africa"
    )

    assert certificate.verified is True
    assert certificate.strength == EvidenceStrength.STRONG
    assert certificate.source_reference == "ALX Software Engineering certificate"
    assert "ALX Software Engineering Programme" in certificate.claim
    assert "Back-end specialization" in certificate.claim
    assert "30 August 2024" in certificate.claim
    assert alx.title == "ALX Software Engineering Programme — Back-end Specialization"
    assert alx.start_date == "Sep 2023"
    assert alx.end_date == "Aug 2024"
    assert alx.employment_type == "Training"
    assert alx.evidence_ids == [
        "ev_exp_alx",
        "ev_skill_mysql",
        "ev_cert_alx_software_engineering",
    ]
    assert "Present" not in (alx.start_date or "")
    assert "Present" not in (alx.end_date or "")


def test_contact_information_model() -> None:
    contact = ContactInformation(
        full_name="Jane Doe",
        email="jane@example.com",
        phone="+123456789",
        city="Lafia",
        country="Nigeria",
        linkedin_url="https://www.linkedin.com/in/jane-doe",
        github_url="https://github.com/jane-doe",
    )

    assert contact.city == "Lafia"
    assert str(contact.linkedin_url).startswith("https://")
    assert contact.github_url is not None


def test_education_entry_model() -> None:
    education = EducationEntry(
        institution="Federal University of Lafia",
        degree="B.Sc.",
        field_of_study="Biochemistry",
        location="Lafia, Nigeria",
        start_date="2016",
        end_date="2021",
        description="Undergraduate studies in biochemistry",
        relevant_coursework=["Analytical Chemistry", "Biochemistry"],
        career_tracks=[CareerTrack.BIOMEDICAL_ENGINEERING],
        evidence_ids=["edu-002"],
        source="academic",
    )

    assert education.degree == "B.Sc."
    assert education.career_tracks == [CareerTrack.BIOMEDICAL_ENGINEERING]
    assert education.evidence_ids == ["edu-002"]


def test_experience_entry_model() -> None:
    experience = ExperienceEntry(
        organization="LabCore",
        title="Laboratory Technician",
        location="Abuja, Nigeria",
        start_date="2022",
        end_date="2023",
        employment_type="Full-time",
        summary="Performed compliant sample handling and documentation.",
        responsibilities=["Prepared specimens", "Maintained records"],
        achievements=["Maintained documentation quality."],
        technologies=["PCR", "SOPs"],
        skills=["Documentation", "Quality control"],
        career_tracks=[CareerTrack.LABORATORY_BIOTECH, CareerTrack.QUALITY_OPERATIONS],
        evidence_ids=["exp-002"],
        source="employment",
    )

    assert experience.organization == "LabCore"
    assert experience.achievements == ["Maintained documentation quality."]
    assert experience.responsibilities[0] == "Prepared specimens"


def test_project_entry_model() -> None:
    project = ProjectEntry(
        name="Job Ingestion Service",
        description="Collects and normalizes jobs from multiple sources.",
        role="Maintainer",
        status="active",
        repository_url="https://github.com/example/job-ingestion-service",
        live_url=None,
        technologies=["Python", "SQLModel", "PostgreSQL"],
        skills=["Normalization", "Persistence"],
        achievements=["Structured ingestion pipeline."],
        responsibilities=["Implemented persistence and deduplication."],
        career_tracks=[
            CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
            CareerTrack.DATA_AUTOMATION,
        ],
        evidence_ids=["proj-002"],
        source="project_repository",
    )

    assert project.status == "active"
    assert project.live_url is None
    assert str(project.repository_url).startswith("https://")


def test_skill_entry_model() -> None:
    skill = SkillEntry(
        name="PostgreSQL",
        category=SkillCategory.DATABASE,
        proficiency=SkillProficiency.STRONG,
        years_experience=1,
        evidence_ids=["skill-002"],
        career_tracks=[CareerTrack.BACKEND_SOFTWARE_ENGINEERING],
        aliases=["Postgres", "PostgreSQL database"],
    )

    assert skill.name == "PostgreSQL"
    assert skill.category == SkillCategory.DATABASE
    assert skill.aliases == ["Postgres", "PostgreSQL database"]
    assert skill.years_experience == 1


def test_certification_entry_model() -> None:
    certification = CertificationEntry(
        name="Google Data Analytics",
        issuer="Google",
        issue_date="2023-05",
        expiry_date=None,
        credential_id="ABC123",
        credential_url="https://example.com/certificate/ABC123",
        description="Certificate in data analytics fundamentals.",
        career_tracks=[CareerTrack.DATA_AUTOMATION],
        evidence_ids=["cert-001"],
    )

    assert certification.issuer == "Google"
    assert certification.credential_id == "ABC123"
    assert certification.career_tracks == [CareerTrack.DATA_AUTOMATION]


def test_language_entry_model() -> None:
    language = LanguageEntry(
        language="Romanian",
        proficiency="Beginner",
        evidence_ids=["lang-002"],
    )

    assert language.language == "Romanian"
    assert language.proficiency == "Beginner"


def test_achievement_entry_model() -> None:
    achievement = AchievementEntry(
        title="Analytical precision",
        description="Maintained effective specimen handling workflow.",
        metric="15+ clinical specimens daily",
        context="Clinical lab",
        career_tracks=[CareerTrack.QUALITY_OPERATIONS],
        evidence_ids=["ach-002"],
        source="employment",
    )

    assert achievement.metric == "15+ clinical specimens daily"
    assert achievement.source == "employment"


def test_evidence_item_model() -> None:
    evidence = EvidenceItem(
        id="ev-001",
        claim="Developed laboratory documentation process.",
        source_type=SourceType.EMPLOYMENT,
        source_reference="Lab archive",
        verified=True,
        allowed_career_tracks=[CareerTrack.QUALITY_OPERATIONS],
        strength=EvidenceStrength.STRONG,
        notes="Documented a structured workflow.",
    )

    assert evidence.allowed_career_tracks == [CareerTrack.QUALITY_OPERATIONS]
    assert evidence.verified is True
    assert evidence.strength is EvidenceStrength.STRONG


def test_target_role_preferences_model() -> None:
    preferences = TargetRolePreferences(
        preferred_titles=["Backend Engineer", "QA Analyst"],
        preferred_seniority=["entry_level", "junior"],
        preferred_locations=["Remote", "Romania"],
        remote_preference=True,
        relocation_preference=False,
        industries=["Biotech", "Software"],
        excluded_industries=["Finance"],
        preferred_career_tracks=[CareerTrack.BACKEND_SOFTWARE_ENGINEERING],
    )

    assert preferences.remote_preference is True
    assert preferences.preferred_career_tracks == [
        CareerTrack.BACKEND_SOFTWARE_ENGINEERING
    ]
    assert preferences.excluded_industries == ["Finance"]


def test_multiple_career_tracks_are_valid() -> None:
    profile = MasterCandidateProfile(
        profile_version="1.0",
        contact=ContactInformation(full_name="Jane Doe", email="jane@example.com"),
        headline="Candidate",
        professional_summary="Candidate summary.",
        career_tracks=[
            CareerTrack.TECHNICAL_SUPPORT,
            CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
        ],
    )

    assert profile.career_tracks == [
        CareerTrack.TECHNICAL_SUPPORT,
        CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
    ]


def test_skill_aliases_are_preserved() -> None:
    skill = SkillEntry(
        name="Python",
        category=SkillCategory.PROGRAMMING_LANGUAGE,
        proficiency=SkillProficiency.ADVANCED,
        evidence_ids=["s-1"],
        career_tracks=[CareerTrack.SOFTWARE_ENGINEERING],
        aliases=["Python 3", "py"],
    )

    assert skill.aliases == ["Python 3", "py"]


def test_multiple_evidence_ids_are_preserved() -> None:
    evidence = EvidenceItem(
        id="ev-2",
        claim="Handled multiple analytical workflows.",
        source_type=SourceType.CV,
        source_reference="cv.pdf",
        verified=True,
        allowed_career_tracks=[
            CareerTrack.BIOMEDICAL_ENGINEERING,
            CareerTrack.QUALITY_OPERATIONS,
        ],
        strength=EvidenceStrength.WEAK,
        notes="Multiple evidence references",
    )

    assert evidence.allowed_career_tracks == [
        CareerTrack.BIOMEDICAL_ENGINEERING,
        CareerTrack.QUALITY_OPERATIONS,
    ]


def test_project_with_github_url_and_no_live_deployment() -> None:
    project = ProjectEntry(
        name="AI Career Agent",
        description="Runs locally and tracks AI job application workflows.",
        role="Owner",
        status="active",
        repository_url="https://github.com/example/ai-career-agent",
        technologies=["Python", "FastAPI"],
        skills=["Backend engineering"],
        achievements=[],
        responsibilities=["Prepared project architecture."],
        career_tracks=[CareerTrack.SOFTWARE_ENGINEERING],
        evidence_ids=["proj-003"],
        source="project_repository",
    )

    assert str(project.repository_url) == "https://github.com/example/ai-career-agent"
    assert project.live_url is None
    assert project.status == "active"


def test_optional_fields_are_supported() -> None:
    contact = ContactInformation(
        full_name="Jane Doe",
        email="jane@example.com",
        phone=None,
        city=None,
        country=None,
        linkedin_url=None,
        github_url=None,
        portfolio_url=None,
    )

    assert contact.phone is None
    assert contact.linkedin_url is None
    assert contact.github_url is None
    assert contact.portfolio_url is None


def test_invalid_blank_required_fields() -> None:
    with pytest.raises(ValidationError):
        ContactInformation(full_name="", email="jane@example.com")

    with pytest.raises(ValidationError):
        MasterCandidateProfile(
            profile_version="",
            contact=ContactInformation(full_name="Jane Doe", email="jane@example.com"),
            headline="Candidate",
            professional_summary="Candidate summary.",
            career_tracks=[CareerTrack.GRADUATE_INTERNSHIP],
        )


def test_invalid_enum_values() -> None:
    with pytest.raises(ValidationError):
        MasterCandidateProfile(
            profile_version="1.0",
            contact=ContactInformation(full_name="Jane Doe", email="jane@example.com"),
            headline="Candidate",
            professional_summary="Candidate summary.",
            career_tracks=["not_a_valid_track"],
        )

    with pytest.raises(ValidationError):
        SkillEntry(
            name="Python",
            category="not_a_real_category",
            proficiency=SkillProficiency.STRONG,
            evidence_ids=["s-1"],
            career_tracks=[CareerTrack.SOFTWARE_ENGINEERING],
        )


def test_json_serialization() -> None:
    profile = _sample_profile()
    payload = profile.model_dump(mode="json")

    assert payload["profile_version"] == "1.0"
    assert payload["career_tracks"][0] == "biomedical_engineering"
    assert payload["skills"][0]["aliases"] == ["Python 3", "py"]
    assert payload["evidence"][0]["strength"] == "moderate"


def test_json_deserialization() -> None:
    profile = _sample_profile()
    payload = profile.model_dump(mode="json")
    rebuilt = MasterCandidateProfile.model_validate(payload)

    assert rebuilt.profile_version == "1.0"
    assert rebuilt.contact.full_name == "Jane Doe"
    assert rebuilt.career_tracks == profile.career_tracks
    assert rebuilt.skills[0].aliases == profile.skills[0].aliases


def test_json_round_trip_equality() -> None:
    profile = _sample_profile()
    payload = profile.model_dump(mode="json")
    rebuilt = MasterCandidateProfile.model_validate(payload)

    assert rebuilt.model_dump(mode="json") == payload


def test_nested_data_preservation() -> None:
    profile = _sample_profile()
    assert profile.education[0].relevant_coursework == [
        "Biomaterials",
        "Tissue Engineering",
    ]
    assert profile.projects[0].career_tracks == [
        CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
        CareerTrack.SOFTWARE_ENGINEERING,
    ]
    assert profile.evidence[0].source_reference == "University Lab internship record"


def test_masters_profile_preserves_canonical_representation_and_evidence() -> None:
    education = MASTER_CANDIDATE_PROFILE.education[0]
    evidence = next(
        item for item in MASTER_CANDIDATE_PROFILE.evidence if item.id == "ev_edu_msc"
    )

    assert education.degree == (
        "M.Sc. in Biomedical Engineering (Smart Biomaterials and Applications)"
    )
    assert education.institution == (
        "National University of Science and Technology POLITEHNICA Bucharest "
        "(Faculty of Medical Engineering)"
    )
    assert education.field_of_study == "Biomedical Engineering"
    assert education.description == "Smart Biomaterials and Applications"
    assert education.location == "Bucharest, Romania"
    assert education.start_date == "2024-10"
    assert education.end_date == "2026-06"
    assert education.evidence_ids == ["ev_edu_msc"]
    assert evidence.verified is True
    assert evidence.strength == EvidenceStrength.STRONG
    assert "Smart Biomaterials and Applications" in evidence.claim
    assert "Faculty of Medical Engineering" in evidence.claim
    assert "Bucharest, Romania" in evidence.claim


def test_canonical_contact_phone_is_preserved() -> None:
    assert MASTER_CANDIDATE_PROFILE.contact.phone == "+40 732598205"


def test_no_accidental_mutation_of_original_nested_objects() -> None:
    profile = _sample_profile()
    duplicate = profile.model_copy(deep=True)
    duplicate.contact.full_name = "Changed Name"
    duplicate.skills[0].aliases.append("updated")

    assert profile.contact.full_name == "Jane Doe"
    assert profile.skills[0].aliases == ["Python 3", "py"]
