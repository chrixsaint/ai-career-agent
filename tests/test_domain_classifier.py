import pytest

from app.services.assistance.domain_classifier import (
    ClassificationEmphasis,
    ClassificationResult,
    ClassificationStatus,
    EvidenceDimensions,
    VacancyClassificationInput,
    VerifiedDomainEvidence,
    classify_vacancy,
)
from app.services.assistance.master_registry import ApprovedMasterDomain


def _evidence(
    domain: ApprovedMasterDomain,
    *,
    transferable: bool = False,
    dimensions: EvidenceDimensions | None = None,
) -> dict[ApprovedMasterDomain, VerifiedDomainEvidence]:
    return {
        domain: VerifiedDomainEvidence(
            evidence_ids=(f"ev_{domain.value}",),
            dimensions=dimensions or EvidenceDimensions(responsibility_overlap=True),
            directly_verified=not transferable,
            transferable=transferable,
        )
    }


def _selected_domain(
    result: ClassificationResult, domain: ApprovedMasterDomain
) -> None:
    assert result.classification_status == ClassificationStatus.DOMAIN_SELECTED
    assert result.selected_domain == domain


@pytest.mark.parametrize(
    ("vacancy", "domain"),
    [
        (
            VacancyClassificationInput(
                title="Graduate Software Engineer",
                responsibilities=("Develop backend services and REST APIs",),
                technical_requirements=("Python, PostgreSQL, and automated testing",),
            ),
            ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        ),
        (
            VacancyClassificationInput(
                title="Graduate Research Assistant",
                responsibilities=(
                    "Conduct scientific investigation and experimental design",
                ),
                deliverables=("Scientific reporting and research documentation",),
            ),
            ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH,
        ),
        (
            VacancyClassificationInput(
                title="Working Student Digital Health",
                responsibilities=("Process health data using Python workflows",),
                domain_context=("Digital health and biomedical application",),
            ),
            ApprovedMasterDomain.HEALTHCARE_TECHNOLOGY,
        ),
        (
            VacancyClassificationInput(
                title="Junior Technical Support Engineer",
                responsibilities=(
                    "Investigate technical issues and provide user assistance",
                ),
                workflows=("Technical troubleshooting and issue diagnosis",),
            ),
            ApprovedMasterDomain.TECHNICAL_SUPPORT_CUSTOMER_SUCCESS,
        ),
        (
            VacancyClassificationInput(
                title="Graduate Operations Analyst",
                responsibilities=(
                    "Support process coordination and accurate record keeping",
                ),
                workflows=("Documentation-driven process reliability",),
            ),
            ApprovedMasterDomain.OPERATIONS_LOGISTICS_ADMINISTRATIVE_TECHNICAL,
        ),
    ],
)
def test_substantive_responsibilities_route_seniority_titles(
    vacancy: VacancyClassificationInput, domain: ApprovedMasterDomain
) -> None:
    _selected_domain(
        classify_vacancy(vacancy, _evidence(domain)),
        domain,
    )


def test_vague_graduate_trainee_requires_review() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            title="Graduate Trainee",
            responsibilities=("Participate in a rotational program",),
        ),
        {},
    )

    assert result.classification_status in {
        ClassificationStatus.AMBIGUOUS_DOMAIN_REQUIRES_REVIEW,
        ClassificationStatus.NO_SAFE_DOMAIN_MATCH,
    }


def test_title_only_backend_does_not_select_software() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(title="Backend Developer"),
        _evidence(ApprovedMasterDomain.SOFTWARE_ENGINEERING),
    )

    assert result.classification_status == ClassificationStatus.NO_SAFE_DOMAIN_MATCH
    assert result.selected_domain is None


def test_operations_title_with_backend_work_selects_software() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            title="Operations Analyst",
            responsibilities=("Develop backend APIs and database services",),
            technical_requirements=("Python, SQL, and PostgreSQL",),
        ),
        _evidence(ApprovedMasterDomain.SOFTWARE_ENGINEERING),
    )

    _selected_domain(result, ApprovedMasterDomain.SOFTWARE_ENGINEERING)


@pytest.mark.parametrize(
    "responsibility",
    [
        "Develop automation software",
        "Developing automation software",
        "Software development",
    ],
)
def test_software_development_variations_select_software(
    responsibility: str,
) -> None:
    result = classify_vacancy(
        VacancyClassificationInput(responsibilities=(responsibility,)),
        _evidence(ApprovedMasterDomain.SOFTWARE_ENGINEERING),
    )

    _selected_domain(result, ApprovedMasterDomain.SOFTWARE_ENGINEERING)


