"""Canonical, evidence-backed candidate profile built from source CVs and repo facts."""

from __future__ import annotations

from app.services.assistance.profile import (
    AchievementEntry,
    CareerTrack,
    CertificationEntry,
    ContactInformation,
    CredentialCategory,
    EducationEntry,
    EvidenceItem,
    EvidenceStrength,
    ExperienceEntry,
    LanguageEntry,
    MasterCandidateProfile,
    ProjectEntry,
    SeniorityLevel,
    SkillCategory,
    SkillEntry,
    SkillProficiency,
    SourceType,
    TargetRolePreferences,
)


def _build_evidence() -> list[EvidenceItem]:
    return [
        EvidenceItem(
            id="ev_edu_msc",
            claim=(
                "Completed M.Sc. in Biomedical Engineering (Smart Biomaterials "
                "and Applications) at National University of Science and Technology "
                "POLITEHNICA Bucharest (Faculty of Medical Engineering), "
                "Bucharest, Romania, from October 2024 to June 2026."
            ),
            source_type=SourceType.CV,
            source_reference="biomedical_cv",
            verified=True,
            allowed_career_tracks=[
                CareerTrack.BIOMEDICAL_ENGINEERING,
                CareerTrack.LABORATORY_BIOTECH,
                CareerTrack.QUALITY_OPERATIONS,
                CareerTrack.GRADUATE_INTERNSHIP,
            ],
            strength=EvidenceStrength.STRONG,
            notes="Education record from the source CV.",
        ),
        EvidenceItem(
            id="ev_edu_bsc",
            claim=(
                "Completed B.Sc. Biochemistry at Federal University of Lafia "
                "(October 2016-September 2021)."
            ),
            source_type=SourceType.CV,
            source_reference="biomedical_cv",
            verified=True,
            allowed_career_tracks=[
                CareerTrack.BIOMEDICAL_ENGINEERING,
                CareerTrack.LABORATORY_BIOTECH,
                CareerTrack.QUALITY_OPERATIONS,
                CareerTrack.GRADUATE_INTERNSHIP,
            ],
            strength=EvidenceStrength.STRONG,
            notes="Education record from the source CV.",
        ),
        EvidenceItem(
            id="ev_exp_msc_research",
            claim=(
                "Conducted research in biomaterials and experimental comparison, "
                "including SEM, ATR-FTIR, gravimetric analysis, quantitative data "
                "analysis, and technical reporting."
            ),
            source_type=SourceType.CV,
            source_reference="biomedical_cv",
            verified=True,
            allowed_career_tracks=[
                CareerTrack.BIOMEDICAL_ENGINEERING,
                CareerTrack.LABORATORY_BIOTECH,
                CareerTrack.QUALITY_OPERATIONS,
                CareerTrack.DATA_AUTOMATION,
                CareerTrack.GRADUATE_INTERNSHIP,
            ],
            strength=EvidenceStrength.STRONG,
            notes="Research evidence from the candidate's biomedical CV.",
        ),
        EvidenceItem(
            id="ev_exp_alx",
            claim=(
                "Completed software engineering learning and project work with ALX "
                "Africa, covering JavaScript, Python, SQL, Node.js, Django, React, "
                "HTML, CSS, REST APIs, Git/GitHub, PostgreSQL, MySQL, MongoDB, "
                "Agile collaboration, and testing/debugging."
            ),
            source_type=SourceType.CV,
            source_reference="software_cv",
            verified=True,
            allowed_career_tracks=[
                CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                CareerTrack.SOFTWARE_ENGINEERING,
                CareerTrack.DATA_AUTOMATION,
                CareerTrack.QA_TESTING,
                CareerTrack.TECHNICAL_SUPPORT,
                CareerTrack.GRADUATE_INTERNSHIP,
            ],
            strength=EvidenceStrength.STRONG,
            notes="ALX-specific software training evidence from the source CV.",
        ),
        EvidenceItem(
            id="ev_cert_alx_software_engineering",
            claim=(
                "Completed the 12-month ALX Software Engineering Programme with a "
                "Back-end specialization; completed 30 August 2024."
            ),
            source_type=SourceType.CERTIFICATION,
            source_reference="ALX Software Engineering certificate",
            verified=True,
            allowed_career_tracks=[
                CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                CareerTrack.SOFTWARE_ENGINEERING,
                CareerTrack.QA_TESTING,
                CareerTrack.TECHNICAL_SUPPORT,
                CareerTrack.GRADUATE_INTERNSHIP,
            ],
            strength=EvidenceStrength.STRONG,
            notes="Certificate-specific programme completion evidence.",
        ),
        EvidenceItem(
            id="ev_exp_akim",
            claim=(
                "Worked in clinical specimen handling, laboratory records, data "
                "entry, SOP adherence, equipment care, documentation, and quality "
                "control in a clinical laboratory environment."
            ),
            source_type=SourceType.CV,
            source_reference="AKIM_POLICE_CLINIC",
            verified=True,
            allowed_career_tracks=[
                CareerTrack.BIOMEDICAL_ENGINEERING,
                CareerTrack.LABORATORY_BIOTECH,
                CareerTrack.QUALITY_OPERATIONS,
                CareerTrack.OPERATIONS,
                CareerTrack.GRADUATE_INTERNSHIP,
            ],
            strength=EvidenceStrength.STRONG,
            notes="Laboratory operations evidence from the source CV.",
        ),
        EvidenceItem(
            id="ev_exp_luth",
            claim=(
                "Performed sample processing, centrifugation, aliquoting, labeling, "
                "cryovial handling, PCR preparation, agarose gel electrophoresis, "
                "and GLP/biosafety-compliant documentation."
            ),
            source_type=SourceType.CV,
            source_reference="LUTH_CHEVRON",
            verified=True,
            allowed_career_tracks=[
                CareerTrack.BIOMEDICAL_ENGINEERING,
                CareerTrack.LABORATORY_BIOTECH,
                CareerTrack.QUALITY_OPERATIONS,
                CareerTrack.GRADUATE_INTERNSHIP,
            ],
            strength=EvidenceStrength.STRONG,
            notes="Molecular biology laboratory evidence from the source CV.",
        ),
        EvidenceItem(
            id="ev_proj_ai_career_agent",
            claim=(
                "AI Career Agent is a public GitHub project that runs locally and "
                "implements job ingestion, normalization, filtering, persistence, "
                "recommendation logic, and CLI/API-based workflows using Python, "
                "FastAPI, PostgreSQL, SQLModel, Alembic, Pydantic, and pytest."
            ),
            source_type=SourceType.PROJECT_REPOSITORY,
            source_reference="AI_CAREER_AGENT_REPOSITORY",
            verified=True,
            allowed_career_tracks=[
                CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                CareerTrack.SOFTWARE_ENGINEERING,
                CareerTrack.DATA_AUTOMATION,
                CareerTrack.QA_TESTING,
                CareerTrack.TECHNICAL_SUPPORT,
                CareerTrack.GRADUATE_INTERNSHIP,
            ],
            strength=EvidenceStrength.STRONG,
            notes="Verified from the repository code and configuration.",
        ),
        EvidenceItem(
            id="ev_ach_7_fold",
            claim=(
                "Achieved a seven-fold performance improvement in the "
                "research workflow."
            ),
            source_type=SourceType.CV,
            source_reference="biomedical_cv",
            verified=True,
            allowed_career_tracks=[
                CareerTrack.BIOMEDICAL_ENGINEERING,
                CareerTrack.DATA_AUTOMATION,
                CareerTrack.QUALITY_OPERATIONS,
            ],
            strength=EvidenceStrength.MODERATE,
            notes="Metric retained from source evidence.",
        ),
        EvidenceItem(
            id="ev_ach_15pct",
            claim="Reduced reporting discrepancies by 15% in a laboratory setting.",
            source_type=SourceType.CV,
            source_reference="AKIM_POLICE_CLINIC",
            verified=True,
            allowed_career_tracks=[
                CareerTrack.BIOMEDICAL_ENGINEERING,
                CareerTrack.QUALITY_OPERATIONS,
                CareerTrack.OPERATIONS,
            ],
            strength=EvidenceStrength.MODERATE,
            notes="Metric retained from source evidence.",
        ),
        EvidenceItem(
            id="ev_ach_specimens",
            claim="Processed 15+ clinical specimens daily in laboratory operations.",
            source_type=SourceType.CV,
            source_reference="AKIM_POLICE_CLINIC",
            verified=True,
            allowed_career_tracks=[
                CareerTrack.BIOMEDICAL_ENGINEERING,
                CareerTrack.LABORATORY_BIOTECH,
                CareerTrack.QUALITY_OPERATIONS,
                CareerTrack.OPERATIONS,
            ],
            strength=EvidenceStrength.MODERATE,
            notes="Metric retained from source evidence.",
        ),
        EvidenceItem(
            id="ev_ach_reports",
            claim="Produced 4 technical reports for the research program.",
            source_type=SourceType.CV,
            source_reference="biomedical_cv",
            verified=True,
            allowed_career_tracks=[
                CareerTrack.BIOMEDICAL_ENGINEERING,
                CareerTrack.LABORATORY_BIOTECH,
                CareerTrack.DATA_AUTOMATION,
            ],
            strength=EvidenceStrength.MODERATE,
            notes="Metric retained from source evidence.",
        ),
        EvidenceItem(
            id="ev_ach_evals",
            claim="Presented to 5+ specialist evaluators during the research review.",
            source_type=SourceType.CV,
            source_reference="biomedical_cv",
            verified=True,
            allowed_career_tracks=[
                CareerTrack.BIOMEDICAL_ENGINEERING,
                CareerTrack.LABORATORY_BIOTECH,
                CareerTrack.DATA_AUTOMATION,
            ],
            strength=EvidenceStrength.MODERATE,
            notes="Metric retained from source evidence.",
        ),
        EvidenceItem(
            id="ev_cert_hse",
            claim=(
                "Completed Health, Safety & Environment (HSE Levels 1 & 2) "
                "training through DEK Global Consulting in 2022."
            ),
            source_type=SourceType.CERTIFICATION,
            source_reference="biomedical_cv",
            verified=True,
            allowed_career_tracks=[
                CareerTrack.BIOMEDICAL_ENGINEERING,
                CareerTrack.QUALITY_OPERATIONS,
                CareerTrack.LABORATORY_BIOTECH,
            ],
            strength=EvidenceStrength.MODERATE,
            notes=(
                "Source wording retained; the formal certificate file was not provided."
            ),
        ),
        EvidenceItem(
            id="ev_cert_soft_skills",
            claim=(
                "Completed 120 hours of soft-skills training through WAVE Academy / "
                "Releaf Africa in 2022."
            ),
            source_type=SourceType.CERTIFICATION,
            source_reference="biomedical_cv",
            verified=True,
            allowed_career_tracks=[
                CareerTrack.CUSTOMER_SUPPORT,
                CareerTrack.CUSTOMER_SERVICE,
                CareerTrack.TECHNICAL_SUPPORT,
                CareerTrack.OPERATIONS,
            ],
            strength=EvidenceStrength.MODERATE,
            notes="Training record retained as source wording.",
        ),
        EvidenceItem(
            id="ev_cert_pmp_human_resource",
            claim=(
                "The source material references Project Management (PMP) and "
                "Human Resource Management (HRM) training entries. Status "
                "requires future candidate confirmation before formal "
                "certification claims are used."
            ),
            source_type=SourceType.USER_PROVIDED,
            source_reference="user_confirmed",
            verified=False,
            allowed_career_tracks=[
                CareerTrack.ADMINISTRATIVE_OPERATIONS,
                CareerTrack.OPERATIONS,
                CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
            ],
            strength=EvidenceStrength.WEAK,
            notes=(
                "Explicitly kept conservative because formal certification "
                "status is unverified."
            ),
        ),
        EvidenceItem(
            id="ev_skill_mysql",
            claim=(
                "Worked with MySQL during ALX Africa software engineering training."
            ),
            source_type=SourceType.CV,
            source_reference="ALX",
            verified=True,
            allowed_career_tracks=[
                CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                CareerTrack.SOFTWARE_ENGINEERING,
                CareerTrack.DATA_AUTOMATION,
                CareerTrack.QA_TESTING,
                CareerTrack.GRADUATE_INTERNSHIP,
            ],
            strength=EvidenceStrength.STRONG,
            notes=(
                "Specific MySQL evidence requested and retained from the "
                "ALX source context."
            ),
        ),
        EvidenceItem(
            id="ev_skill_fastapi",
            claim="The repository uses FastAPI for API routing and app structure.",
            source_type=SourceType.PROJECT_REPOSITORY,
            source_reference="AI_CAREER_AGENT_REPOSITORY",
            verified=True,
            allowed_career_tracks=[
                CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                CareerTrack.SOFTWARE_ENGINEERING,
                CareerTrack.DATA_AUTOMATION,
                CareerTrack.GRADUATE_INTERNSHIP,
            ],
            strength=EvidenceStrength.STRONG,
            notes="Verified from app/main.py imports and repository configuration.",
        ),
        EvidenceItem(
            id="ev_skill_pytest",
            claim=(
                "The repository includes pytest-based test coverage and "
                "executes via uv."
            ),
            source_type=SourceType.PROJECT_REPOSITORY,
            source_reference="AI_CAREER_AGENT_REPOSITORY",
            verified=True,
            allowed_career_tracks=[
                CareerTrack.SOFTWARE_ENGINEERING,
                CareerTrack.QA_TESTING,
                CareerTrack.GRADUATE_INTERNSHIP,
            ],
            strength=EvidenceStrength.STRONG,
            notes="Verified from pyproject.toml and the test suite.",
        ),
    ]


