from __future__ import annotations

from collections import Counter

import pytest

from app.services.ai.base import AIProvider, AIRequest, AIResponse
from app.services.assistance.document_content import ResumeBulletContent
from app.services.assistance.document_generator import (
    DocumentGenerator,
    _ResumeBulletRewriteResponse,
)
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


class RewriteProvider(AIProvider):
    def __init__(self, responses: list[_ResumeBulletRewriteResponse]) -> None:
        self.responses = list(responses)
        self.requests: list[AIRequest] = []

    def is_configured(self) -> bool:
        return True

    async def generate_text(self, request: AIRequest) -> AIResponse:
        self.requests.append(request)
        return AIResponse(text="unused")

    async def generate_structured_output(
        self,
        request: AIRequest,
        response_model: type[_ResumeBulletRewriteResponse],
    ) -> _ResumeBulletRewriteResponse:
        self.requests.append(request)
        return self.responses.pop(0)


def _bullet(text: str, *evidence_ids: str) -> ResumeBulletContent:
    return ResumeBulletContent(text=text, evidence_ids=list(evidence_ids))


def test_backend_rewrite_preserves_evidence_and_changes_only_presentation() -> None:
    source = _bullet(
        "Built technical projects using JavaScript, Python, and SQL.",
        "ev_exp_alx",
    )
    provider = RewriteProvider(
        [
            _ResumeBulletRewriteResponse(
                rewritten_bullet="Built Python and SQL projects with a backend focus.",
                preserved_evidence_ids=["ev_exp_alx"],
            )
        ]
    )
    result = DocumentGenerator._rewrite_resume_bullet(
        bullet=source,
        capabilities=["Python", "SQL"],
        source_type="training",
        source_id="ALX",
        technologies=["JavaScript", "Python", "SQL"],
        provider=provider,
    )
    assert result.text != source.text
    assert result.evidence_ids == source.evidence_ids
    assert "Python" in result.text
    assert "SQL" in result.text
    assert "AI Career Agent" not in provider.requests[0].prompt


def test_unsafe_rewrite_falls_back_to_original_bullet() -> None:
    source = _bullet("Reduced reporting discrepancies by 15%.", "ev_ach_15pct")
    provider = RewriteProvider(
        [
            _ResumeBulletRewriteResponse(
                rewritten_bullet="Reduced reporting discrepancies by 30%.",
                preserved_evidence_ids=["ev_ach_15pct"],
            ),
            _ResumeBulletRewriteResponse(
                rewritten_bullet="Reduced reporting discrepancies by 30%.",
                preserved_evidence_ids=["ev_ach_15pct"],
            ),
        ]
    )
    result = DocumentGenerator._rewrite_resume_bullet(
        bullet=source,
        capabilities=["Quality Control"],
        source_type="experience",
        source_id="AKIM_POLICE_CLINIC",
        technologies=["Quality Control"],
        provider=provider,
    )
    assert result == source
    assert len(provider.requests) == 2


def test_unsupported_technology_rewrite_falls_back() -> None:
    source = _bullet("Built Python services and API workflows.", "ev_proj")
    provider = RewriteProvider(
        [
            _ResumeBulletRewriteResponse(
                rewritten_bullet="Built Python and Kubernetes services.",
                preserved_evidence_ids=["ev_proj"],
            ),
            _ResumeBulletRewriteResponse(
                rewritten_bullet="Built Python and Kubernetes services.",
                preserved_evidence_ids=["ev_proj"],
            ),
        ]
    )
    result = DocumentGenerator._rewrite_resume_bullet(
        bullet=source,
        capabilities=["Python"],
        source_type="project",
        source_id="AI_CAREER_AGENT_REPOSITORY",
        technologies=["Python", "FastAPI"],
        provider=provider,
    )
    assert result == source


def test_project_and_training_employment_inflation_falls_back() -> None:
    project = _bullet("Built a local job-ingestion project.", "ev_proj")
    project_provider = RewriteProvider(
        [
            _ResumeBulletRewriteResponse(
                rewritten_bullet="Worked at AI Career Agent as an engineer.",
                preserved_evidence_ids=["ev_proj"],
            ),
            _ResumeBulletRewriteResponse(
                rewritten_bullet="Worked at AI Career Agent as an engineer.",
                preserved_evidence_ids=["ev_proj"],
            ),
        ]
    )
    assert (
        DocumentGenerator._rewrite_resume_bullet(
            bullet=project,
            capabilities=["Python"],
            source_type="project",
            source_id="AI_CAREER_AGENT_REPOSITORY",
            technologies=["Python"],
            provider=project_provider,
        )
        == project
    )

    training = _bullet("Built technical projects using Python.", "ev_alx")
    training_provider = RewriteProvider(
        [
            _ResumeBulletRewriteResponse(
                rewritten_bullet="Led professional backend work at ALX.",
                preserved_evidence_ids=["ev_alx"],
            ),
            _ResumeBulletRewriteResponse(
                rewritten_bullet="Led professional backend work at ALX.",
                preserved_evidence_ids=["ev_alx"],
            ),
        ]
    )
    assert (
        DocumentGenerator._rewrite_resume_bullet(
            bullet=training,
            capabilities=["Python"],
            source_type="training",
            source_id="ALX",
            technologies=["Python"],
            provider=training_provider,
        )
        == training
    )


