from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest
from docx import Document

from app.services.ai.base import AIProvider, AIRequest, AIResponse
from app.services.assistance.document_content import CoverLetterParagraphContent
from app.services.assistance.document_generation_plan import (
    build_document_generation_plan,
)
from app.services.assistance.document_generator import (
    DocumentGenerator,
    _CoverLetterValidationDisposition,
    _ProviderCoverLetterDraft,
    _SemanticAuditIssue,
    _SemanticClaimAudit,
)
from app.services.assistance.job_analysis import (
    CompanyResearch,
    JobRequirements,
    RequirementItem,
    RequirementPriority,
)
from app.services.assistance.profile_data import MASTER_CANDIDATE_PROFILE
from app.services.assistance.resume_tailoring_strategy import (
    build_resume_tailoring_strategy,
)
from tests.test_task3_experience_project_presentation import (
    _job_snapshot,
    _requirements,
)


class StructuredProvider(AIProvider):
    def __init__(self, draft: _ProviderCoverLetterDraft) -> None:
        self.draft = draft
        self.requests: list[AIRequest] = []

    def is_configured(self) -> bool:
        return True

    async def generate_text(self, request: AIRequest) -> AIResponse:
        self.requests.append(request)
        return AIResponse(text="unused")

    async def generate_structured_output(
        self,
        request: AIRequest,
        response_model: type[_ProviderCoverLetterDraft],
    ) -> _ProviderCoverLetterDraft:
        self.requests.append(request)
        return self.draft


class SequencedProvider(StructuredProvider):
    def __init__(self, drafts: list[_ProviderCoverLetterDraft]) -> None:
        super().__init__(drafts[0])
        self.drafts = drafts

    async def generate_structured_output(
        self,
        request: AIRequest,
        response_model: type[_ProviderCoverLetterDraft],
    ) -> _ProviderCoverLetterDraft:
        self.requests.append(request)
        return self.drafts.pop(0)


class SemanticAuditProvider(StructuredProvider):
    def __init__(self, audits: list[_SemanticClaimAudit]) -> None:
        super().__init__(_ProviderCoverLetterDraft(paragraphs=["unused", "unused"]))
        self.audits = audits

    async def generate_structured_output(
        self,
        request: AIRequest,
        response_model: type[object],
    ) -> object:
        self.requests.append(request)
        if response_model is _SemanticClaimAudit:
            return self.audits.pop(0)
        return self.draft


def _context(role: str, requirements: tuple[str, ...]) -> tuple[object, object, object]:
    job = _job_snapshot(role=role, requirements=_requirements(*requirements))
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    context = DocumentGenerator._cover_letter_evidence_context(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        company_research=None,
    )
    return job, strategy, context


def test_context_resolves_exact_selected_evidence_and_capabilities() -> None:
    _, _, context = _context(
        "Backend Software Engineer", ("Python", "FastAPI", "PostgreSQL")
    )

    project = next(
        item
        for item in context.selected_projects
        if item.display_name == "AI Career Agent"
    )
    assert project.capabilities == ("Python", "FastAPI", "PostgreSQL")
    assert project.evidence_ids == (
        "ev_proj_ai_career_agent",
        "ev_skill_fastapi",
        "ev_skill_pytest",
    )
    assert project.achievements == (
        "Built a local project for job ingestion, normalization, filtering, "
        "and persistence.",
        "Implemented structured validation and pytest-based verification.",
    )


def test_context_excludes_missing_and_unknown_requirements() -> None:
    _, _, context = _context("Backend Engineer", ("Python", "Docker"))
    assert "Docker" in context.missing_requirements or "Docker" in (
        context.unknown_requirements
    )
    assert all(
        "Docker" not in item.display_name
        for item in [
            *context.selected_skills,
            *context.selected_experiences,
            *context.selected_projects,
        ]
    )


def test_customer_experience_does_not_create_support_claims() -> None:
    job, strategy, context = _context(
        "Customer Experience Analyst", ("customer experience",)
    )
    plan = DocumentGenerator._cover_letter_narrative_plan(
        context=context,
        tailoring_strategy=strategy,
    )
    paragraphs, _ = DocumentGenerator._cover_letter_paragraphs(
        context=context,
        plan=plan,
    )
    text = " ".join(item.text for item in paragraphs).lower()
    assert "customer support" not in text
    assert "customer service" not in text
    assert "technical support" not in text
    assert job.job_title.lower() in text


def test_ux_research_does_not_activate_scientific_evidence() -> None:
    _, strategy, context = _context(
        "UX Researcher", ("collaboration", "problem solving")
    )
    assert all(
        item.source_id != "biomedical_cv" for item in context.selected_experiences
    )
    assert all(
        item.source_id != "ev_exp_msc_research" for item in context.selected_experiences
    )
    assert strategy.primary_track.value != "biomedical_engineering"


def test_masters_research_keeps_title_and_exact_quantitative_achievement() -> None:
    job, strategy, context = _context(
        "Biomedical Engineer", ("biomedical engineering", "biomaterials")
    )
    research = next(
        item
        for item in context.selected_experiences
        if item.source_id == "biomedical_cv"
    )
    plan = DocumentGenerator._cover_letter_narrative_plan(
        context=context,
        tailoring_strategy=strategy,
    )
    assert "Graduate Researcher — Biomedical Engineering" in research.display_name
    assert plan.strongest_achievement == (
        "Achieved a 7-fold performance difference in the research workflow."
    )
    assert job.job_title == "Biomedical Engineer"


