# AI Career Agent

> Part of the **AI Job & PhD Application Agent**. This repository is the companion Python service that collects jobs from 8 sources, classifies them with evidence-based rules, and validates generated application documents. Start with the main repository: [n8n-ai-career-pipeline](https://github.com/chrixsaint/n8n-ai-career-pipeline).

**In plain terms:** this service gathers job postings from 8 public job APIs and company careers sites, stores them in a PostgreSQL database, and removes duplicates. The n8n workflow in the main repository pulls newly collected jobs from this service's API and treats them as one more job source. The service can also check which of my approved CV profiles fits a vacancy, show the evidence behind that decision, and check generated CV and cover-letter files before I review them. It is a personal project. Nothing is sent or submitted automatically.

AI Career Agent is a local-first Python system with two connected capabilities:

1. Job discovery and collection from multiple provider collectors.
2. Controlled application assistance that analyzes a vacancy, selects an approved master domain, and generates validated resume/cover-letter artifacts.

This repository is intentionally engineered as a governed pipeline, not a free-form document writer.

## What Is Implemented

### A. Job discovery and collection

- Provider collectors normalize external job data into a shared schema.
- A collection orchestrator runs configured sources, deduplicates captures, persists jobs, and applies retention cleanup.
- Collected jobs become searchable through API and terminal CLI interfaces.

### B. Application assistance and document generation

- Vacancy input is normalized from URL, local description file, or database job ID.
- Requirement extraction produces structured vacancy signals.
- Rule/profile classification selects an approved domain (with explicit fallback diagnostics).
- Master-first generation mutates approved master copies only.
- DOCX and PDF outputs pass deterministic safety and validation gates.

## Architecture Overview

```mermaid
flowchart TD
    A[Job Sources] --> B[Collectors and Providers]
    B --> C[RawJobCapture normalization]
    C --> D[Ingestion Orchestrator]
    D --> E[Deduplication and persistence]
    E --> F[(PostgreSQL job store)]
    F --> G[Job input resolver]
    U[URL or local description file] --> G
    G --> H[Vacancy requirement extraction]
    H --> I[Rule and evidence-based domain classification]
    I --> J[Approved master registry in standards]
    J --> K[Placeholder-only mutation on working copies]
    K --> L[DOCX validation and locked-content checks]
    L --> M[PDF finalization with LibreOffice]
    M --> N[Final validation gate DOCX vs PDF]
    N --> O[generated/applications/classified-... artifacts]
```

## Job Collection System

Collection is implemented under app/services/collection with clear separation between:

- Provider contracts and collector base classes.
- Provider-specific adapters.
- Orchestration and persistence.

### Implemented provider collectors

The current CollectorFactory supports these source names:

- anofm (public_api)
- ashby (public_api)
- greenhouse (career_page)
- jooble (public_api)
- lever (public_api)
- recruitee (career_page)
- sap_successfactors (career_page)
- workday (career_page)

### Collection flow

1. JobSource rows (name, type, collection_config) are loaded from PostgreSQL.
2. CollectorFactory builds one or more concrete collectors per source.
3. Each collector fetches provider data and normalizes it to RawJobCapture.
4. DuplicateDetectionService filters duplicates by canonical fingerprint.
5. Ingestion persists jobs and companies, skips duplicates, and updates descriptions when a new capture is more substantive.
6. A retention job deletes postings older than the configured window (default 14 days) when date_posted is available.

## Job Input and Normalization

The assistance pipeline accepts exactly one input source at a time:

- --job-id from persisted database jobs.
- --url for live HTML vacancy extraction.
- --description-file (or positional local file) for local text input.

JobInputResolver normalizes all three inputs into a shared JobSnapshot, then calls requirement extraction.

URL handling includes:

- HTML fetch with content-type checks.
- Visible-text extraction and structured Markdown capture.
- Embedded listing detection on generic careers pages.
- Company inference fallback from template phrases when needed.

## Vacancy Analysis

extract_job_requirements currently extracts structured fields including:

- responsibilities
- required_skills and preferred_skills
- technologies
- required_qualifications and preferred_qualifications
- certifications
- experience_requirements
- education_requirements
- language_requirements
- workflows
- domain_context
- deliverables
- missing_mandatory_qualifications

These fields are used directly by domain classification and generation policy checks.

## Domain Classification

Domain classification is implemented as rule/profile logic, not LLM-only classification.

Supported approved domains:

- software_engineering
- biomedical_scientific_research
- healthcare_technology
- technical_support_customer_success
- operations_logistics_administrative_technical

Classification statuses include:

- DOMAIN_SELECTED
- FALLBACK_TRANSFERABLE
- NO_SAFE_DOMAIN_MATCH
- MANDATORY_QUALIFICATION_MISSING
- AMBIGUOUS_DOMAIN_REQUIRES_REVIEW

Generation behavior:

- Diagnostics expose full classification status and evidence context.
- Generation resolves a practical domain selection for document production when diagnostic status is non-selected but vacancy signals are usable.
- Missing mandatory qualifications is surfaced explicitly in classification diagnostics.

## Candidate Evidence and Profile Grounding

The repository includes a structured master candidate profile (app/services/assistance/profile_data.py) containing:

- evidence items with IDs and source provenance
- education, experience, projects, skills, credentials, and target preferences

Generation policy consumes verified evidence references and blocks unsupported claims through semantic placeholder checks and mutation policies.

## Master-First Document Generation

Master-first generation uses approved source documents in standards/<domain>/:

- master_resume.docx
- master_cover_letter.docx

Key constraints:

- Approved masters are never modified in place.
- Output paths are rejected if they overlap standards.
- Mutation is placeholder-only and governed by per-document allowlists.

Current placeholder allowlist behavior:

- Resume: ROLE TITLE
- Cover letter: ROLE TITLE, DATE, COMPANY NAME
- Other placeholders are intentionally preserved according to policy.

## Validation and Safety Gates

Safety and validation modules include:

- master_mutation.py
- document_validation_gate.py
- document_validator.py
- output_safety.py
- pdf_finalization.py

Implemented safeguards include:

- master source hash and version checks
- locked-content comparison against approved snapshots
- unresolved-placeholder detection
- DOCX structure and formatting contract checks
- DOCX/PDF consistency checks (paragraph-level text presence)
- output-root safety checks preventing writes inside standards
- page-count checks reported as warnings (not hard generation failure)

PDF finalization requires LibreOffice (soffice or libreoffice command) and converts both generated DOCX files together.

## Generated Artifacts

Generated packages are written under:

- generated/generated/applications/classified-<job_snapshot_id>/

Typical artifacts:

- resume.docx
- cover_letter.docx
- resume.pdf
- cover_letter.pdf
- company_role_context.md

These are working outputs and are distinct from protected masters under standards/.

## CLI

Project script entrypoints defined in pyproject.toml:

- assistance
- jobs

Additional module CLIs exist for refresh/discovery/backfill operations.

### Assistance CLI

Generate documents from URL input:

```bash
uv run assistance --url "https://example.com/careers/job-123"
```

Generate from local description file with overrides:

```bash
uv run assistance \
  --description-file Job-description-inputs/sample_job.txt \
  --company "Example Company" \
  --job-title "Backend Engineer"
```

Generate from persisted job ID:

```bash
uv run assistance --job-id "<uuid>"
```

Print classification diagnostics without generation:

```bash
uv run assistance \
  --url "https://example.com/careers/job-123" \
  --diagnose-classification
```

Finalize PDFs for an existing generated application:

```bash
uv run assistance finalize-pdf --application-id "classified-<id>"
```

DOCX/PDF mismatch diagnostics:

```bash
uv run assistance diagnose-docx-pdf \
  --application-dir generated/generated/applications/classified-<id> \
  --document-type resume \
  --domain software_engineering
```

Inspect and compare DOCX structure:

```bash
uv run assistance inspect-document --file standards/software_engineering/master_resume.docx
uv run assistance compare-documents --reference path/to/a.docx --candidate path/to/b.docx
```

### Jobs browse/search CLI

Search persisted jobs:

```bash
uv run jobs --query "python" --location "Bucharest" --limit 20
```

Filter by source and recency:

```bash
uv run jobs --source greenhouse --posted-within 7d --added-within 1d --sort newest
```

### Collection and support module CLIs

Run collection refresh from configured JobSource rows:

```bash
uv run python -m app.cli.refresh
```

Discover company careers pages and probable ATS:

```bash
uv run python -m app.cli.company_discovery --input docs/training/companies_top100.csv
```

Backfill translated job titles:

```bash
uv run python -m app.cli.title_translation_backfill --source anofm --limit 50
```

## API Endpoints

Current FastAPI routes include:

- GET /health
- GET /api/v1/jobs
- GET /api/v1/dashboard/summary

Run the API server locally:

```bash
uv run fastapi dev app/main.py
```

## Technology Stack

### Language and runtime

- Python 3.10+

### Web and server

- FastAPI
- SQLAlchemy async sessions
- SQLModel models

### Job collection and HTTP

- httpx
- Provider-specific collectors (ANOFM, Ashby, Greenhouse, Jooble, Lever, Recruitee, SAP SuccessFactors, Workday)

### Data and validation

- Pydantic and pydantic-settings
- PostgreSQL (asyncpg URL scheme required)

### Document generation and verification

- python-docx
- LibreOffice CLI for DOCX to PDF conversion
- pdfinfo/pdftotext for PDF validation checks

### AI provider abstraction (used in selected services)

- google-genai adapter
- groq adapter
- provider-agnostic AI interface and mock provider

### Testing and quality

- pytest
- Ruff

### Environment and dependency management

- uv

## Repository Structure

```text
app/
  api/                FastAPI routers (health, jobs, dashboard)
  cli/                Terminal entrypoints (assistance, jobs, refresh, discovery)
  core/               Settings and shared configuration
  database/           Async engine/session wiring
  models/             SQLModel persistence models
  schemas/            API response schemas
  services/
    collection/       Collectors, factory, orchestrator, retention
    assistance/       Job input, analysis, classification, master-first generation
    processing/       Duplicate detection and related processing services
    discovery/        Company careers/ATS discovery
    ai/               Provider-agnostic AI adapters
docs/                 Architecture, workflow, standards, roadmap, requirements
standards/            Approved domain master DOCX files and artifact specs
migrations/           Alembic migration scripts
tests/                Pytest suite (73 test files currently)
generated/            Local generated artifacts (git-ignored)
```

## Installation

Prerequisites:

- Python 3.10+
- uv
- PostgreSQL (for collection, API, and persisted job workflows)
- LibreOffice (required for PDF finalization)

Setup:

```bash
git clone https://github.com/chrixsaint/ai-career-agent.git
cd ai-career-agent
uv sync
cp .env.example .env
```

Set required environment values in .env:

- DATABASE_URL (must use postgresql+asyncpg://...)
- Optional collection/provider keys such as JOOBLE_API_KEY
- Optional AI keys: GEMINI_API_KEY, GROQ_API_KEY

If you manage schema with Alembic in your environment:

```bash
uv run alembic upgrade head
```

## Testing and Code Quality

The project has a pytest suite of 73 test files with more than 1,000 test cases.

Run full suite:

```bash
uv run pytest
```

Run lint checks:

```bash
uv run ruff check .
```

Useful focused test examples:

```bash
uv run pytest tests/test_ingestion_orchestrator.py tests/test_collection_factory.py
uv run pytest tests/test_job_input_resolver.py tests/test_domain_classifier.py
uv run pytest tests/test_master_first_generation.py tests/test_document_validation_gate.py
```

## Security, Privacy, and Local Data

Repository behavior intentionally keeps personal and generated artifacts local:

- .env is ignored.
- generated/ is ignored.
- Application-storage/ is ignored.
- Job-description-inputs/ is ignored.

Generated application outputs are local working artifacts. Approved masters remain in standards/ and are protected by output-safety and locked-content validation rules.

## Documentation

For deeper engineering detail, see:

- docs/ARCHITECTURE.md
- docs/JOB_COLLECTION_ARCHITECTURE.md
- docs/REQUIREMENTS.md
- docs/AI_DEVELOPMENT_WORKFLOW.md
- docs/REPOSITORY_STANDARD.md
- docs/GIT_WORKFLOW.md
- docs/ROADMAP.md

## Contributing

Contributions should follow the documented workflow and standards:

1. Keep each commit focused on one logical change.
2. Run tests and lint before opening a PR.
3. Follow commit message conventions in docs/GIT_WORKFLOW.md.
4. Avoid mixing unrelated changes in one commit.
5. Update documentation when behavior changes.

## License

There is currently no [LICENSE](#) file in this repository.