def test_unrelated_domain_phrase_does_not_select_software() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            responsibilities=("Operate aircraft and maintain flight equipment",),
        ),
        _evidence(ApprovedMasterDomain.SOFTWARE_ENGINEERING),
    )

    assert result.classification_status == ClassificationStatus.NO_SAFE_DOMAIN_MATCH
    assert result.selected_domain is None


@pytest.mark.parametrize(
    "responsibility",
    [
        "Provide technical support to users",
        "Respond to support requests and troubleshoot technical issues.",
        "Manage customer tickets, SLA handling, and technical escalations.",
    ],
)
def test_technical_customer_support_variations_select_support(
    responsibility: str,
) -> None:
    result = classify_vacancy(
        VacancyClassificationInput(responsibilities=(responsibility,)),
        _evidence(
            ApprovedMasterDomain.TECHNICAL_SUPPORT_CUSTOMER_SUCCESS,
            transferable=True,
        ),
    )

    _selected_domain(result, ApprovedMasterDomain.TECHNICAL_SUPPORT_CUSTOMER_SUCCESS)
    assert result.transferable_only is True


def test_generic_customer_service_does_not_select_technical_support() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            responsibilities=("Welcome customers and answer general questions",),
        ),
        _evidence(
            ApprovedMasterDomain.TECHNICAL_SUPPORT_CUSTOMER_SUCCESS,
            transferable=True,
        ),
    )

    assert result.classification_status == ClassificationStatus.FALLBACK_TRANSFERABLE
    assert result.selected_domain is None


@pytest.mark.parametrize(
    ("responsibilities", "domain"),
    [
        (
            ("Developing automation software and integrate REST APIs",),
            ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        ),
        (
            ("Design experiments and characterize biomaterial scaffolds",),
            ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH,
        ),
        (
            ("Validate healthcare data and maintain clinical systems",),
            ApprovedMasterDomain.HEALTHCARE_TECHNOLOGY,
        ),
        (
            ("Manage structured workflows and produce technical reports",),
            ApprovedMasterDomain.OPERATIONS_LOGISTICS_ADMINISTRATIVE_TECHNICAL,
        ),
    ],
)
def test_functional_profile_matrix_selects_each_domain(
    responsibilities: tuple[str, ...], domain: ApprovedMasterDomain
) -> None:
    _selected_domain(
        classify_vacancy(
            VacancyClassificationInput(responsibilities=responsibilities),
            _evidence(domain),
        ),
        domain,
    )


@pytest.mark.parametrize(
    "domain",
    list(ApprovedMasterDomain),
)
def test_shared_skills_only_do_not_select_a_domain(
    domain: ApprovedMasterDomain,
) -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            technical_requirements=("Python, SQL, Git, testing, documentation",),
        ),
        _evidence(domain),
    )

    assert result.classification_status == ClassificationStatus.NO_SAFE_DOMAIN_MATCH
    assert result.selected_domain is None


def test_healthcare_company_context_does_not_override_pure_backend_work() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            title="Backend Engineer",
            responsibilities=("Build REST APIs and database persistence",),
            technical_requirements=("Python and PostgreSQL",),
            domain_context=("Healthcare company",),
        ),
        _evidence(ApprovedMasterDomain.SOFTWARE_ENGINEERING),
    )

    _selected_domain(result, ApprovedMasterDomain.SOFTWARE_ENGINEERING)


def test_substantive_biomedical_software_hybrid_selects_health_tech() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            title="Research Software Assistant",
            responsibilities=("Develop Python workflows for biomedical research data",),
            workflows=("Scientific computing and data processing",),
        ),
        _evidence(ApprovedMasterDomain.HEALTHCARE_TECHNOLOGY),
    )

    _selected_domain(result, ApprovedMasterDomain.HEALTHCARE_TECHNOLOGY)


def test_pure_biomedical_research_selects_biomedical() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            title="Research Assistant",
            responsibilities=("Conduct experimental analysis and laboratory research",),
            deliverables=("Scientific reporting",),
        ),
        _evidence(ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH),
    )

    _selected_domain(result, ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH)


def test_pure_support_selects_support() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            title="Support Specialist",
            responsibilities=(
                "Investigate technical issues and provide support resolution",
            ),
        ),
        _evidence(ApprovedMasterDomain.TECHNICAL_SUPPORT_CUSTOMER_SUCCESS),
    )

    _selected_domain(result, ApprovedMasterDomain.TECHNICAL_SUPPORT_CUSTOMER_SUCCESS)