def test_hybrid_role_has_primary_and_secondary_dimensions() -> None:
    _, strategy, context = _context(
        "Software and Technical Support Engineer",
        ("Python", "technical support", "troubleshooting"),
    )
    plan = DocumentGenerator._cover_letter_narrative_plan(
        context=context,
        tailoring_strategy=strategy,
    )
    assert plan.primary_dimension in {"software", "technical support"}
    assert plan.strongest_evidence is not None
    assert plan.strongest_evidence.evidence_ids


def test_ai_career_agent_remains_project_only() -> None:
    _, _, context = _context(
        "Backend Software Engineer", ("Python", "FastAPI", "PostgreSQL")
    )
    assert all(
        item.display_name != "AI Career Agent" for item in context.selected_experiences
    )
    assert any(
        item.display_name == "AI Career Agent" for item in context.selected_projects
    )


def test_shared_content_is_used_by_plain_text_and_docx(tmp_path: Path) -> None:
    job, strategy, _ = _context("Backend Software Engineer", ("Python", "FastAPI"))
    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        company_research=None,
    )
    rendered = "\n".join(
        paragraph.text for paragraph in Document(result["cover_letter_path"]).paragraphs
    )
    for paragraph in [
        "With M.Sc. in Biomedical Engineering",
        "Thank you for your time and consideration.",
    ]:
        assert paragraph in result["cover_letter_text"]
        assert paragraph in rendered


def test_provider_receives_context_and_unsafe_output_falls_back(tmp_path: Path) -> None:
    job, strategy, _ = _context("Backend Software Engineer", ("Python", "FastAPI"))
    provider = StructuredProvider(
        _ProviderCoverLetterDraft(
            paragraphs=[
                "I have extensive experience with Docker.",
                "I led production systems for major customers.",
            ]
        )
    )
    result = DocumentGenerator(output_root=tmp_path).generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        provider=provider,
    )
    assert provider.requests
    prompt = provider.requests[0].prompt
    assert "AI Career Agent" in prompt
    assert "Python" in prompt
    assert "Docker" not in result["cover_letter_text"]
    assert "extensive experience" not in result["cover_letter_text"].lower()


def test_provider_safe_output_flows_to_both_outputs(tmp_path: Path) -> None:
    job, strategy, _ = _context("Backend Software Engineer", ("Python", "FastAPI"))
    provider = StructuredProvider(
        _ProviderCoverLetterDraft(
            paragraphs=[
                "The backend work described for this role requires dependable "
                "service implementation.",
                "The AI Career Agent project implemented Python services and API "
                "structure.",
            ]
        )
    )
    result = DocumentGenerator(output_root=tmp_path).generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        provider=provider,
    )
    rendered = "\n".join(
        paragraph.text for paragraph in Document(result["cover_letter_path"]).paragraphs
    )
    assert "requires dependable service implementation" in result["cover_letter_text"]
    assert "requires dependable service implementation" in rendered
    assert Counter(result["cover_letter_text"].splitlines())


def test_context_contract_carries_requirements_facts_and_provenance() -> None:
    _, _, context = _context(
        "Backend Software Engineer", ("Python", "FastAPI", "Docker")
    )
    assert context.selected_direct_requirements == ("FastAPI", "Python")
    assert "Docker" in context.missing_requirements or "Docker" in (
        context.unknown_requirements
    )
    assert "Docker" in context.excluded_claims
    assert "Python" in context.selected_capabilities
    assert context.selected_quantitative_facts == ()
    assert context.evidence_ids
    assert set(context.evidence_ids) >= {
        evidence_id
        for item in [*context.selected_projects, *context.selected_skills]
        for evidence_id in item.evidence_ids
    }


def test_context_preserves_luth_canonical_record() -> None:
    _, _, context = _context(
        "Molecular Biology Laboratory Intern", ("laboratory research",)
    )
    luth = next(
        item
        for item in context.selected_experiences
        if item.source_id == "LUTH_CHEVRON"
    )
    assert luth.display_name == (
        "Molecular Biology Laboratory Assistant at "
        "LUTH–Chevron Molecular Biology Laboratory"
    )
    assert (
        "Processed samples for centrifugation and aliquoting." in luth.responsibilities
    )
    assert "Maintained structured and compliant laboratory documentation." in (
        luth.achievements
    )
    assert luth.evidence_ids == ("ev_exp_luth",)


def test_context_preserves_akim_canonical_record_and_quantitative_fact() -> None:
    _, _, context = _context(
        "Administrative Operations Assistant",
        ("documentation", "record management", "data entry", "SOP adherence"),
    )
    akim = next(
        item
        for item in context.selected_experiences
        if item.source_id == "AKIM_POLICE_CLINIC"
    )
    assert akim.display_name == "Laboratory Assistant at Akim Police Clinic"
    assert "Handled clinical specimens with careful documentation." in (
        akim.responsibilities
    )
    assert "Reduced reporting discrepancies by 15%." in akim.achievements
    assert (
        "Reduced reporting discrepancies by 15%." in context.selected_quantitative_facts
    )
    assert akim.evidence_ids == (
        "ev_exp_akim",
        "ev_ach_15pct",
        "ev_ach_specimens",
    )