def build_master_candidate_profile() -> MasterCandidateProfile:
    evidence = _build_evidence()

    mst = MasterCandidateProfile(
        profile_version="1.0",
        contact=ContactInformation(
            full_name="Christian Ochenehi Peter",
            email="christianochenehipeter@gmail.com",
            phone="+40 732598205",
            city="Bucharest",
            country="Romania",
            linkedin_url="https://www.linkedin.com/in/christianopeter/",
            github_url="https://github.com/chrixsaint/",
        ),
        headline=(
            "Biomedical engineer and software-oriented problem solver with research, "
            "laboratory, and project-based engineering experience"
        ),
        professional_summary=(
            "Multidisciplinary candidate with biomedical engineering research, "
            "laboratory operations, and software engineering experience. The "
            "profile combines quantitative and scientific workflow knowledge "
            "with project-based Python, SQL, and API development experience, "
            "supported by a current local AI career assistant project built with "
            "FastAPI, PostgreSQL, SQLModel, and pytest."
        ),
        career_tracks=[
            CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
            CareerTrack.SOFTWARE_ENGINEERING,
            CareerTrack.QA_TESTING,
            CareerTrack.TECHNICAL_SUPPORT,
            CareerTrack.DATA_AUTOMATION,
            CareerTrack.BIOMEDICAL_ENGINEERING,
            CareerTrack.LABORATORY_BIOTECH,
            CareerTrack.QUALITY_OPERATIONS,
            CareerTrack.CUSTOMER_SUPPORT,
            CareerTrack.CUSTOMER_SERVICE,
            CareerTrack.LOGISTICS_OPERATIONS,
            CareerTrack.ADMINISTRATIVE_OPERATIONS,
            CareerTrack.OPERATIONS,
            CareerTrack.GRADUATE_INTERNSHIP,
        ],
        education=[
            EducationEntry(
                institution=(
                    "National University of Science and Technology "
                    "POLITEHNICA Bucharest (Faculty of Medical Engineering)"
                ),
                degree=(
                    "M.Sc. in Biomedical Engineering "
                    "(Smart Biomaterials and Applications)"
                ),
                field_of_study="Biomedical Engineering",
                location="Bucharest, Romania",
                start_date="2024-10",
                end_date="2026-06",
                description="Smart Biomaterials and Applications",
                relevant_coursework=[
                    "Biomedical engineering",
                    "Smart biomaterials",
                    "Experimental design",
                    "Quantitative data analysis",
                ],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.DATA_AUTOMATION,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                evidence_ids=["ev_edu_msc"],
                source="biomedical_cv",
            ),
            EducationEntry(
                institution="Federal University of Lafia",
                degree="B.Sc.",
                field_of_study="Biochemistry",
                location="Nasarawa State, Nigeria",
                start_date="2016-10",
                end_date="2021-09",
                description="Undergraduate studies in biochemistry",
                relevant_coursework=[
                    "Biochemistry",
                    "Analytical laboratory work",
                    "Experimental documentation",
                ],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                evidence_ids=["ev_edu_bsc"],
                source="biomedical_cv",
            ),
        ],
        experience=[
            ExperienceEntry(
                organization=(
                    "National University of Science and Technology "
                    "POLITEHNICA Bucharest"
                ),
                title="Graduate Researcher — Biomedical Engineering",
                location="Bucharest, Romania",
                start_date="2024-10",
                end_date="2026-06",
                employment_type="Research",
                summary=(
                    "Biomedical engineering research focused on materials performance, "
                    "quantitative analysis, and technical reporting."
                ),
                responsibilities=[
                    "Designed and executed experimental workflows.",
                    "Collected quantitative data for biomaterials analysis.",
                    "Prepared technical reports and presentation materials.",
                ],
                achievements=[
                    (
                        "Achieved a 7-fold performance difference in the "
                        "research workflow."
                    ),
                    "Produced 4 technical reports.",
                    "Presented findings to 5+ specialist evaluators.",
                ],
                technologies=[
                    "SEM",
                    "ATR-FTIR",
                    "Gravimetric Analysis",
                    "Quantitative Data Analysis",
                    "Technical Documentation",
                    "Python",
                ],
                skills=[
                    "Experimental design",
                    "Technical reporting",
                    "Quantitative analysis",
                    "Scientific presentation",
                    "Biomaterials",
                ],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.DATA_AUTOMATION,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                evidence_ids=[
                    "ev_exp_msc_research",
                    "ev_ach_7_fold",
                    "ev_ach_reports",
                    "ev_ach_evals",
                ],
                source="biomedical_cv",
            ),
            ExperienceEntry(
                organization="ALX Africa",
                title="ALX Software Engineering Programme — Back-end Specialization",
                location="Remote / Project-based",
                start_date="Sep 2023",
                end_date="Aug 2024",
                employment_type="Training",
                summary=(
                    "Completed project-based software engineering work covering "
                    "frontend, backend, database, and Agile collaboration."
                ),
                responsibilities=[
                    "Built technical projects using JavaScript, Python, and SQL.",
                    "Integrated frontend and backend workflows.",
                    (
                        "Used Git/GitHub and participated in iterative, "
                        "team-based development."
                    ),
                ],
                achievements=[
                    "Built REST API and database-backed project workflows.",
                    "Worked with GitHub-based collaboration and debugging workflows.",
                ],
                technologies=[
                    "JavaScript",
                    "Python",
                    "SQL",
                    "Node.js",
                    "Django",
                    "React",
                    "HTML",
                    "CSS",
                    "REST APIs",
                    "PostgreSQL",
                    "MySQL",
                    "MongoDB",
                    "Git",
                    "GitHub",
                    "Agile",
                    "pytest",
                ],
                skills=[
                    "RESTful API development",
                    "Database design",
                    "Frontend integration",
                    "Testing and debugging",
                    "Agile collaboration",
                ],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.DATA_AUTOMATION,
                    CareerTrack.QA_TESTING,
                    CareerTrack.TECHNICAL_SUPPORT,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                evidence_ids=[
                    "ev_exp_alx",
                    "ev_skill_mysql",
                    "ev_cert_alx_software_engineering",
                ],
                source="ALX",
            ),
            ExperienceEntry(
                organization="Akim Police Clinic",
                title="Laboratory Assistant",
                location="Akim, Ghana",
                start_date=None,
                end_date=None,
                employment_type="Laboratory",
                summary=(
                    "Performed specimen handling, documentation, and operational "
                    "quality checks in a clinical laboratory setting."
                ),
                responsibilities=[
                    "Handled clinical specimens with careful documentation.",
                    "Maintained laboratory records and quality-control checks.",
                    "Followed SOPs and preserved specimen integrity.",
                ],
                achievements=[
                    "Processed 15+ clinical specimens daily.",
                    "Reduced reporting discrepancies by 15%.",
                ],
                technologies=[
                    "Sample Handling",
                    "Laboratory Documentation",
                    "Quality Control",
                    "Data Entry",
                    "SOP Adherence",
                ],
                skills=[
                    "Data entry",
                    "Record management",
                    "Attention to detail",
                    "Quality control",
                    "Process adherence",
                ],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.OPERATIONS,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                evidence_ids=["ev_exp_akim", "ev_ach_15pct", "ev_ach_specimens"],
                source="AKIM_POLICE_CLINIC",
            ),
            ExperienceEntry(
                organization="LUTH–Chevron Molecular Biology Laboratory",
                title="Molecular Biology Laboratory Assistant",
                location="Nigeria",
                start_date=None,
                end_date=None,
                employment_type="Laboratory",
                summary=(
                    "Supported molecular biology and specimen-processing workflows "
                    "under GLP and biosafety procedures."
                ),
                responsibilities=[
                    "Processed samples for centrifugation and aliquoting.",
                    "Prepared PCR and agarose gel electrophoresis workflows.",
                    "Maintained documentation and biosafety compliance.",
                ],
                achievements=[
                    "Maintained structured and compliant laboratory documentation.",
                ],
                technologies=[
                    "Centrifugation",
                    "Aliquoting",
                    "Cryovial Labeling",
                    "PCR Preparation",
                    "Agarose Gel Electrophoresis",
                    "GLP",
                    "Biosafety",
                ],
                skills=[
                    "Sample handling",
                    "Laboratory documentation",
                    "PCR support",
                    "Biosafety compliance",
                ],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                evidence_ids=["ev_exp_luth"],
                source="LUTH_CHEVRON",
            ),
        ],
        projects=[
            ProjectEntry(
                name="AI Career Agent",
                description=(
                    "Local job discovery and application-assistance project built in "
                    "Python with a FastAPI backend, PostgreSQL persistence, SQLModel, "
                    "Alembic migrations, CLI tools, recommendation logic, and pytest "
                    "verification."
                ),
                role="Owner / Lead Developer",
                status="active",
                repository_url="https://github.com/chrixsaint/ai-career-agent",
                live_url=None,
                technologies=[
                    "Python",
                    "FastAPI",
                    "PostgreSQL",
                    "SQLModel",
                    "Pydantic",
                    "Alembic",
                    "pytest",
                    "Ruff",
                    "uv",
                    "Git",
                    "GitHub",
                    "REST APIs",
                    "CLI development",
                ],
                skills=[
                    "Job ingestion",
                    "Normalization",
                    "Deduplication",
                    "Persistence",
                    "Filtering",
                    "Recommendation logic",
                    "Testing",
                    "Validation",
                    "Structured data processing",
                ],
                achievements=[
                    (
                        "Built a local project for job ingestion, normalization, "
                        "filtering, and persistence."
                    ),
                    "Implemented structured validation and pytest-based verification.",
                ],
                responsibilities=[
                    "Implemented repository-backed Python services and API structure.",
                    "Built CLI and service-layer orchestration.",
                    "Maintained project-level test and lint verification.",
                ],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.QA_TESTING,
                    CareerTrack.DATA_AUTOMATION,
                    CareerTrack.TECHNICAL_SUPPORT,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                evidence_ids=[
                    "ev_proj_ai_career_agent",
                    "ev_skill_fastapi",
                    "ev_skill_pytest",
                ],
                source="AI_CAREER_AGENT_REPOSITORY",
            )
        ],
        skills=[
            SkillEntry(
                name="Python",
                category=SkillCategory.PROGRAMMING_LANGUAGE,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_exp_alx", "ev_proj_ai_career_agent"],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.DATA_AUTOMATION,
                    CareerTrack.QA_TESTING,
                    CareerTrack.TECHNICAL_SUPPORT,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Python 3", "py"],
            ),
            SkillEntry(
                name="JavaScript",
                category=SkillCategory.PROGRAMMING_LANGUAGE,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_exp_alx"],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.TECHNICAL_SUPPORT,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["JS", "ECMAScript"],
            ),
            SkillEntry(
                name="SQL",
                category=SkillCategory.DATABASE,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_exp_alx", "ev_proj_ai_career_agent"],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.DATA_AUTOMATION,
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Structured Query Language"],
            ),
            SkillEntry(
                name="Node.js",
                category=SkillCategory.BACKEND,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_exp_alx"],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["NodeJS"],
            ),
            SkillEntry(
                name="Django",
                category=SkillCategory.FRAMEWORK,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_exp_alx"],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Django framework"],
            ),
            SkillEntry(
                name="FastAPI",
                category=SkillCategory.FRAMEWORK,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_skill_fastapi"],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.DATA_AUTOMATION,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["FastAPI app", "FastAPI service"],
            ),
            SkillEntry(
                name="React",
                category=SkillCategory.FRONTEND,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_exp_alx"],
                career_tracks=[
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.TECHNICAL_SUPPORT,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["React.js"],
            ),
            SkillEntry(
                name="HTML",
                category=SkillCategory.FRONTEND,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_exp_alx"],
                career_tracks=[
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.TECHNICAL_SUPPORT,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["HTML5"],
            ),
            SkillEntry(
                name="CSS",
                category=SkillCategory.FRONTEND,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_exp_alx"],
                career_tracks=[
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.TECHNICAL_SUPPORT,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Cascading Style Sheets"],
            ),
            SkillEntry(
                name="REST APIs",
                category=SkillCategory.API,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_exp_alx", "ev_skill_fastapi"],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.DATA_AUTOMATION,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["RESTful APIs", "API development"],
            ),
            SkillEntry(
                name="PostgreSQL",
                category=SkillCategory.DATABASE,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_exp_alx", "ev_proj_ai_career_agent"],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.DATA_AUTOMATION,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Postgres", "PostgreSQL database"],
            ),
            SkillEntry(
                name="MySQL",
                category=SkillCategory.DATABASE,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_skill_mysql"],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.DATA_AUTOMATION,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["MySQL database"],
            ),
            SkillEntry(
                name="MongoDB",
                category=SkillCategory.DATABASE,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=[""],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.DATA_AUTOMATION,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Mongo"],
            ),
            SkillEntry(
                name="Git",
                category=SkillCategory.TOOLING,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_exp_alx", "ev_proj_ai_career_agent"],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.QA_TESTING,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Git version control"],
            ),
            SkillEntry(
                name="GitHub",
                category=SkillCategory.TOOLING,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_exp_alx", "ev_proj_ai_career_agent"],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.QA_TESTING,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["GitHub repository"],
            ),
            SkillEntry(
                name="pytest",
                category=SkillCategory.TESTING,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_skill_pytest", "ev_proj_ai_career_agent"],
                career_tracks=[
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.QA_TESTING,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Pytest"],
            ),
            SkillEntry(
                name="Ruff",
                category=SkillCategory.TOOLING,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_proj_ai_career_agent"],
                career_tracks=[
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.QA_TESTING,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["ruff"],
            ),
            SkillEntry(
                name="uv",
                category=SkillCategory.TOOLING,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_skill_pytest"],
                career_tracks=[
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.QA_TESTING,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["uv toolchain"],
            ),
            SkillEntry(
                name="SQLModel",
                category=SkillCategory.LIBRARY,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_proj_ai_career_agent"],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["SQLModel ORM"],
            ),
            SkillEntry(
                name="Alembic",
                category=SkillCategory.TOOLING,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_proj_ai_career_agent"],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["database migrations"],
            ),
            SkillEntry(
                name="Pydantic",
                category=SkillCategory.LIBRARY,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_proj_ai_career_agent"],
                career_tracks=[
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Pydantic models"],
            ),
            SkillEntry(
                name="SEM",
                category=SkillCategory.SCIENTIFIC,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_exp_msc_research"],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Scanning Electron Microscopy"],
            ),
            SkillEntry(
                name="ATR-FTIR",
                category=SkillCategory.SCIENTIFIC,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_exp_msc_research"],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["ATR FTIR"],
            ),
            SkillEntry(
                name="Gravimetric Analysis",
                category=SkillCategory.SCIENTIFIC,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_exp_msc_research"],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Gravimetric analysis"],
            ),
            SkillEntry(
                name="Biomaterials",
                category=SkillCategory.SCIENTIFIC,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_exp_msc_research", "ev_edu_msc"],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Smart biomaterials"],
            ),
            SkillEntry(
                name="PCR",
                category=SkillCategory.LABORATORY,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_exp_luth"],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["PCR preparation"],
            ),
            SkillEntry(
                name="Agarose Gel Electrophoresis",
                category=SkillCategory.LABORATORY,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_exp_luth"],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Gel electrophoresis"],
            ),
            SkillEntry(
                name="Centrifugation",
                category=SkillCategory.LABORATORY,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_exp_luth"],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.QUALITY_OPERATIONS,
                ],
                aliases=["Centrifuging"],
            ),
            SkillEntry(
                name="Sample Handling",
                category=SkillCategory.LABORATORY,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_exp_akim", "ev_exp_luth"],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.OPERATIONS,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Specimen handling"],
            ),
            SkillEntry(
                name="Quantitative Data Analysis",
                category=SkillCategory.DATA,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_exp_msc_research"],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.DATA_AUTOMATION,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Quantitative analysis"],
            ),
            SkillEntry(
                name="Laboratory Documentation",
                category=SkillCategory.LABORATORY,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_exp_akim", "ev_exp_luth"],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.OPERATIONS,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Technical documentation"],
            ),
            SkillEntry(
                name="GLP",
                category=SkillCategory.LABORATORY,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_exp_luth"],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Good Laboratory Practice"],
            ),
            SkillEntry(
                name="Biosafety",
                category=SkillCategory.LABORATORY,
                proficiency=SkillProficiency.WORKING_KNOWLEDGE,
                evidence_ids=["ev_exp_luth"],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Biosafety compliance"],
            ),
            SkillEntry(
                name="SOP Adherence",
                category=SkillCategory.OPERATIONS,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_exp_akim", "ev_exp_luth"],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.OPERATIONS,
                    CareerTrack.CUSTOMER_SUPPORT,
                    CareerTrack.CUSTOMER_SERVICE,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["SOP compliance", "Process adherence"],
            ),
            SkillEntry(
                name="Technical Documentation",
                category=SkillCategory.SOFT_SKILL,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_exp_msc_research", "ev_exp_akim"],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.TECHNICAL_SUPPORT,
                    CareerTrack.CUSTOMER_SERVICE,
                    CareerTrack.ADMINISTRATIVE_OPERATIONS,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Documentation"],
            ),
            SkillEntry(
                name="Problem Solving",
                category=SkillCategory.SOFT_SKILL,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_exp_msc_research", "ev_exp_alx"],
                career_tracks=[
                    CareerTrack.TECHNICAL_SUPPORT,
                    CareerTrack.CUSTOMER_SUPPORT,
                    CareerTrack.CUSTOMER_SERVICE,
                    CareerTrack.QA_TESTING,
                    CareerTrack.OPERATIONS,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Analytical problem solving"],
            ),
            SkillEntry(
                name="Analytical Thinking",
                category=SkillCategory.SOFT_SKILL,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_exp_msc_research", "ev_exp_akim"],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.DATA_AUTOMATION,
                    CareerTrack.OPERATIONS,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Analytical reasoning"],
            ),
            SkillEntry(
                name="Data Entry",
                category=SkillCategory.OPERATIONS,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_exp_akim"],
                career_tracks=[
                    CareerTrack.OPERATIONS,
                    CareerTrack.ADMINISTRATIVE_OPERATIONS,
                    CareerTrack.LOGISTICS_OPERATIONS,
                    CareerTrack.CUSTOMER_SERVICE,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Record entry"],
            ),
            SkillEntry(
                name="Record Management",
                category=SkillCategory.OPERATIONS,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_exp_akim"],
                career_tracks=[
                    CareerTrack.OPERATIONS,
                    CareerTrack.ADMINISTRATIVE_OPERATIONS,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.LOGISTICS_OPERATIONS,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Data record management"],
            ),
            SkillEntry(
                name="Quality Control",
                category=SkillCategory.OPERATIONS,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_exp_akim", "ev_ach_15pct"],
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.OPERATIONS,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["QC"],
            ),
            SkillEntry(
                name="Testing and Debugging",
                category=SkillCategory.TESTING,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_exp_alx", "ev_skill_pytest"],
                career_tracks=[
                    CareerTrack.SOFTWARE_ENGINEERING,
                    CareerTrack.QA_TESTING,
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Debugging", "Testing"],
            ),
            SkillEntry(
                name="Teamwork",
                category=SkillCategory.SOFT_SKILL,
                proficiency=SkillProficiency.STRONG,
                evidence_ids=["ev_exp_alx"],
                career_tracks=[
                    CareerTrack.CUSTOMER_SUPPORT,
                    CareerTrack.CUSTOMER_SERVICE,
                    CareerTrack.OPERATIONS,
                    CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                    CareerTrack.GRADUATE_INTERNSHIP,
                ],
                aliases=["Collaboration"],
            ),
        ],
        certifications=[
            CertificationEntry(
                name="Health, Safety & Environment (HSE Levels 1 & 2)",
                category=CredentialCategory.SAFETY_TRAINING,
                issuer="DEK Global Consulting",
                issue_date="2022",
                expiry_date=None,
                credential_id=None,
                credential_url=None,
                description=(
                    "Health and safety training relevant to laboratory and "
                    "operational settings."
                ),
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.QUALITY_OPERATIONS,
                ],
                evidence_ids=["ev_cert_hse"],
            ),
            CertificationEntry(
                name="Soft Skills Training",
                category=CredentialCategory.PROFESSIONAL_TRAINING,
                issuer="WAVE Academy / Releaf Africa",
                issue_date="2022",
                expiry_date=None,
                credential_id=None,
                credential_url=None,
                description="120 hours of soft-skills development.",
                career_tracks=[
                    CareerTrack.CUSTOMER_SUPPORT,
                    CareerTrack.CUSTOMER_SERVICE,
                    CareerTrack.TECHNICAL_SUPPORT,
                    CareerTrack.OPERATIONS,
                ],
                evidence_ids=["ev_cert_soft_skills"],
            ),
            CertificationEntry(
                name="Project Management (PMP)",
                category=CredentialCategory.PROFESSIONAL_TRAINING,
                issuer=(
                    "Source wording retained; formal credential status requires "
                    "confirmation"
                ),
                issue_date=None,
                expiry_date=None,
                credential_id=None,
                credential_url=None,
                description=(
                    "Source wording retained. Formal PMP certification status is not "
                    "verified yet."
                ),
                career_tracks=[
                    CareerTrack.ADMINISTRATIVE_OPERATIONS,
                    CareerTrack.OPERATIONS,
                ],
                evidence_ids=["ev_cert_pmp_human_resource"],
            ),
            CertificationEntry(
                name="Human Resource Management (HRM)",
                category=CredentialCategory.PROFESSIONAL_TRAINING,
                issuer=(
                    "Source wording retained; formal credential status requires "
                    "confirmation"
                ),
                issue_date=None,
                expiry_date=None,
                credential_id=None,
                credential_url=None,
                description=(
                    "Source wording retained. Formal HRM credential status is not "
                    "verified yet."
                ),
                career_tracks=[
                    CareerTrack.ADMINISTRATIVE_OPERATIONS,
                    CareerTrack.OPERATIONS,
                ],
                evidence_ids=["ev_cert_pmp_human_resource"],
            ),
        ],
        languages=[
            LanguageEntry(
                language="English",
                proficiency="Fluent",
                evidence_ids=["ev_exp_alx", "ev_edu_msc"],
            ),
            LanguageEntry(
                language="Romanian",
                proficiency="Beginner",
                evidence_ids=["ev_edu_msc"],
            ),
        ],
        achievements=[
            AchievementEntry(
                title="Research performance improvement",
                description=(
                    "Improved research workflow performance in biomaterials analysis."
                ),
                metric="7-fold performance difference",
                context="Biomedical engineering research project",
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.DATA_AUTOMATION,
                    CareerTrack.QUALITY_OPERATIONS,
                ],
                evidence_ids=["ev_ach_7_fold"],
                source="biomedical_cv",
            ),
            AchievementEntry(
                title="Laboratory quality improvement",
                description=(
                    "Reduced reporting discrepancies through structured "
                    "quality oversight."
                ),
                metric="15% reduction in reporting discrepancies",
                context="Clinical laboratory operations",
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.OPERATIONS,
                ],
                evidence_ids=["ev_ach_15pct"],
                source="AKIM_POLICE_CLINIC",
            ),
            AchievementEntry(
                title="Daily specimen processing",
                description=(
                    "Handled high-volume clinical specimen processing under "
                    "operational requirements."
                ),
                metric="15+ clinical specimens daily",
                context="Clinical laboratory work",
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.QUALITY_OPERATIONS,
                    CareerTrack.OPERATIONS,
                ],
                evidence_ids=["ev_ach_specimens"],
                source="AKIM_POLICE_CLINIC",
            ),
            AchievementEntry(
                title="Research reporting output",
                description=(
                    "Generated technical reports to document research findings."
                ),
                metric="4 technical reports",
                context="Master research program",
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.DATA_AUTOMATION,
                ],
                evidence_ids=["ev_ach_reports"],
                source="biomedical_cv",
            ),
            AchievementEntry(
                title="Research presentation",
                description="Shared research findings with specialist evaluators.",
                metric="5+ specialist evaluators",
                context="Technical presentation",
                career_tracks=[
                    CareerTrack.BIOMEDICAL_ENGINEERING,
                    CareerTrack.LABORATORY_BIOTECH,
                    CareerTrack.DATA_AUTOMATION,
                ],
                evidence_ids=["ev_ach_evals"],
                source="biomedical_cv",
            ),
        ],
        evidence=evidence,
        target_role_preferences=TargetRolePreferences(
            preferred_titles=[
                "Backend Engineer",
                "Software Engineer",
                "QA Analyst",
                "Technical Support Engineer",
                "Biomedical Engineer",
                "Laboratory Scientist",
                "Quality Operations Associate",
                "Graduate Intern",
            ],
            preferred_seniority=[
                SeniorityLevel.INTERNSHIP,
                SeniorityLevel.GRADUATE,
                SeniorityLevel.ENTRY_LEVEL,
                SeniorityLevel.JUNIOR,
                SeniorityLevel.ASSOCIATE,
            ],
            preferred_locations=["Bucharest, Romania", "Remote", "Romania"],
            remote_preference=True,
            relocation_preference=False,
            industries=[
                "Software",
                "Biomedical engineering",
                "Biotechnology",
                "Healthcare technology",
                "Operations",
                "Quality",
            ],
            excluded_industries=[],
            preferred_career_tracks=[
                CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
                CareerTrack.SOFTWARE_ENGINEERING,
                CareerTrack.QA_TESTING,
                CareerTrack.TECHNICAL_SUPPORT,
                CareerTrack.DATA_AUTOMATION,
                CareerTrack.BIOMEDICAL_ENGINEERING,
                CareerTrack.LABORATORY_BIOTECH,
                CareerTrack.QUALITY_OPERATIONS,
                CareerTrack.CUSTOMER_SUPPORT,
                CareerTrack.CUSTOMER_SERVICE,
                CareerTrack.LOGISTICS_OPERATIONS,
                CareerTrack.ADMINISTRATIVE_OPERATIONS,
                CareerTrack.OPERATIONS,
                CareerTrack.GRADUATE_INTERNSHIP,
            ],
        ),
        notes=(
            "This profile is intentionally conservative and evidence-backed. "
            "Formal certification verification is still required for Project "
            "Management (PMP) and Human Resource Management (HRM). Production "
            "deployment and commercial-scale claims are excluded because no such "
            "evidence exists in the source material or repository."
        ),
    )

    return mst


MASTER_CANDIDATE_PROFILE = build_master_candidate_profile()


__all__ = [
    "MASTER_CANDIDATE_PROFILE",
    "build_master_candidate_profile",
]
