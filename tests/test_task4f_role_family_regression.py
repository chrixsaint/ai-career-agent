from __future__ import annotations

import pytest

from app.services.assistance.document_generator import DocumentGenerator
from app.services.assistance.job_analysis import (
    JobRequirements,
    RequirementItem,
    RequirementPriority,
)
from app.services.assistance.profile_data import MASTER_CANDIDATE_PROFILE
from app.services.assistance.resume_tailoring_strategy import (
    build_resume_tailoring_strategy,
)
from tests.test_task3_experience_project_presentation import _job_snapshot


def _strategy_context(role: str, requirements: tuple[str, ...]) -> tuple[object, ...]:
    job = _job_snapshot(
        role=role,
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name=name, priority=RequirementPriority.REQUIRED)
                for name in requirements
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    context = DocumentGenerator._cover_letter_evidence_context(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        company_research=None,
    )
    plan = DocumentGenerator._cover_letter_narrative_plan(
        context=context,
        tailoring_strategy=strategy,
    )
    return job, strategy, context, plan


@pytest.mark.parametrize(
    ("role", "requirements", "expected_experience", "expected_project"),
    [
        (
            "Backend Software Engineer",
            ("Python", "FastAPI", "SQL"),
            {"ALX"},
            {"AI_CAREER_AGENT_REPOSITORY"},
        ),
        (
            "General Software Engineer",
            ("Python", "JavaScript"),
            {"ALX"},
            {"AI_CAREER_AGENT_REPOSITORY"},
        ),
        ("AI Engineer", ("Python",), {"ALX"}, {"AI_CAREER_AGENT_REPOSITORY"}),
        (
            "Data Engineering",
            ("Python", "SQL", "PostgreSQL"),
            {"ALX"},
            {"AI_CAREER_AGENT_REPOSITORY"},
        ),
        (
            "Data Analyst",
            ("SQL", "quantitative data analysis"),
            {"ALX", "biomedical_cv"},
            set(),
        ),
        ("QA Engineer", ("pytest", "Git"), {"ALX"}, {"AI_CAREER_AGENT_REPOSITORY"}),
        ("Software Testing", ("testing and debugging",), {"ALX"}, set()),
        (
            "Technical Support",
            ("troubleshooting", "communication"),
            {"ALX", "biomedical_cv"},
            {"AI_CAREER_AGENT_REPOSITORY"},
        ),
        (
            "Customer Support",
            ("customer support",),
            {"ALX", "biomedical_cv"},
            {"AI_CAREER_AGENT_REPOSITORY"},
        ),
        (
            "Technical Customer Success",
            ("SQL", "troubleshooting"),
            {"ALX", "biomedical_cv"},
            {"AI_CAREER_AGENT_REPOSITORY"},
        ),
        ("UX", ("frontend integration",), {"ALX"}, set()),
        ("UX Research", ("collaboration", "problem solving"), set(), set()),
        (
            "UX + AI",
            ("Python", "collaboration"),
            {"ALX"},
            {"AI_CAREER_AGENT_REPOSITORY"},
        ),
        ("Marketing", ("marketing",), set(), set()),
        ("Finance", ("finance",), set(), set()),
        ("Working Student", ("Python",), {"ALX"}, {"AI_CAREER_AGENT_REPOSITORY"}),
        ("Completely Unfamiliar", (), set(), set()),
    ],
)
def test_conventional_role_matrix_is_grounded(
    role: str,
    requirements: tuple[str, ...],
    expected_experience: set[str],
    expected_project: set[str],
) -> None:
    _, _, context, plan = _strategy_context(role, requirements)
    experience_ids = {item.source_id for item in context.selected_experiences}
    project_ids = {item.source_id for item in context.selected_projects}
    assert expected_experience <= experience_ids
    assert expected_project <= project_ids
    assert plan.grounding_status in {
        "grounded_direct",
        "grounded_transferable",
        "insufficient",
    }
    assert all(
        item.source_type == "experience" for item in context.selected_experiences
    )
    assert all(item.source_type == "project" for item in context.selected_projects)