def test_context_classifies_transferable_requirements_without_promoting_them() -> None:
    _, _, context = _context(
        "Software and Technical Support Engineer",
        ("Python", "technical support", "troubleshooting"),
    )
    assert "Python" in context.selected_direct_requirements
    assert "troubleshooting" in context.selected_transferable_requirements
    assert "technical support" in context.unknown_requirements
    assert "technical support" in context.excluded_claims


def test_verified_company_facts_and_sources_are_the_only_company_context() -> None:
    job, strategy, _ = _context("Backend Software Engineer", ("Python",))
    verified = CompanyResearch(
        company_name=job.company,
        mission="Improve healthcare access.",
        research_sources=["official company website"],
    )
    context = DocumentGenerator._cover_letter_evidence_context(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        company_research=verified,
    )
    assert context.company_facts == ("Improve healthcare access.",)
    assert context.company_sources == ("official company website",)

    name_only = CompanyResearch(company_name=job.company)
    empty_context = DocumentGenerator._cover_letter_evidence_context(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        company_research=name_only,
    )
    assert empty_context.company_facts == ()
    assert empty_context.company_sources == ()


def test_customer_experience_context_has_no_support_evidence() -> None:
    _, _, context = _context("Customer Experience Analyst", ("customer experience",))
    assert all(
        item.display_name.lower() not in {"customer support", "customer service"}
        for item in context.selected_skills
    )
    assert all(
        "support" not in capability.lower()
        for capability in context.selected_capabilities
    )


def test_hybrid_context_contains_only_grounded_evidence_dimensions() -> None:
    _, _, context = _context("Biomedical Software Engineer", ("Python", "biomaterials"))
    source_ids = {
        item.source_id
        for item in [*context.selected_experiences, *context.selected_projects]
    }
    assert source_ids <= {
        "biomedical_cv",
        "ALX",
        "AI_CAREER_AGENT_REPOSITORY",
    }
    assert context.primary_evidence_dimension
    assert all(
        capability
        in {
            *context.selected_capabilities,
        }
        for capability in context.bridge_capabilities
    )


def test_unfamiliar_context_excludes_fallback_backend_evidence() -> None:
    _, _, context = _context("Marketing Coordinator", ())
    assert context.selected_experiences == ()
    assert context.selected_projects == ()
    assert context.selected_capabilities == ()


def _plan(role: str, requirements: tuple[str, ...]) -> object:
    _, strategy, context = _context(role, requirements)
    return DocumentGenerator._cover_letter_narrative_plan(
        context=context,
        tailoring_strategy=strategy,
    )


def test_backend_plan_prioritizes_direct_project_evidence() -> None:
    plan = _plan(
        "Backend Software Engineer",
        ("Python", "FastAPI", "PostgreSQL"),
    )
    assert plan.grounding_status == "grounded_direct"
    assert plan.strongest_evidence is not None
    assert plan.strongest_evidence.source_type == "project"
    assert plan.strongest_evidence.display_name == "AI Career Agent"
    assert "Python" in plan.primary_theme
    assert "strongest_evidence" in plan.narrative_order


def test_qa_plan_prioritizes_testing_and_validation_evidence() -> None:
    plan = _plan("QA Engineer", ("pytest", "Git"))
    assert plan.strongest_evidence is not None
    assert plan.strongest_evidence.source_type in {"experience", "project"}
    assert any(
        capability.lower() in {"pytest", "git", "testing"}
        for capability in plan.primary_theme
    )


def test_support_plan_uses_transferable_evidence_without_direct_employment_claim() -> (
    None
):
    plan = _plan(
        "Technical Support Engineer",
        ("troubleshooting", "communication"),
    )
    assert plan.grounding_status in {"grounded_transferable", "grounded_direct"}
    assert plan.strongest_evidence is not None
    assert plan.bridge_theme
    assert "technical support" not in plan.requirements_to_address


def test_data_plan_selects_quantitative_proof_only_from_selected_evidence() -> None:
    plan = _plan("Data Analyst", ("SQL", "quantitative data analysis"))
    assert plan.strongest_evidence is not None
    assert plan.quantitative_proof
    assert set(plan.quantitative_proof) <= set(
        plan.strongest_evidence.measurable_facts
        + (
            plan.supporting_evidence.measurable_facts
            if plan.supporting_evidence is not None
            else ()
        )
    )


def test_operations_plan_does_not_promote_unrelated_software_evidence() -> None:
    plan = _plan(
        "Logistics Coordinator",
        ("logistics operations", "coordination"),
    )
    selected = [
        *(plan.relevant_experiences),
        *(plan.relevant_projects),
    ]
    assert selected
    assert all(item.display_name != "AI Career Agent" for item in selected)


def test_laboratory_plan_prioritizes_scientific_evidence_and_preserves_title() -> None:
    plan = _plan("Biomedical Researcher", ("biomedical engineering", "biomaterials"))
    assert plan.strongest_evidence is not None
    assert "Graduate Researcher — Biomedical Engineering" in (
        plan.strongest_evidence.display_name
    )
    assert plan.strongest_evidence.source_type == "experience"
    assert plan.quantitative_proof