def test_provider_failure_returns_original_without_changing_bullet_contract() -> None:
    source = _bullet("Maintained laboratory records and quality-control checks.", "ev")
    provider = RewriteProvider([])
    result = DocumentGenerator._rewrite_resume_bullet(
        bullet=source,
        capabilities=["Quality Control"],
        source_type="experience",
        source_id="AKIM_POLICE_CLINIC",
        technologies=["Quality Control"],
        provider=provider,
    )
    assert result == source
    assert Counter(result.evidence_ids) == Counter(source.evidence_ids)


def test_no_provider_keeps_verbatim_source_bullet() -> None:
    source = _bullet("Integrated frontend and backend workflows.", "ev_exp_alx")
    result = DocumentGenerator._rewrite_resume_bullet(
        bullet=source,
        capabilities=["Frontend integration"],
        source_type="training",
        source_id="ALX",
        technologies=["JavaScript", "Python"],
        provider=None,
    )
    assert result == source


def test_rewrite_runs_after_existing_budget_and_keeps_bullet_count() -> None:
    job = _job_snapshot(
        role="Backend Software Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="SQL", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    provider = RewriteProvider(
        [
            _ResumeBulletRewriteResponse(
                rewritten_bullet=(
                    "Built Python and SQL projects with backend-oriented workflows."
                ),
                preserved_evidence_ids=[
                    "ev_exp_alx",
                    "ev_skill_mysql",
                    "ev_cert_alx_software_engineering",
                ],
            )
        ]
    )
    entries = DocumentGenerator._select_resume_experience_items(
        strategy,
        MASTER_CANDIDATE_PROFILE,
        provider,
    )
    alx = next(item for item in entries if item.organization == "ALX Africa")
    assert len(alx.bullets) == 4
    assert any("backend-oriented workflows" in bullet.text for bullet in alx.bullets)


def _role_rewrite_case(role: str, requirements: tuple[str, ...]) -> None:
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
    selected = [*context.selected_experiences, *context.selected_projects]
    if not selected or not selected[0].capabilities:
        return
    evidence = selected[0]
    source = next(
        item
        for item in (
            MASTER_CANDIDATE_PROFILE.experience
            if evidence.source_type == "experience"
            else MASTER_CANDIDATE_PROFILE.projects
        )
        if (item.source or item.name or item.organization) == evidence.source_id
    )
    source_bullets = [*source.responsibilities, *source.achievements]
    if not source_bullets:
        return
    bullet = _bullet(source_bullets[0], *evidence.evidence_ids)
    provider = RewriteProvider(
        [
            _ResumeBulletRewriteResponse(
                rewritten_bullet=bullet.text,
                preserved_evidence_ids=list(bullet.evidence_ids),
            )
        ]
    )
    result = DocumentGenerator._rewrite_resume_bullet(
        bullet=bullet,
        capabilities=list(evidence.capabilities),
        source_type=evidence.source_type,
        source_id=evidence.source_id,
        technologies=list(evidence.technologies),
        provider=provider,
    )
    assert result == bullet
    prompt = provider.requests[0].prompt
    assert evidence.source_id in prompt
    assert all(capability in prompt for capability in evidence.capabilities)
    assert "MASTER_CANDIDATE_PROFILE" not in prompt
    assert "unselected" not in prompt.lower()


@pytest.mark.parametrize(
    ("role", "requirements"),
    [
        ("Backend Software Engineering", ("Python", "FastAPI", "SQL")),
        ("AI Engineering", ("Python",)),
        ("QA / Software Testing", ("pytest", "Git")),
        ("Data / Analytics", ("SQL", "quantitative data analysis")),
        ("Technical Support", ("troubleshooting", "communication")),
        ("Customer Support", ("customer support",)),
        ("Customer Representative", ("customer experience",)),
        ("Technical Customer Success", ("SQL", "troubleshooting")),
        ("UX", ("frontend integration",)),
        ("UX Research", ("collaboration", "problem solving")),
        ("UX + AI", ("Python", "collaboration")),
        ("Logistics", ("logistics operations", "coordination")),
        ("Operations", ("operations",)),
        ("Operations + Technology", ("operations", "Python")),
        ("Logistics + Technology", ("logistics operations", "Python")),
        ("Laboratory / Biotech", ("molecular biology research",)),
        ("Biomedical Engineering", ("biomedical engineering", "biomaterials")),
        ("Biomedical QA", ("biomedical engineering", "quality control")),
        (
            "Laboratory + Data",
            ("laboratory research", "quantitative data analysis"),
        ),
        ("Healthcare + Software", ("healthcare", "Python")),
        ("Graduate / Working Student", ("Python",)),
        ("Completely Unfamiliar", ()),
    ],
)
def test_role_matrix_rewrite_uses_grounded_selected_boundary(
    role: str, requirements: tuple[str, ...]
) -> None:
    _role_rewrite_case(role, requirements)