def test_missing_mandatory_license_hard_stops() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            title="Technical Role",
            responsibilities=("Build software systems",),
            missing_mandatory_qualifications=("Professional license",),
        ),
        _evidence(ApprovedMasterDomain.SOFTWARE_ENGINEERING),
    )

    assert (
        result.classification_status
        == ClassificationStatus.MANDATORY_QUALIFICATION_MISSING
    )
    assert result.missing_mandatory_requirements == ("Professional license",)


def test_completely_unrelated_vacancy_is_no_safe_match() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            title="Commercial Pilot",
            responsibilities=("Operate aircraft and complete flight duties",),
        ),
        {},
    )

    assert result.classification_status == ClassificationStatus.NO_SAFE_DOMAIN_MATCH


def test_meaningful_transferable_overlap_returns_fallback_transferable() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            title="Unfamiliar Specialist",
            responsibilities=("Apply careful analysis to an unfamiliar process",),
        ),
        _evidence(ApprovedMasterDomain.SOFTWARE_ENGINEERING, transferable=True),
    )

    assert result.classification_status == ClassificationStatus.FALLBACK_TRANSFERABLE
    assert result.fallback_required is True
    assert result.transferable_only is True


def test_vacancy_keyword_does_not_become_candidate_evidence() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            title="Salesforce Administrator",
            responsibilities=("Maintain Salesforce workflows",),
            technical_requirements=("Salesforce",),
        ),
        {},
    )

    assert result.classification_status == ClassificationStatus.NO_SAFE_DOMAIN_MATCH
    assert "Salesforce" not in result.strongest_matching_evidence


def test_generic_signals_alone_do_not_determine_domain() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            title="Associate Specialist",
            responsibilities=("Communication, teamwork, documentation, and analysis",),
        ),
        _evidence(ApprovedMasterDomain.SOFTWARE_ENGINEERING),
    )

    assert result.classification_status == ClassificationStatus.NO_SAFE_DOMAIN_MATCH


def test_software_qa_uses_existing_software_domain_emphasis() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            title="QA Automation Engineer",
            responsibilities=("Develop automated software testing and verification",),
            technical_requirements=("pytest and quality checks",),
        ),
        _evidence(ApprovedMasterDomain.SOFTWARE_ENGINEERING),
    )

    _selected_domain(result, ApprovedMasterDomain.SOFTWARE_ENGINEERING)
    assert result.emphasis == ClassificationEmphasis.SOFTWARE_QA


def test_software_data_uses_existing_software_domain_emphasis() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            title="Data Workflow Developer",
            responsibilities=("Implement data ingestion and normalization",),
            technical_requirements=("Python, SQL, and data persistence",),
        ),
        _evidence(ApprovedMasterDomain.SOFTWARE_ENGINEERING),
    )

    _selected_domain(result, ApprovedMasterDomain.SOFTWARE_ENGINEERING)
    assert result.emphasis == ClassificationEmphasis.SOFTWARE_DATA


def test_biomedical_laboratory_uses_existing_biomedical_domain_emphasis() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            title="Laboratory Research Assistant",
            responsibilities=("Conduct laboratory research and experimental analysis",),
        ),
        _evidence(ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH),
    )

    _selected_domain(result, ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH)
    assert result.emphasis == ClassificationEmphasis.BIOMEDICAL_LAB


def test_conflicting_evidence_is_reported() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            title="Technical Role",
            responsibilities=("Build backend APIs and database services",),
        ),
        {
            **_evidence(ApprovedMasterDomain.SOFTWARE_ENGINEERING),
            **_evidence(ApprovedMasterDomain.HEALTHCARE_TECHNOLOGY),
        },
    )

    _selected_domain(result, ApprovedMasterDomain.SOFTWARE_ENGINEERING)
    assert ApprovedMasterDomain.HEALTHCARE_TECHNOLOGY in result.competing_domains
    assert result.classification_explanation


def test_result_contains_required_explanation_fields() -> None:
    result = classify_vacancy(
        VacancyClassificationInput(
            title="Backend Engineer",
            responsibilities=("Build backend APIs and database services",),
        ),
        _evidence(ApprovedMasterDomain.SOFTWARE_ENGINEERING),
    )

    assert result.responsibility_summary
    assert result.strongest_matching_evidence
    assert result.evidence_dimensions.responsibility_overlap is True
    assert result.classification_explanation