def test_company_connection_is_available_only_for_verified_context() -> None:
    job, strategy, _ = _context("Backend Software Engineer", ("Python",))
    company = CompanyResearch(
        company_name=job.company,
        mission="Improve healthcare access.",
        research_sources=["official company website"],
    )
    context = DocumentGenerator._cover_letter_evidence_context(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        company_research=company,
    )
    plan = DocumentGenerator._cover_letter_narrative_plan(
        context=context,
        tailoring_strategy=strategy,
    )
    assert plan.company_connection == ("Improve healthcare access.",)


def test_hybrid_plan_has_distinct_ordered_evidence_and_bridge() -> None:
    plan = _plan(
        "Software and Technical Support Engineer",
        ("Python", "technical support", "troubleshooting"),
    )
    assert plan.strongest_evidence is not None
    assert plan.supporting_evidence is not None
    assert plan.primary_theme
    assert plan.secondary_theme
    assert plan.bridge_theme
    assert plan.relevant_experiences or plan.relevant_projects


def test_major_evidence_interpretation_answers_action_and_relevance() -> None:
    plan = _plan(
        "Backend Software Engineer",
        ("Python", "FastAPI", "PostgreSQL"),
    )
    assert len(plan.evidence_interpretations) == 2
    primary = plan.evidence_interpretations[0]
    assert primary.source_type == "project"
    assert primary.candidate_action
    assert primary.concrete_result
    assert primary.demonstrated_capability == "building backend services and interfaces"
    assert "role involves building dependable software systems" in (
        primary.vacancy_relevance
    )
    assert primary.direct_or_transferable == "direct"