@pytest.mark.parametrize(
    ("role", "requirements"),
    [
        ("Technical Support + Software", ("Python", "troubleshooting")),
        ("Technical Customer Success", ("SQL", "troubleshooting")),
        ("Operations + Technology", ("operations", "Python")),
        ("Logistics + Technology", ("logistics operations", "Python")),
        ("Biomedical + QA", ("biomaterials", "quality control")),
        (
            "Laboratory + Data",
            ("laboratory research", "quantitative data analysis"),
        ),
        ("Healthcare + Software", ("healthcare", "Python")),
        ("UX + AI", ("Python", "collaboration")),
        (
            "Customer Representative + Technology",
            ("customer experience", "Python"),
        ),
    ],
)
def test_hybrid_matrix_rewrite_uses_only_approved_dimensions(
    role: str, requirements: tuple[str, ...]
) -> None:
    _role_rewrite_case(role, requirements)


@pytest.mark.parametrize(
    ("source", "source_type", "output"),
    [
        (
            "My software training required technical documentation.",
            "training",
            "Managed customer accounts and provided customer support.",
        ),
        (
            "Supported technical documentation workflows.",
            "experience",
            "Performed PCR and molecular biology laboratory work.",
        ),
        (
            "Built a local project for job ingestion and validation.",
            "project",
            "Worked as a professional backend engineer at AI Career Agent.",
        ),
        (
            "Supported PCR preparation and gel electrophoresis.",
            "research",
            "Independently designed and executed PCR experiments.",
        ),
    ],
)
def test_customer_scientific_and_provenance_leakage_falls_back(
    source: str, source_type: str, output: str
) -> None:
    bullet = _bullet(source, "ev_source")
    provider = RewriteProvider(
        [
            _ResumeBulletRewriteResponse(
                rewritten_bullet=output,
                preserved_evidence_ids=["ev_source"],
            ),
            _ResumeBulletRewriteResponse(
                rewritten_bullet=output,
                preserved_evidence_ids=["ev_source"],
            ),
        ]
    )
    result = DocumentGenerator._rewrite_resume_bullet(
        bullet=bullet,
        capabilities=["Technical Documentation"],
        source_type=source_type,
        source_id="source",
        technologies=["Python"],
        provider=provider,
    )
    assert result == bullet


@pytest.mark.parametrize(
    ("source", "output"),
    [
        (
            "Achieved a 7-fold performance difference.",
            "Achieved a 10-fold performance difference.",
        ),
        (
            "Reduced reporting discrepancies by 15%.",
            "Reduced reporting discrepancies by 30%.",
        ),
        (
            "Processed 15+ clinical specimens daily.",
            "Processed 20+ clinical specimens daily.",
        ),
        ("Produced 4 technical reports.", "Produced 5 technical reports."),
        (
            "Achieved 9.56 ± 2.2% mass uptake.",
            "Achieved 9.6% mass uptake.",
        ),
    ],
)
def test_quantitative_rewrite_changes_fall_back(source: str, output: str) -> None:
    bullet = _bullet(source, "ev_metric")
    provider = RewriteProvider(
        [
            _ResumeBulletRewriteResponse(
                rewritten_bullet=output,
                preserved_evidence_ids=["ev_metric"],
            ),
            _ResumeBulletRewriteResponse(
                rewritten_bullet=output,
                preserved_evidence_ids=["ev_metric"],
            ),
        ]
    )
    assert (
        DocumentGenerator._rewrite_resume_bullet(
            bullet=bullet,
            capabilities=["Quantitative analysis"],
            source_type="experience",
            source_id="source",
            technologies=[],
            provider=provider,
        )
        == bullet
    )


def test_retry_uses_identical_evidence_boundary() -> None:
    bullet = _bullet("Built Python services and API workflows.", "ev_project")
    provider = RewriteProvider(
        [
            _ResumeBulletRewriteResponse(
                rewritten_bullet="Built Kubernetes services.",
                preserved_evidence_ids=["ev_project"],
            ),
            _ResumeBulletRewriteResponse(
                rewritten_bullet="Built Kubernetes services.",
                preserved_evidence_ids=["ev_project"],
            ),
        ]
    )
    result = DocumentGenerator._rewrite_resume_bullet(
        bullet=bullet,
        capabilities=["Python"],
        source_type="project",
        source_id="AI_CAREER_AGENT_REPOSITORY",
        technologies=["Python", "FastAPI"],
        provider=provider,
    )
    assert result == bullet
    assert len(provider.requests) == 2
    assert (
        provider.requests[0].prompt.split("\nThe previous rewrite")[0]
        == (provider.requests[1].prompt.split("\nThe previous rewrite")[0])
    )