@pytest.mark.parametrize(
    ("role", "requirements", "required_experience", "forbidden_experience"),
    [
        (
            "Logistics",
            ("logistics operations", "coordination"),
            {"AKIM_POLICE_CLINIC"},
            {"LUTH_CHEVRON", "biomedical_cv"},
        ),
        (
            "Operations",
            ("operations",),
            {"AKIM_POLICE_CLINIC"},
            {"LUTH_CHEVRON", "biomedical_cv"},
        ),
        (
            "Administrative Assistant",
            ("documentation", "record management"),
            {"AKIM_POLICE_CLINIC"},
            {"LUTH_CHEVRON", "biomedical_cv"},
        ),
        (
            "Documentation Specialist",
            ("documentation",),
            set(),
            {"LUTH_CHEVRON", "biomedical_cv"},
        ),
        (
            "Laboratory Assistant",
            ("laboratory research",),
            {"biomedical_cv", "LUTH_CHEVRON"},
            set(),
        ),
        (
            "Laboratory / Biotech",
            ("molecular biology research",),
            {"biomedical_cv", "LUTH_CHEVRON"},
            set(),
        ),
        (
            "Biomedical Engineering",
            ("biomedical engineering", "biomaterials"),
            {"biomedical_cv", "LUTH_CHEVRON"},
            set(),
        ),
        (
            "Biomedical Research",
            ("biomedical research",),
            {"biomedical_cv", "LUTH_CHEVRON"},
            set(),
        ),
        (
            "Molecular Biology",
            ("molecular biology",),
            {"biomedical_cv", "LUTH_CHEVRON"},
            set(),
        ),
        (
            "Biomedical QA",
            ("biomedical engineering", "quality control"),
            {"biomedical_cv", "AKIM_POLICE_CLINIC"},
            set(),
        ),
        (
            "General QA/QC",
            ("quality control",),
            {"AKIM_POLICE_CLINIC"},
            {"LUTH_CHEVRON", "biomedical_cv"},
        ),
        (
            "Healthcare Clinic",
            ("laboratory research",),
            {"AKIM_POLICE_CLINIC", "LUTH_CHEVRON"},
            set(),
        ),
        (
            "Graduate Research",
            ("graduate research",),
            set(),
            {"LUTH_CHEVRON", "AKIM_POLICE_CLINIC"},
        ),
    ],
)
def test_scientific_operations_and_quality_matrix(
    role: str,
    requirements: tuple[str, ...],
    required_experience: set[str],
    forbidden_experience: set[str],
) -> None:
    _, _, context, _ = _strategy_context(role, requirements)
    selected = {item.source_id for item in context.selected_experiences}
    assert required_experience <= selected
    assert not selected & forbidden_experience


def test_laboratory_data_preserves_scientific_quantitative_evidence() -> None:
    _, _, context, plan = _strategy_context(
        "Laboratory Data Analyst",
        ("laboratory research", "quantitative data analysis"),
    )
    selected = {item.source_id for item in context.selected_experiences}
    assert "biomedical_cv" in selected
    assert "Quantitative Data Analysis" in context.selected_capabilities
    assert plan.quantitative_proof


def test_operations_technology_preserves_akim_and_software_without_luth() -> None:
    _, _, context, _ = _strategy_context(
        "Operations and Technology",
        ("operations", "Python"),
    )
    experience_ids = {item.source_id for item in context.selected_experiences}
    project_ids = {item.source_id for item in context.selected_projects}
    assert "AKIM_POLICE_CLINIC" in experience_ids
    assert "LUTH_CHEVRON" not in experience_ids
    assert "AI_CAREER_AGENT_REPOSITORY" in project_ids


def test_logistics_technology_preserves_akim_and_software_without_laboratory() -> None:
    _, _, context, _ = _strategy_context(
        "Logistics and Technology",
        ("logistics operations", "Python"),
    )
    assert "AKIM_POLICE_CLINIC" in {
        item.source_id for item in context.selected_experiences
    }
    assert "LUTH_CHEVRON" not in {
        item.source_id for item in context.selected_experiences
    }
    assert "AI_CAREER_AGENT_REPOSITORY" in {
        item.source_id for item in context.selected_projects
    }


def test_healthcare_software_does_not_expand_without_scientific_requirement() -> None:
    _, _, context, _ = _strategy_context(
        "Healthcare and Software", ("healthcare", "Python")
    )
    selected = {item.source_id for item in context.selected_experiences}
    assert "AI_CAREER_AGENT_REPOSITORY" in {
        item.source_id for item in context.selected_projects
    }
    assert "LUTH_CHEVRON" not in selected
    assert "biomedical_cv" not in selected


def test_customer_representative_technology_has_no_support_employment() -> None:
    _, _, context, plan = _strategy_context(
        "Customer Representative and Technology",
        ("customer experience", "Python"),
    )
    assert all(
        "support" not in item.display_name.lower()
        for item in context.selected_experiences
    )
    assert all(
        "customer support" not in item.display_name.lower()
        for item in context.selected_experiences
    )
    assert plan.grounding_status in {"grounded_direct", "insufficient"}


def test_project_training_and_research_boundaries_remain_stable() -> None:
    _, _, context, _ = _strategy_context("Backend Software Engineer", ("Python",))
    assert all(item.source_type == "project" for item in context.selected_projects)
    assert all(
        item.source_id != "AI_CAREER_AGENT_REPOSITORY"
        for item in context.selected_experiences
    )
    alx = next(item for item in context.selected_experiences if item.source_id == "ALX")
    assert "Training" not in alx.display_name
    research = next(
        item
        for item in MASTER_CANDIDATE_PROFILE.experience
        if item.source == "biomedical_cv"
    )
    assert research.employment_type == "Research"


def test_repeated_strategy_context_and_plan_are_deterministic() -> None:
    first = _strategy_context("Operations and Technology", ("operations", "Python"))
    second = _strategy_context("Operations and Technology", ("operations", "Python"))
    first_snapshot = (
        first[1].model_dump(),
        first[2],
        first[3],
    )
    second_snapshot = (
        second[1].model_dump(),
        second[2],
        second[3],
    )
    assert first_snapshot == second_snapshot