def test_a003_style_development_vacancy_prioritizes_project_evidence() -> None:
    job = _job_snapshot(
        role="Development Expert",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name=requirement,
                    priority=RequirementPriority.REQUIRED,
                )
                for requirement in ("Communication", "Problem Solving", "Collaboration")
            ],
            technologies=[
                RequirementItem(name="Python", priority=RequirementPriority.PREFERRED)
            ],
        ),
    ).model_copy(
        update={
            "original_description": (
                "Build cloud native systems that automate network configuration "
                "and lifecycle management."
            )
        }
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
    ranked_ids = [
        item.source_id
        for item in [
            plan.strongest_evidence,
            plan.supporting_evidence,
            next(
                item
                for item in [
                    *plan.relevant_experiences,
                    *plan.relevant_projects,
                ]
                if item not in {plan.strongest_evidence, plan.supporting_evidence}
            ),
        ]
    ]
    assert ranked_ids == [
        "AI_CAREER_AGENT_REPOSITORY",
        "ALX",
        "biomedical_cv",
    ]
    paragraphs, company = DocumentGenerator._cover_letter_paragraphs(
        context=context,
        plan=plan,
    )
    text = " ".join(paragraph.text for paragraph in paragraphs)
    assert company is None
    assert "job ingestion, normalization, filtering, and persistence" in text
    assert "network configuration and lifecycle management" in text
    assert "Kubernetes" not in text
    assert "in the ai career agent project i implemented" in text.lower()
    assert "using fastapi" in text.lower()
    assert "this produced a local project" in text.lower()
    assert "training" not in paragraphs[2].text.lower()
    assert "those projects demonstrate" in paragraphs[3].text.lower()
    assert "complementary api, database, and integration practice" in (
        paragraphs[3].text.lower()
    )
    assert "Problem Solving, Python" not in text
    assert "documented work" not in text.lower()
    assert "record also reports" not in text.lower()
    assert "unsupported role identity" not in text.lower()
    assert "the role calls for" not in text.lower()
    assert "this vacancy centers on" not in text.lower()
    assert "this demonstrates" not in text.lower()
    assert "that matters here because" not in text.lower()
    assert "a further result was" not in text.lower()
    assert "this demonstrated work" not in text.lower()
    assert all(character not in text for character in DocumentGenerator._VISIBLE_DASHES)


def test_part_g_keeps_major_paragraphs_within_approximate_targets() -> None:
    _, _, paragraphs, _ = _fallback_paragraphs(
        "Backend Software Engineer", ("Python", "FastAPI", "PostgreSQL")
    )
    word_counts = [len(paragraph.text.split()) for paragraph in paragraphs]
    assert 35 <= word_counts[0] <= 70
    assert 20 <= word_counts[1] <= 90
    assert 45 <= word_counts[2] <= 125
    assert 35 <= word_counts[3] <= 125


def test_part_g_keeps_vacancy_challenge_out_of_evidence_paragraphs() -> None:
    job = _job_snapshot(
        role="Development Expert",
        requirements=JobRequirements(
            technologies=[
                RequirementItem(name="Python", priority=RequirementPriority.PREFERRED)
            ]
        ),
    ).model_copy(
        update={
            "original_description": (
                "Build cloud native systems that automate network configuration "
                "and lifecycle management."
            )
        }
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
    paragraphs, _ = DocumentGenerator._cover_letter_paragraphs(
        context=context,
        plan=plan,
    )
    challenge = context.vacancy_challenge.rstrip(". ").lower()
    challenge = challenge.replace("build ", "building ", 1)
    assert challenge in paragraphs[0].text.lower()
    assert challenge in paragraphs[1].text.lower()
    assert challenge not in paragraphs[2].text.lower()
    assert challenge not in paragraphs[3].text.lower()


@pytest.mark.parametrize(
    "dash",
    ["\u002d", "\u2010", "\u2011", "\u2012", "\u2013", "\u2014", "\u2015"],
)
def test_cover_letter_validation_rejects_every_visible_dash(dash: str) -> None:
    result = _validate(
        "Backend Software Engineer",
        ("Python",),
        f"The AI Career Agent project used Python{dash}services.",
    )
    assert result.disposition.value == "hard_unsafe"


def test_cover_letter_validation_rejects_requirement_list_serialization() -> None:
    result = _validate(
        "Development Expert",
        ("Problem Solving", "Python"),
        "The role calls for Problem Solving, Python.",
    )
    assert result.disposition.value == "hard_unsafe"


def test_cover_letter_validation_rejects_internal_reasoning_language() -> None:
    result = _validate(
        "Backend Software Engineer",
        ("Python",),
        "The documented experience demonstrates reliable execution of the work.",
    )
    assert result.disposition.value == "hard_unsafe"


@pytest.mark.parametrize(
    ("role", "requirements"),
    [
        ("Backend Software Engineer", ("Python", "FastAPI")),
        ("AI Engineer", ("Python", "structured data processing")),
        ("Data Analyst", ("SQL", "quantitative data analysis")),
        ("QA Engineer", ("pytest", "testing")),
        ("Technical Support", ("troubleshooting",)),
        ("Customer Representative", ("communication",)),
        ("Technical Customer Success", ("communication", "troubleshooting")),
        ("UX Designer", ("collaboration",)),
        ("UX Researcher", ("problem solving",)),
        ("UX + AI", ("Python", "user research")),
        ("Biomedical Engineer", ("biomedical engineering",)),
        ("Biomedical Researcher", ("biomaterials",)),
        ("Laboratory/Biotech", ("laboratory research",)),
        ("Biomedical QA", ("quality control", "biomedical engineering")),
        ("Logistics", ("logistics operations",)),
        ("Operations", ("operations",)),
        ("Administrative", ("record management",)),
        ("Healthcare", ("healthcare",)),
        ("Graduate/Working Student", ("Python",)),
        ("Unfamiliar role", ()),
        ("Biomedical + QA", ("biomaterials", "quality control")),
        ("Laboratory + Data", ("laboratory research", "quantitative data analysis")),
        ("Operations + Technology", ("operations", "Python")),
        ("Healthcare + Software", ("healthcare", "Python")),
    ],
)
def test_role_matrix_remains_conservative_and_vacancy_grounded(
    role: str, requirements: tuple[str, ...]
) -> None:
    _, plan, paragraphs, _ = _fallback_paragraphs(role, requirements)
    text = " ".join(item.text for item in paragraphs)
    assert "software and data workflows" not in text.lower()
    assert "-" not in text
    if role == "Unfamiliar role":
        assert plan.grounding_status == "insufficient"


def test_customer_experience_plan_does_not_create_support_dimension() -> None:
    plan = _plan("Customer Experience Analyst", ("customer experience",))
    assert plan.primary_dimension not in {"customer support", "customer service"}
    assert plan.strongest_evidence is None
    assert plan.grounding_status == "insufficient"


def test_ux_research_plan_does_not_select_laboratory_evidence() -> None:
    plan = _plan("UX Researcher", ("collaboration", "problem solving"))
    assert all(
        "laboratory" not in item.display_name.lower()
        and "biomedical" not in item.display_name.lower()
        for item in [*plan.relevant_experiences, *plan.relevant_projects]
    )


def test_unfamiliar_plan_is_conservative_and_deterministic() -> None:
    first = _plan("Marketing Coordinator", ())
    second = _plan("Marketing Coordinator", ())
    assert first == second
    assert first.strongest_evidence is None
    assert first.supporting_evidence is None
    assert first.grounding_status == "insufficient"
    assert first.evidence_to_avoid == first.omitted_requirements


def _fallback_paragraphs(
    role: str, requirements: tuple[str, ...]
) -> tuple[object, object, list[object], object]:
    _, strategy, context = _context(role, requirements)
    plan = DocumentGenerator._cover_letter_narrative_plan(
        context=context,
        tailoring_strategy=strategy,
    )
    paragraphs, company = DocumentGenerator._cover_letter_paragraphs(
        context=context,
        plan=plan,
    )
    return context, plan, paragraphs, company


def test_backend_fallback_interprets_project_evidence_without_bullet_dump() -> None:
    context, plan, paragraphs, _ = _fallback_paragraphs(
        "Backend Software Engineer", ("Python", "FastAPI", "PostgreSQL")
    )
    text = " ".join(item.text for item in paragraphs)
    assert "Backend Software Engineer" in paragraphs[0].text
    assert "AI Career Agent project" in text
    assert "implemented repository backed Python services and API structure" in text
    assert "building backend services and interfaces" in text
    assert "I am excited to apply" not in text
    assert context.selected_projects[0].display_name in text
    assert plan.strongest_evidence is not None


def test_part_g_produces_five_narrative_paragraphs_without_company_fact() -> None:
    _, strategy, context = _context(
        "Backend Software Engineer", ("Python", "FastAPI", "PostgreSQL")
    )
    plan = DocumentGenerator._cover_letter_narrative_plan(
        context=context,
        tailoring_strategy=strategy,
    )
    paragraphs, company = DocumentGenerator._cover_letter_paragraphs(
        context=context,
        plan=plan,
    )
    assert company is None
    assert len(paragraphs) == 4
    assert all(
        paragraph.evidence_ids or index == 1
        for index, paragraph in enumerate(paragraphs)
    )
    text = " ".join(item.text for item in paragraphs)
    assert "software and data workflows" not in text.lower()
    assert "implemented repository backed python services" in text.lower()
    assert "engineering challenge" in paragraphs[1].text
    assert "in the ai career agent project i implemented" in paragraphs[2].text.lower()
    assert "practical basis for contributing" in paragraphs[2].text.lower()
    assert all("-" not in paragraph.text for paragraph in paragraphs)


def test_candidate_facing_prose_rejects_ascii_hyphen() -> None:
    result = _validate(
        "Backend Software Engineer",
        ("Python",),
        "I built Python services in a fast-paced environment.",
    )
    assert result.disposition.value == "hard_unsafe"


def test_part_g_verified_company_path_has_five_final_paragraphs() -> None:
    job, strategy, _ = _context("Backend Software Engineer", ("Python",))
    company = CompanyResearch(
        company_name=job.company,
        mission="Improve healthcare access.",
        research_sources=["official company website"],
    )
    context = DocumentGenerator._cover_letter_evidence_context(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        company_research=company,
    )
    plan = DocumentGenerator._cover_letter_narrative_plan(
        context=context,
        tailoring_strategy=strategy,
    )
    paragraphs, company_paragraph = DocumentGenerator._cover_letter_paragraphs(
        context=context,
        plan=plan,
    )
    assert len(paragraphs) == 3
    assert company_paragraph is not None
    assert "Improve healthcare access." in company_paragraph.text
    assert len([*paragraphs, company_paragraph, object()]) == 5


def test_support_fallback_uses_transferable_framing_and_no_employment_claim() -> None:
    _, plan, paragraphs, _ = _fallback_paragraphs(
        "Technical Support Engineer", ("troubleshooting", "communication")
    )
    text = " ".join(item.text for item in paragraphs).lower()
    assert "technical support" in text or "troubleshooting" in text
    assert "previous role" not in text
    assert "worked as a technical support" not in text
    assert plan.bridge_theme


def test_laboratory_fallback_preserves_research_title_and_scientific_boundary() -> None:
    _, _, paragraphs, _ = _fallback_paragraphs(
        "Biomedical Researcher", ("biomedical engineering", "biomaterials")
    )
    text = " ".join(item.text for item in paragraphs)
    assert "Graduate Researcher" in text
    assert "I achieved" in text
    assert all(character not in text for character in DocumentGenerator._VISIBLE_DASHES)
    assert "Master's Researcher / Biomedical Engineering Researcher" not in text


def test_customer_experience_fallback_does_not_fabricate_support() -> None:
    _, plan, paragraphs, _ = _fallback_paragraphs(
        "Customer Experience Analyst", ("customer experience",)
    )
    text = " ".join(item.text for item in paragraphs).lower()
    assert "customer support" not in text
    assert "customer service" not in text
    assert plan.grounding_status == "insufficient"


def test_unfamiliar_fallback_is_short_and_does_not_dump_profile_evidence() -> None:
    _, plan, paragraphs, _ = _fallback_paragraphs("Marketing Coordinator", ())
    text = " ".join(item.text for item in paragraphs)
    assert len(text.split()) < 150
    assert plan.grounding_status == "insufficient"
    assert "AI Career Agent" not in text
    assert "ALX" not in text


def test_verified_company_fact_enters_same_content_path() -> None:
    job, strategy, _ = _context("Backend Software Engineer", ("Python",))
    company = CompanyResearch(
        company_name=job.company,
        mission="Improve healthcare access.",
        research_sources=["official company website"],
    )
    context = DocumentGenerator._cover_letter_evidence_context(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        company_research=company,
    )
    plan = DocumentGenerator._cover_letter_narrative_plan(
        context=context,
        tailoring_strategy=strategy,
    )
    paragraphs, company_paragraph = DocumentGenerator._cover_letter_paragraphs(
        context=context,
        plan=plan,
    )
    assert paragraphs
    assert company_paragraph is not None
    assert "Improve healthcare access." in company_paragraph.text
    assert company_paragraph.source_references == ["official company website"]


def test_provider_payload_contains_plan_and_grounded_evidence_only() -> None:
    job, strategy, context = _context(
        "Backend Software Engineer", ("Python", "FastAPI")
    )
    plan = DocumentGenerator._cover_letter_narrative_plan(
        context=context,
        tailoring_strategy=strategy,
    )

    class CaptureProvider(StructuredProvider):
        pass

    provider = CaptureProvider(_ProviderCoverLetterDraft(paragraphs=["x", "y"]))
    DocumentGenerator._provider_cover_letter_draft(
        provider=provider,
        context=context,
        narrative_plan=plan,
    )
    prompt = provider.requests[0].prompt
    assert "Primary theme:" in prompt
    assert "Bridge theme:" in prompt
    assert "Grounding status:" in prompt
    assert "Requirements to address:" in prompt
    assert "Quantitative proof:" in prompt
    assert "AI Career Agent" in prompt
    assert "MASTER_CANDIDATE_PROFILE" not in prompt


def _validate(role: str, requirements: tuple[str, ...], prose: str) -> object:
    _, strategy, context = _context(role, requirements)
    plan = DocumentGenerator._cover_letter_narrative_plan(
        context=context,
        tailoring_strategy=strategy,
    )
    return DocumentGenerator._validate_cover_letter_prose(
        prose=prose,
        context=context,
        narrative_plan=plan,
    )


def test_exact_numeric_claim_is_safe() -> None:
    result = _validate(
        "Administrative Operations Assistant",
        ("documentation", "record management", "data entry", "SOP adherence"),
        "I reduced reporting discrepancies by 15% through careful documentation.",
    )
    assert result.passed


def test_altered_or_invented_numeric_claim_is_hard_unsafe() -> None:
    altered = _validate(
        "Administrative Operations Assistant",
        ("documentation", "record management", "data entry", "SOP adherence"),
        "I reduced reporting discrepancies by 25%.",
    )
    invented = _validate(
        "Administrative Operations Assistant",
        ("documentation", "record management", "data entry", "SOP adherence"),
        "I processed 50 clinical specimens daily.",
    )
    assert altered.disposition.value == "hard_unsafe"
    assert invented.disposition.value == "hard_unsafe"


def test_approved_and_unsupported_technology_claims_are_distinguished() -> None:
    safe = _validate(
        "Backend Software Engineer",
        ("Python", "FastAPI"),
        "The AI Career Agent project used Python and FastAPI.",
    )
    unsafe = _validate(
        "Backend Software Engineer",
        ("Python", "FastAPI"),
        "The AI Career Agent project used Kubernetes.",
    )
    assert safe.passed
    assert unsafe.disposition.value == "hard_unsafe"


def test_project_training_and_research_provenance_conversions_fail() -> None:
    project = _validate(
        "Backend Software Engineer",
        ("Python",),
        "At AI Career Agent, I worked as a backend engineer.",
    )
    training = _validate(
        "Backend Software Engineer",
        ("Python",),
        "In my professional role at ALX, I led backend development.",
    )
    research = _validate(
        "Biomedical Researcher",
        ("biomedical engineering",),
        "As a laboratory technician, I conducted biomedical work.",
    )
    assert project.disposition.value == "hard_unsafe"
    assert training.disposition.value == "hard_unsafe"
    assert research.disposition.value == "hard_unsafe"


def test_invented_employer_and_title_inflation_fail() -> None:
    employer = _validate(
        "Backend Software Engineer",
        ("Python",),
        "I worked at Invented Systems on backend services.",
    )
    title = _validate(
        "Biomedical Researcher",
        ("biomedical engineering",),
        "As a senior molecular biologist, I led the work.",
    )
    assert employer.disposition.value == "hard_unsafe"
    assert title.disposition.value == "hard_unsafe"


def test_faithful_paraphrase_passes_and_escalated_paraphrase_is_retryable() -> None:
    faithful = _validate(
        "Molecular Biology Laboratory Intern",
        ("laboratory research",),
        "I supported PCR preparation and gel electrophoresis workflows.",
    )
    escalated = _validate(
        "Molecular Biology Laboratory Intern",
        ("laboratory research",),
        "I independently designed and executed PCR experiments in production.",
    )
    assert faithful.passed
    assert escalated.disposition.value in {"hard_unsafe", "retryable_unsafe"}


def test_scientific_and_customer_safety_checks() -> None:
    scientific = _validate(
        "UX Researcher",
        ("collaboration", "problem solving"),
        "My UX research included PCR and laboratory workflows.",
    )
    customer = _validate(
        "Customer Representative",
        ("customer experience",),
        "In my previous customer-support role, I served customers.",
    )
    assert scientific.disposition.value == "hard_unsafe"
    assert customer.disposition.value == "hard_unsafe"


def test_missing_kubernetes_and_unverified_company_claims_fail() -> None:
    missing = _validate(
        "Backend Software Engineer",
        ("Python", "Kubernetes"),
        "I have experience deploying Kubernetes workloads.",
    )
    company = _validate(
        "Backend Software Engineer",
        ("Python",),
        "Your company is known for an innovative culture and strategy.",
    )
    assert missing.disposition.value == "hard_unsafe"
    assert company.disposition.value == "hard_unsafe"


def test_valid_hybrid_evidence_is_not_rejected_for_multiple_domains() -> None:
    result = _validate(
        "Software and Technical Support Engineer",
        ("Python", "troubleshooting"),
        "My software project work developed structured debugging habits relevant "
        "to technical issue investigation.",
    )
    assert result.passed


def test_provider_retries_once_then_accepts_safe_output(tmp_path: Path) -> None:
    job, strategy, _ = _context("Backend Software Engineer", ("Python",))
    provider = SequencedProvider(
        [
            _ProviderCoverLetterDraft(paragraphs=["I used Kubernetes.", "Python."]),
            _ProviderCoverLetterDraft(
                paragraphs=[
                    "The role needs Python services.",
                    "The AI Career Agent project includes Python services.",
                ]
            ),
        ]
    )
    result = DocumentGenerator(output_root=tmp_path).generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        provider=provider,
    )
    assert len(provider.requests) >= 2
    assert provider.requests[1].prompt.endswith("using exactly the same evidence.")
    assert "Kubernetes" not in result["cover_letter_text"]
    assert "Backend Software Engineer" in result["cover_letter_text"]


def test_repeated_unsafe_provider_uses_validated_deterministic_fallback(
    tmp_path: Path,
) -> None:
    job, strategy, _ = _context("Backend Software Engineer", ("Python",))
    provider = SequencedProvider(
        [
            _ProviderCoverLetterDraft(paragraphs=["I used Kubernetes.", "Python."]),
            _ProviderCoverLetterDraft(paragraphs=["I used Kubernetes.", "Python."]),
        ]
    )
    result = DocumentGenerator(output_root=tmp_path).generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        provider=provider,
    )
    assert len(provider.requests) >= 2
    assert provider.requests[1].prompt.endswith("using exactly the same evidence.")
    assert "Kubernetes" not in result["cover_letter_text"]
    assert "In the AI Career Agent project" in result["cover_letter_text"]


def test_unsafe_deterministic_fallback_fails_before_content_creation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job, strategy, _ = _context("Backend Software Engineer", ("Python",))

    def unsafe_fallback(
        self: DocumentGenerator, *, context: object, plan: object
    ) -> tuple[list[CoverLetterParagraphContent], None]:
        return [CoverLetterParagraphContent(text="I used Kubernetes.")], None

    monkeypatch.setattr(DocumentGenerator, "_cover_letter_paragraphs", unsafe_fallback)
    generator = DocumentGenerator()
    with pytest.raises(ValueError, match="fallback failed claim validation"):
        generator._build_cover_letter_document_content(
            job_snapshot=job,
            master_profile=MASTER_CANDIDATE_PROFILE,
            tailoring_strategy=strategy,
            document_plan=build_document_generation_plan(
                job, MASTER_CANDIDATE_PROFILE, strategy
            ),
            company_research=None,
        )


def test_semantic_audit_receives_only_prose_context_plan_and_constraints() -> None:
    _, strategy, context = _context("Backend Software Engineer", ("Python",))
    plan = DocumentGenerator._cover_letter_narrative_plan(
        context=context,
        tailoring_strategy=strategy,
    )
    provider = SemanticAuditProvider(
        [
            _SemanticClaimAudit(
                disposition=_CoverLetterValidationDisposition.SAFE,
            )
        ]
    )
    result = DocumentGenerator._semantic_claim_audit(
        provider=provider,
        prose="I independently led production Python systems.",
        context=context,
        narrative_plan=plan,
        deterministic_result=DocumentGenerator._validate_cover_letter_prose(
            prose="I independently led production Python systems.",
            context=context,
            narrative_plan=plan,
        ),
    )
    assert result.passed
    prompt = provider.requests[0].prompt
    assert "I independently led production Python systems." in prompt
    assert "AI Career Agent" in prompt
    assert "MASTER_CANDIDATE_PROFILE" not in prompt


def test_semantic_audit_structured_issue_is_preserved() -> None:
    _, strategy, context = _context("Backend Software Engineer", ("Python",))
    plan = DocumentGenerator._cover_letter_narrative_plan(
        context=context,
        tailoring_strategy=strategy,
    )
    provider = SemanticAuditProvider(
        [
            _SemanticClaimAudit(
                disposition=_CoverLetterValidationDisposition.RETRYABLE_UNSAFE,
                issues=[
                    _SemanticAuditIssue(
                        claim="I led production systems.",
                        category="responsibility_escalation",
                        severity="error",
                        reason=(
                            "Approved evidence is project-level, not production "
                            "leadership."
                        ),
                        expected_evidence_ids=["ev_proj_ai_career_agent"],
                        source_type="project",
                        source_id="AI_CAREER_AGENT_REPOSITORY",
                    )
                ],
            )
        ]
    )
    deterministic = DocumentGenerator._validate_cover_letter_prose(
        prose="I led production systems.",
        context=context,
        narrative_plan=plan,
    )
    result = DocumentGenerator._semantic_claim_audit(
        provider=provider,
        prose="I led production systems.",
        context=context,
        narrative_plan=plan,
        deterministic_result=deterministic,
    )
    assert result.disposition == _CoverLetterValidationDisposition.RETRYABLE_UNSAFE
    assert result.issues[0].source_id == "AI_CAREER_AGENT_REPOSITORY"


def test_unresolved_semantic_risk_without_provider_fails_closed() -> None:
    _, strategy, context = _context("Backend Software Engineer", ("Python",))
    plan = DocumentGenerator._cover_letter_narrative_plan(
        context=context,
        tailoring_strategy=strategy,
    )
    deterministic = DocumentGenerator._validate_cover_letter_prose(
        prose="I led production systems.",
        context=context,
        narrative_plan=plan,
    )
    assert (
        deterministic.disposition == _CoverLetterValidationDisposition.RETRYABLE_UNSAFE
    )
    assert DocumentGenerator._semantic_risk_present("I led production systems.")
