# AI Career Agent Command Runbook

Purpose: durable, practical command manual for working on this repository over time.

Scope: this is not a generic Python guide. It is built from this repository's code, tests, migrations, docs, git history, and observed terminal usage.

Last updated: 2026-08-15

---

## 1. Evidence Policy

This runbook uses four evidence labels.

- VERIFIED FROM CODE: confirmed directly from current source files.
- VERIFIED FROM PROJECT TESTS: confirmed by existing tests.
- VERIFIED FROM DEVELOPMENT HISTORY: confirmed from git log and shell history available in this workspace session.
- NOT VERIFIED FROM THE CURRENT REPOSITORY: explicitly not proven by current code/tests/history.

Use this rule whenever in doubt:

- If a command, flag, env var, endpoint, or workflow step is not proven, treat it as NOT VERIFIED.

---

## 2. Repository Quick Map

- App entrypoint: app/main.py
- API routers: app/api/routers/
- CLI commands: app/cli/
- Collection pipeline: app/services/collection/
- Translation pipeline: app/services/translation/
- AI providers: app/services/ai/
- Models: app/models/
- Database engine/session: app/database/
- Migrations: migrations/ and migrations/versions/
- Tests: tests/
- Existing daily operations note: docs/training/AI_Career_Agent_Daily_Runbook.md

---

## 3. Practical Daily Workflow (High-Level)

VERIFIED FROM CODE + VERIFIED FROM DEVELOPMENT HISTORY

```text
Open terminal
  -> cd into repository
  -> run refresh CLI (ingestion only)
  -> inspect refresh counters
  -> run jobs CLI to inspect results
  -> inspect DB with safe SELECTs
  -> run translation backfill separately when needed
  -> run tests and Ruff after code changes
```

Critical architecture rule:

- Refresh and translation are intentionally separate workflows.

---

## 4. Environment and Command Conventions

### 4.1 Enter the repository

Command:

```bash
cd ~/Projects/ai-career-agent
```

Why: all commands in this runbook assume repository root as working directory.

Success: `pwd` shows the repository path.

### 4.2 Python environment workflow

VERIFIED FROM DEVELOPMENT HISTORY

Common commands used:

```bash
source .venv/bin/activate
```

and

```bash
uv run ...
```

```bash
PYTHONPATH=. uv run python -m app.cli.assistance --help
```

Guideline:

- Prefer `uv run ...` for reproducible tool execution with project dependencies.
- Activation is optional if you consistently use `uv run`, but both patterns have been used in this project.

### 4.3 Why `PYTHONPATH=.` is often required

VERIFIED FROM CODE + VERIFIED FROM DEVELOPMENT HISTORY

The Alembic environment imports `app.*` from migrations/env.py. Without repository root on module path, commands can fail with `ModuleNotFoundError: No module named 'app'`.

Use:

```bash
PYTHONPATH=. uv run alembic current
PYTHONPATH=. uv run alembic upgrade head
```

When NOT to skip `PYTHONPATH=.`:

- Any command that imports app modules directly and fails on module resolution.

---

## 5. Backend Server Commands

### 5.1 What is verified

- VERIFIED FROM CODE: FastAPI app exists in app/main.py.
- VERIFIED FROM CODE: health endpoint exists at `/health` in app/api/routers/system.py.
- VERIFIED FROM PROJECT TESTS: tests/test_health.py asserts `GET /health` returns `{"status": "ok"}`.
- VERIFIED FROM DEVELOPMENT HISTORY: both of these launch styles were used:

```bash
uv run uvicorn app.main:app --reload
```

```bash
fastapi dev app/main.py
```

### 5.2 Preferred command in this runbook

VERIFIED FROM DEVELOPMENT HISTORY

```bash
cd ~/Projects/ai-career-agent
PYTHONPATH=. uv run uvicorn app.main:app --reload
```

Why run it:

- Local API development with auto-reload.

What success looks like:

- Uvicorn startup logs appear.
- `/health` responds with status ok.

Health check:

```bash
curl -s http://127.0.0.1:8000/health
```

Expected:

```json
{ "status": "ok" }
```

Port note:

- NOT VERIFIED FROM THE CURRENT REPOSITORY: a project-specific port setting is not defined in repository code/config.
- In practice, confirm actual bind host/port from startup logs.

How to stop:

- Press `Ctrl+C` in the server terminal.

How to check if running:

- Request `/health` and expect status ok.

Common startup failures:

- Module import errors: use `PYTHONPATH=.`.
- Missing dependencies: run `uv sync`.
- Database errors: verify `DATABASE_URL` and PostgreSQL availability.

Port occupied:

- NOT VERIFIED FROM THE CURRENT REPOSITORY: no repository-specific port conflict procedure is codified.
- Practical fallback is to stop conflicting process or launch on a different port (standard uvicorn behavior).

---

## 6. Configuration and Required Environment Variables

VERIFIED FROM CODE + VERIFIED FROM .env.example

Primary settings class: app/core/config.py

Important settings currently used by workflows in this runbook:

- `DATABASE_URL` (required for DB-backed workflows)
- `JOOBLE_API_KEY` (required for Jooble collector)
- `JOOBLE_API_URL` (default exists)
- `COLLECTION_HTTP_TIMEOUT_SECONDS` (default 20.0)
- `TITLE_TRANSLATION_BACKEND` (default `none`)
- `GEMINI_API_KEY` (optional unless Gemini backend selected)
- `GROQ_API_KEY` (optional unless Groq backend selected)

Example template file: .env.example

Important: this template does not list every optional translation key, but code supports Gemini/Groq keys.

---

## 7. Database Operations (PostgreSQL)

This section focuses on repeatable commands used during development.

### 7.1 Safety classification

#### Start the graphyical postgress server(pgAdmin)

- `/usr/pgadmin4/venv/bin/python3 /usr/pgadmin4/web/pgAdmin4.py`
- `http://127.0.0.1:5050/browser/`

SAFE ROUTINE QUERIES (read-only):

- `SELECT ...`
- `\d table_name`

POTENTIALLY DESTRUCTIVE (do not run casually):

- `DELETE`
- `UPDATE`
- `TRUNCATE`
- `DROP`
- `alembic downgrade ...`

### 7.2 Check PostgreSQL connectivity

VERIFIED FROM DEVELOPMENT HISTORY

```bash
psql postgres -c "SELECT current_user, current_database();"
```

What it does: opens database `postgres` and runs a read-only check query.

Normal result: shows current user and database name.

Abnormal result: connection/auth errors usually indicate local PostgreSQL not running, peer auth mismatch, or wrong DB/user.

### 7.3 Check overall job counts

VERIFIED FROM DEVELOPMENT HISTORY

```bash
psql postgres -c "
SELECT
    COUNT(*) AS total_jobs,
    COUNT(*) FILTER (WHERE title_translated IS NOT NULL) AS translated_jobs,
    COUNT(*) FILTER (WHERE title_translated IS NULL) AS untranslated_jobs
FROM job;
"
```

What it checks:

- Total persisted jobs.
- Translation coverage status.

Normal meaning:

- `untranslated_jobs` can be high after refresh because ingestion intentionally writes `title_translated = NULL`.

### 7.4 Count by source

VERIFIED FROM DEVELOPMENT HISTORY + existing project runbook

```bash
psql postgres -c "
SELECT
    js.name AS source,
    COUNT(*) AS total_jobs
FROM job j
JOIN job_source js ON js.id = j.source_id
GROUP BY js.name
ORDER BY js.name;
"
```

What it checks: source distribution after refresh.

Abnormal patterns:

- Missing expected source name can mean source not configured in job_source.
- Unexpected sharp drops can be retention or failed collection.

### 7.5 Translation coverage by source

```bash
psql postgres -c "
SELECT
    js.name AS source,
    COUNT(*) AS total_jobs,
    COUNT(*) FILTER (WHERE j.title_translated IS NOT NULL) AS translated_jobs,
    COUNT(*) FILTER (WHERE j.title_translated IS NULL) AS untranslated_jobs
FROM job j
JOIN job_source js ON js.id = j.source_id
GROUP BY js.name
ORDER BY js.name;
"
```

Safe: yes (read-only).

### 7.6 Inspect retention candidates (older than 14 days)

```bash
psql postgres -c "
SELECT
    js.name AS source,
    COUNT(*) AS total_jobs,
    COUNT(*) FILTER (
        WHERE j.date_posted IS NOT NULL
        AND j.date_posted < NOW() - INTERVAL '14 days'
    ) AS expired_jobs
FROM job j
JOIN job_source js ON js.id = j.source_id
GROUP BY js.name
ORDER BY js.name;
"
```

What it checks: likely rows to be deleted by retention during refresh.

### 7.7 Inspect recent jobs

```bash
psql postgres -c "
SELECT
    j.title,
    j.title_translated,
    js.name AS source,
    j.location,
    j.date_posted,
    j.job_url
FROM job j
JOIN job_source js ON js.id = j.source_id
ORDER BY j.date_posted DESC NULLS LAST
LIMIT 30;
"
```

### 7.8 Inspect one source configuration (Ashby)

VERIFIED FROM DEVELOPMENT HISTORY

```bash
PAGER=cat psql -X -A -t -P pager=off postgres -c "
SELECT name, type, collection_config::text
FROM job_source
WHERE name = 'ashby';
"
```

Why this exact style appears often:

- `-A -t` returns compact machine-friendly output.
- `-P pager=off` prevents pager interruptions.

### 7.9 Inspect a single job by URL or title

```bash
psql postgres -c "
SELECT id, title, title_translated, location, date_posted, status, job_url
FROM job
WHERE job_url = 'https://example.com/some-job-url';
"
```

Safe: yes (read-only).

### 7.10 Check database clock context

VERIFIED FROM DEVELOPMENT HISTORY (same `psql` usage pattern)

```bash
psql postgres -c "SELECT NOW() AS db_now_utc;"
```

Why: helps interpret retention and posted-date comparisons when debugging freshness windows.

Safe: yes (read-only).

---

## 8. Alembic and Migration Workflow

### 8.1 Core commands

VERIFIED FROM DEVELOPMENT HISTORY

```bash
PYTHONPATH=. uv run alembic current
PYTHONPATH=. uv run alembic heads
PYTHONPATH=. uv run alembic upgrade head
PYTHONPATH=. uv run alembic history --verbose
```

What each does:

- `current`: shows current DB revision applied.
- `heads`: shows latest revision(s) available in migration graph.
- `upgrade head`: applies pending migrations to latest head.
- `history --verbose`: shows migration chain details.

How to tell if current:

- `current` revision equals `heads` revision.

How to verify applied migration:

- Run `current` after `upgrade head` and confirm target revision appears.

### 8.2 What not to do casually

- Do not run `downgrade` on active working DB unless intentional rollback is approved.
- Do not manually edit applied migration history in DB.

### 8.3 Ashby JobSource migration decision

VERIFIED FROM CODE + VERIFIED FROM DEVELOPMENT HISTORY

Migration file: migrations/versions/20260815_add_ashby_job_source.py

Why this was a data migration:

- Needed to seed one `job_source` configuration row.
- No schema change required.
- Existing configuration pattern already uses persisted `job_source.collection_config` JSONB.

What it does:

- Inserts `name='ashby'`, `type='public_api'`, board list, `include_compensation=true`.
- Uses `WHERE NOT EXISTS` to avoid duplicate insert by id/name.
- Downgrade deletes only that seeded row by fixed id.

---

## 9. Refresh Workflow (Ingestion)

### 9.1 Command

VERIFIED FROM CODE + VERIFIED FROM DEVELOPMENT HISTORY

```bash
cd ~/Projects/ai-career-agent
PYTHONPATH=. uv run python -m app.cli.refresh
```

### 9.2 Pipeline stages

VERIFIED FROM CODE (app/services/collection/orchestrator.py)

```text
collector
  -> fetch
  -> normalize
  -> deduplicate
  -> persist
  -> retention
  -> report
```

### 9.3 Output counters and meaning

CLI prints:

- `fetched`: normalized records returned by collectors.
- `inserted`: newly persisted jobs.
- `skipped`: `fetched - inserted` (duplicates, invalid, already persisted).
- `source_failures`: source/collector config or fetch failures.
- `expired_deleted`: rows removed by 14-day retention in same run.

Healthy signal:

- `source_failures=0` is usually the most important.

Duplicate log line context:

- `Duplicate or invalid job record skipped for ...` is often expected in incremental refreshes.
- It is not automatically a failure.

How to know command ended normally:

- CLI prints `Refresh completed` and all counters, then returns shell prompt.

How to detect crash:

- Traceback appears and prompt returns with non-zero exit.

When NOT to run refresh:

- When you are debugging only translation behavior.
- When migration state is broken.
- When source configuration is knowingly invalid.

---

## 10. Critical Architecture Decision: Translation is Separate

VERIFIED FROM CODE + VERIFIED FROM TESTS

Current intended design:

```text
refresh
  -> fetch / dedupe / persist / retention
  -> done

translation backfill
  -> find title_translated IS NULL
  -> translate (Gemini/Groq/Mock/Noop backend)
  -> persist title_translated only
```

Evidence:

- app/services/collection/orchestrator.py persists `title_translated=None` for new jobs.
- tests/test_ingestion_orchestrator.py verifies translation service is not constructed during refresh.

Why split was kept:

- Keeps ingestion fast and resilient.
- Avoids translation provider latency and external provider dependency in daily refresh.

---

## 11. Title Translation Backfill Workflow

### 11.1 Command

VERIFIED FROM CODE

```bash
PYTHONPATH=. uv run python -m app.cli.title_translation_backfill
```

Optional flags:

- `--source <name>`
- `--limit <n>`

### 11.2 What the backfill does

VERIFIED FROM CODE (app/services/translation/backfill.py)

Eligibility:

- only rows where `job.title_translated IS NULL`

Batching:

- uses `TRANSLATION_BATCH_SIZE = 25`
- keyset-style cursor `(created_at, id)` ordering
- advances cursor even when rows are skipped/failed

Why this matters:

- prevents infinite-loop behavior when some rows are skipped.

### 11.3 Counters

- `processed`: rows examined in this run.
- `translated`: rows where `title_translated` got a non-empty new value.
- `skipped`: unchanged, empty, identical, unavailable translations.
- `failed`: backend call exceptions during translation attempts.

### 11.4 Field integrity guarantees

VERIFIED FROM TESTS

- Original `job.title` is preserved.
- Translation writes only `job.title_translated`.

### 11.5 No-limit mode

- If `--limit` is omitted, it keeps processing batches until no eligible rows remain.

When NOT to run backfill:

- When translation backend is intentionally disabled (`TITLE_TRANSLATION_BACKEND=none`) and you do not want no-op processing.

---

## 12. Gemini and AI Troubleshooting

### 12.1 Code reality

VERIFIED FROM CODE

- Gemini provider class: app/services/ai/gemini.py
- Default Gemini model in code: `gemini-3.5-flash-lite`
- Translation service selection: app/services/translation/service.py
- Backend switch variable: `TITLE_TRANSLATION_BACKEND`

### 12.2 Backend modes

VERIFIED FROM CODE

`TITLE_TRANSLATION_BACKEND` supports:

- `none`
- `gemini`
- `groq`
- `mock`
- `ai` or `auto` (Gemini first, then Groq, else no-op)

### 12.3 Direct diagnostic command (non-persistent)

VERIFIED FROM DEVELOPMENT HISTORY pattern + VERIFIED FROM CODE APIs

```bash
PYTHONPATH=. uv run python - <<'PY'
import asyncio
from app.core.config import get_settings
from app.services.ai.gemini import GeminiProvider
from app.services.ai.base import AIRequest

async def main() -> None:
    s = get_settings()
    print("backend:", s.title_translation_backend)
    print("gemini_key_configured:", bool(s.gemini_api_key))

    provider = GeminiProvider(api_key=s.gemini_api_key or "")
    print("provider_configured:", provider.is_configured())

    try:
        r = await provider.generate_text(
            AIRequest(
                prompt="Translate this Romanian title to English: INGINER SOFTWARE",
                system_instruction="Return only the English title.",
                temperature=0.0,
                max_tokens=32,
            )
        )
        print("success:", r.text)
    except Exception as exc:
        print("failure:", type(exc).__name__, str(exc))

asyncio.run(main())
PY
```

### 12.4 Common failure meanings

- Missing key: `AIConfigurationError` or `provider_configured: False`.
- Rate limit: `AIRateLimitError`.
- HTTP/model/API issue: `AIInferenceError` with provider message.

Gemini 404 note:

- VERIFIED FROM DEVELOPMENT HISTORY: earlier workflow discussed model availability issues.
- Current code default is `gemini-3.5-flash-lite`.

---

## 13. Job Search CLI Workflow

### 13.1 Command entry

VERIFIED FROM CODE (app/cli/jobs.py)

```bash
PYTHONPATH=. uv run python -m app.cli.jobs [options]
```

Available options (verified):

- `--query <text>`
- `--location <text>`
- `--posted-within <Nd>`
- `--source <name>`
- `--limit <int>`
- `--sort newest`

No other sort value is currently supported.

### 13.2 Practical examples

General newest jobs:

```bash
PYTHONPATH=. uv run python -m app.cli.jobs --limit 20 --sort newest
```

Bucharest in last 14 days:

```bash
PYTHONPATH=. uv run python -m app.cli.jobs --location "bucuresti" --posted-within 14d --limit 20 --sort newest
```

ANOFM only:

```bash
PYTHONPATH=. uv run python -m app.cli.jobs --source anofm --limit 20 --sort newest
```

Ashby only:

```bash
PYTHONPATH=. uv run python -m app.cli.jobs --source ashby --limit 20 --sort newest
```

Keyword query:

```bash
PYTHONPATH=. uv run python -m app.cli.jobs --query python --limit 20 --sort newest
```

### 13.3 Output behavior

VERIFIED FROM CODE + TESTS

- Prints `Found N jobs`.
- Shows title, company, location, posted age/date, source, URL.
- Shows `English: ...` line only when `title_translated` exists and differs from original title.
- Read-only operation: does not mutate DB (tested).

### 13.4 Validation errors

- `--posted-within` must be `Nd` format (e.g., `7d`).
- `--limit` must be >= 1.

---

## 14. Collectors and Source Matrix

VERIFIED FROM CODE (providers directory + factory wiring)

| Source name | Collector file                                  | Source type | Config keys in `collection_config`          | Credentials required   |
| ----------- | ----------------------------------------------- | ----------- | ------------------------------------------- | ---------------------- |
| anofm       | app/services/collection/providers/anofm.py      | public_api  | `county_ids`, `freshness_days`, `row_count` | No                     |
| greenhouse  | app/services/collection/providers/greenhouse.py | career_page | `board_tokens`, `include_content`           | No                     |
| jooble      | app/services/collection/providers/jooble.py     | public_api  | `keywords`, `location`                      | Yes (`JOOBLE_API_KEY`) |
| lever       | app/services/collection/providers/lever.py      | public_api  | `site_names`, optional `api_base_url`       | No                     |
| ashby       | app/services/collection/providers/ashby.py      | public_api  | `board_names`, `include_compensation`       | No                     |

Factory wiring location:

- app/services/collection/factory.py

How a source enters refresh:

1. Row exists in `job_source` table.
2. Orchestrator loads rows.
3. Factory builds one or more collectors from `collection_config`.
4. Collectors fetch and normalize.
5. Orchestrator persists and runs retention.

---

## 15. ANOFM Notes

VERIFIED FROM CODE + TESTS

- Uses machine-readable public API endpoint:
  - `https://mediere.anofm.ro/api/entity/vw_public_job_posting`
- HTTP method: POST.
- Freshness logic: cutoff based on `freshness_days` (default 14).
- Supports optional county filter via `county_ids`.

So ANOFM is not implemented as generic HTML scraping in this repository.

---

## 16. Lever Notes

VERIFIED FROM CODE + TESTS

- Implemented in app/services/collection/providers/lever.py.
- Registered in factory for `name='lever'` and `type='public_api'`.
- Config uses `site_names` list.
- Date mapping from `createdAt` epoch milliseconds to `date_posted`.
- Covered by tests/test_lever_collector.py and factory/orchestrator tests.

---

## 17. Ashby Notes

VERIFIED FROM CODE + TESTS + DEVELOPMENT HISTORY

### 17.1 Implementation

- Provider: app/services/collection/providers/ashby.py
- API base in code:
  - `https://api.ashbyhq.com/posting-api/job-board/{board_name}`
- Optional query parameter in code:
  - `includeCompensation=true`
- No API key required by this collector.

### 17.2 Factory config contract

`collection_config` expects:

```json
{
  "board_names": ["..."],
  "include_compensation": true
}
```

### 17.3 Persisted source configuration

Seeded via data migration:

- migrations/versions/20260815_add_ashby_job_source.py

Configured boards (as requested and seeded):

- uipath
- alchemy
- masabi
- ashby
- gradera

### 17.4 Normalization behavior

- Maps `publishedAt` to `date_posted`.
- Maps location from `location` or postal address fallback.
- Maps compensation summary to `salary_text`.
- Stores provider payload in `raw_payload`.

### 17.5 Deduplication and translation interaction

- Refresh dedupe still applies like other sources.
- Ingestion keeps `title_translated = NULL`.
- Translation is not run during ingestion.

### 17.6 Smoke-test methodology (non-persistent)

Safe pattern used:

```text
HTTP fetch from board endpoint
  -> in-memory normalization with AshbyCollector.normalize_to_schema
  -> report success/count/sample titles
  -> do not persist
```

Practical one-off command pattern used:

```bash
PYTHONPATH=. uv run python - <<'PY'
import asyncio
import json
from app.services.collection.providers.ashby import AshbyCollector, ASHBY_JOB_BOARD_API_BASE
import httpx

BOARDS = ["uipath", "alchemy", "masabi", "ashby", "gradera"]

async def main() -> None:
  rows = []
  async with httpx.AsyncClient(timeout=20.0) as client:
    for board in BOARDS:
      endpoint = f"{ASHBY_JOB_BOARD_API_BASE}/{board}"
      r = await client.get(endpoint, params={"includeCompensation": "true"})
      item = {
        "board": board,
        "http_status": r.status_code,
        "http_success": r.status_code == 200,
        "jobs_returned": 0,
        "sample_titles": [],
        "normalized_jobs": 0,
      }
      if r.status_code == 200 and isinstance(r.json(), dict):
        jobs = [j for j in r.json().get("jobs", []) if isinstance(j, dict)]
        item["jobs_returned"] = len(jobs)
        item["sample_titles"] = [
          str(j.get("title") or "").strip() for j in jobs[:3]
        ]
        normalized = AshbyCollector(
          client=client,
          board_name=board,
          include_compensation=True,
        ).normalize_to_schema(jobs)
        item["normalized_jobs"] = len(normalized)
      rows.append(item)
  print(json.dumps(rows, ensure_ascii=True, indent=2))

asyncio.run(main())
PY
```

### 17.7 Most recent observed smoke summary

VERIFIED FROM DEVELOPMENT HISTORY

- uipath: HTTP 200, jobs 124, normalization success
- alchemy: HTTP 200, jobs 17, normalization success
- masabi: HTTP 200, jobs 22, normalization success
- ashby: HTTP 200, jobs 60, normalization success
- gradera: HTTP 200, jobs 11, normalization success

---

## 18. Sources Not Implemented

VERIFIED FROM CODE (providers directory)

- EURES: NOT IMPLEMENTED in current providers.
- EURAXESS: NOT IMPLEMENTED in current providers.

Claim status:

- Not verified from the current repository that a production integration exists for either source.

---

## 19. Retention Policy (14 Days)

VERIFIED FROM CODE + TESTS

Implementation: app/services/collection/job_retention.py

Policy:

- Deletes jobs where `date_posted IS NOT NULL` and `date_posted < cutoff`.
- Default retention window: 14 days.
- Rows with `date_posted IS NULL` are not deleted by retention.

When retention runs:

- Inside refresh orchestration, after collection/persistence loops.

Refresh metric impact:

- Reported as `expired_deleted`.

### 19.1 Previously fixed datetime sync issue

VERIFIED FROM DEVELOPMENT HISTORY + current code

Observed failure class:

- `TypeError: can't compare offset-naive and offset-aware datetimes`

High-level cause:

- Bulk delete synchronization attempted Python-side evaluation with mixed datetime kinds.

Fix in code:

- `delete_stmt.execution_options(synchronize_session="fetch")`

---

## 20. Troubleshooting by Symptom

### 20.1 Refresh is taking too long

Checks:

1. Wait for counter output and shell prompt.
2. If logs are still moving, process may still be healthy.
3. Confirm no translation backend calls are happening inside refresh path.

### 20.2 Refresh crashes with traceback

Actions:

1. Keep full traceback.
2. Identify layer:
   - factory config
   - collector HTTP/shape
   - persistence/integrity
   - retention
3. Reproduce with focused test or source-only setup.

### 20.3 `source_failures > 0`

Meaning:

- At least one source failed config or fetch.

Next steps:

1. Inspect refresh warnings naming source id/name.
2. Verify `job_source.collection_config` for that source.
3. Run safe collector smoke test if needed.

### 20.4 Many duplicate/invalid skip messages

Often normal in incremental ingestion. Focus on:

- whether command completed
- whether `source_failures` is zero

### 20.5 Translation backend unavailable

Check:

- `TITLE_TRANSLATION_BACKEND`
- API key presence for selected provider
- provider errors in logs

### 20.6 Gemini 404 or provider inference errors

Check:

1. direct diagnostic command in Section 12
2. current model default in code (`gemini-3.5-flash-lite`)
3. provider-level error text in `AIInferenceError`

### 20.7 PostgreSQL connection failure

Check:

1. `DATABASE_URL` exists and uses `postgresql+asyncpg://`
2. `psql postgres -c "SELECT current_user, current_database();"`
3. permissions/auth mode

### 20.8 Alembic migration problem

Checklist:

1. `PYTHONPATH=. uv run alembic current`
2. `PYTHONPATH=. uv run alembic heads`
3. if behind: `PYTHONPATH=. uv run alembic upgrade head`

If `ModuleNotFoundError: app` appears:

- rerun with `PYTHONPATH=.` from repository root.

### 20.9 Job counts look wrong

Run:

- source counts query
- 14-day expired candidates query
- recent jobs query

Interpretation:

- retention deletions and dedupe can reduce net growth.

### 20.10 Too many untranslated jobs

Expected immediately after refresh because ingestion writes `title_translated=NULL`.

Run backfill separately:

```bash
PYTHONPATH=. uv run python -m app.cli.title_translation_backfill
```

### 20.11 Ashby returns no jobs

Check:

1. `job_source` row for ashby exists and board list is correct.
2. `include_compensation` type is boolean.
3. run non-persistent smoke against each board.

### 20.12 Server will not start

Check:

1. command from Section 5
2. dependency sync (`uv sync`)
3. module path (`PYTHONPATH=.`)
4. DB setting and connectivity
5. startup logs for bind/import/runtime error

### 20.13 Test failure workflow

Recommended loop:

```text
reproduce
  -> inspect failing traceback
  -> run focused test file(s)
  -> fix smallest scope
  -> run Ruff
  -> rerun focused tests
  -> run full suite
```

---

## 21. Testing Workflow

### 21.1 Full suite

VERIFIED FROM DEVELOPMENT HISTORY

```bash
uv run pytest -q
```

Latest known successful full-suite result in project context:

- 189 passed, 2 skipped (historical reference)

Note:

- Current local run count can differ as code evolves.

### 21.2 Focused test commands used in this project

Ashby collector:

```bash
uv run pytest tests/test_ashby_collector.py -q
```

Collection factory:

```bash
uv run pytest tests/test_collection_factory.py -q
```

Ingestion orchestrator:

```bash
uv run pytest tests/test_ingestion_orchestrator.py -q
```

Retention:

```bash
uv run pytest tests/test_job_retention.py -q
```

Refresh CLI:

```bash
uv run pytest tests/test_refresh_cli.py -q
```

Title translation backfill service + CLI:

```bash
uv run pytest tests/test_title_translation_backfill.py tests/test_title_translation_backfill_cli.py -q
```

Lever collector:

```bash
uv run pytest tests/test_lever_collector.py -q
```

ANOFM collector:

```bash
uv run pytest tests/test_anofm_collector.py -q
```

Greenhouse collection tests:

```bash
uv run pytest tests/test_collection_company_career_page.py -q
```

Jooble/public API tests:

```bash
uv run pytest tests/test_collection_public_api.py -q
```

When to run focused vs full:

- Focused tests: immediately after targeted change.
- Full suite: before final confidence/report.

---

## 22. Ruff and Code Quality

### 22.1 Core command

VERIFIED FROM DEVELOPMENT HISTORY + pyproject config

```bash
uv run ruff check .
```

Why:

- catches lint/import/style issues early
- aligns with repository checks

Focused file lint example:

```bash
uv run ruff check migrations/versions/20260815_add_ashby_job_source.py
```

When to run:

- after edits
- before running full test suite

---

## 23. Safe Development Sequence

Section title requested: How Copilot should approach a project change

```text
1. Inspect relevant production code.
2. Inspect related tests.
3. Inspect config/database state when needed.
4. Identify smallest valid change.
5. Patch production code (or migration) only where required.
6. Add or update focused tests.
7. Run Ruff.
8. Run focused tests.
9. Run full suite.
10. Run real command or smoke test.
11. Inspect DB outcomes if relevant (read-only first).
12. Report exactly what changed and what passed.
```

Why this works:

- minimizes regression risk
- keeps debugging localized
- preserves architecture boundaries (especially refresh vs translation)

---

## 24. End-to-End Operating Recipes

### 24.1 Standard daily ingestion and review

```bash
cd ~/Projects/ai-career-agent
PYTHONPATH=. uv run python -m app.cli.refresh
PYTHONPATH=. uv run python -m app.cli.jobs --limit 20 --sort newest
psql postgres -c "SELECT COUNT(*) AS total_jobs FROM job;"
```

### 24.2 Run translation backfill later

```bash
PYTHONPATH=. uv run python -m app.cli.title_translation_backfill
psql postgres -c "
SELECT
  COUNT(*) FILTER (WHERE title_translated IS NOT NULL) AS translated,
  COUNT(*) FILTER (WHERE title_translated IS NULL) AS untranslated
FROM job;"
```

### 24.3 Migration update then refresh

```bash
PYTHONPATH=. uv run alembic current
PYTHONPATH=. uv run alembic heads
PYTHONPATH=. uv run alembic upgrade head
PYTHONPATH=. uv run python -m app.cli.refresh
```

---

## 25. Development Timeline Snapshot

VERIFIED FROM DEVELOPMENT HISTORY (`git log --oneline`)

Recent high-signal sequence from repository history:

1. `feat: add duplicate detection processing milestone`
2. `feat: complete data persistence layer`
3. `feat: complete Phase 3 job intelligence`
4. `feat: complete Phase 4 application assistance`
5. `feat: add job search and filtering`
6. `feat: add supporting data, dashboard, and ingestion infrastructure`

Why this section exists:

- It helps explain why current daily operations center on refresh/search/translation as separate concerns.

---

## 26. Command Reference (Quick Lookup)

### 26.1 Project

```bash
cd ~/Projects/ai-career-agent
```

Change to repository root.

### 26.2 Environment / uv

```bash
uv sync
```
```bash
libreoffice ~/Projects/ai-career-agent/generated/real-sap/A-001/resume.docx`
```


Install/sync dependencies for project environment.

```bash
source .venv/bin/activate
```

Activate local virtual environment (optional if using `uv run`).

```bash
PYTHONPATH=. uv run python -c "from app.core.config import get_settings; print(get_settings().database_url)"
```

Quick config import check.

### 26.3 Backend/server

```bash
PYTHONPATH=. uv run uvicorn app.main:app --reload
```

Run FastAPI app in development mode with reload.

```bash
fastapi dev app/main.py
```

Alternative dev launch style used in project history.

```bash
curl -s http://127.0.0.1:8000/health
```

Health probe for running server.



## Generate pdf from and docx file from URL link
```bash
rm -rf generated

uv run python -m app.cli.assistance \
  --url "https://loomino.io/careers/?utm_source=www.jobly.fi"
```

```bash
uv run python -m app.cli.assistance \
  --url "https://loomino.io/careers/?utm_source=www.jobly.fi" \
  --diagnose-classification
```


## Generate pdf from job description job-description-standard.md file
```bash
rm -rf generated

uv run python -m app.cli.assistance \
  --description-file input/job-description-standard.md \
  --company "Loomino" \
  --job-title "Software Developer"

```

### 26.4 Refresh from the Server
```bash
PYTHONPATH=. uv run python -m app.cli.refresh
```
## Generate only PDF after editing docx files
```bash
libreoffice --headless --convert-to pdf \
  --outdir generated/generated/applications/classified-input-17b6a5e502f648e4 \
  generated/generated/applications/classified-input-17b6a5e502f648e4/resume.docx \
  generated/generated/applications/classified-input-17b6a5e502f648e4/cover_letter.docx

```



```bash
PYTHONPATH=. uv run python -m app.cli.refresh
```

Run ingestion pipeline (collection, dedupe, persist, retention, counters).

### 26.5 Job search see what was newly added

```bash
PYTHONPATH=. uv run python -m app.cli.jobs \
  --added-within 1d \
  --limit 50
```
```bash
PYTHONPATH=. uv run python -m app.cli.jobs \
  --query "engineering" \
  --location "București" \
  --added-within 1d \
  --limit 50
```
## exactly the top 15 cities in ROMANIA and their
```bash
cd ~/Projects/ai-career-agent && \
psql postgres -c "
SELECT
    split_part(j.location, ' > ', 1) AS area,
    COUNT(*) AS recent_jobs
FROM job j
JOIN job_source js ON js.id = j.source_id
WHERE js.name = 'anofm'
  AND j.date_posted IS NOT NULL
  AND j.date_posted >= CURRENT_TIMESTAMP - INTERVAL '14 days'
GROUP BY split_part(j.location, ' > ', 1)
ORDER BY recent_jobs DESC
LIMIT 15;
"
```

Show newest jobs.

```bash
uv run jobs --limit 20 --sort newest
```

Equivalent shorthand from `pyproject.toml` project script.

```bash
PYTHONPATH=. uv run python -m app.cli.jobs --source ashby --limit 20 --sort newest
```

Filter terminal search by source.

```bash
PYTHONPATH=. uv run python -m app.cli.jobs --location "Bucuresti" --posted-within 14d --limit 20 --sort newest
```

Location + recency search.

### 26.6 Translation

```bash
PYTHONPATH=. uv run python -m app.cli.title_translation_backfill
```

Backfill translated titles for rows where title_translated is NULL.

```bash
PYTHONPATH=. uv run python -m app.cli.title_translation_backfill --source anofm --limit 20
```

Constrain translation scope by source and row count.

### 26.7 PostgreSQL

```bash
psql postgres -c "SELECT current_user, current_database();"
```

Basic connectivity check.

```bash
psql postgres -c "SELECT COUNT(*) AS total_jobs FROM job;"
```

Quick row count.

```bash
psql postgres -c "
SELECT js.name, COUNT(*)
FROM job j JOIN job_source js ON js.id = j.source_id
GROUP BY js.name ORDER BY js.name;"
```

Count jobs per source.

```bash
PAGER=cat psql -X -A -t -P pager=off postgres -c "SELECT name, type, collection_config::text FROM job_source WHERE name='ashby';"
```

Verify Ashby source configuration row.

### 26.8 Alembic

```bash
PYTHONPATH=. uv run alembic current
```

Show current DB revision.

```bash
PYTHONPATH=. uv run alembic heads
```

Show latest revision(s).

```bash
PYTHONPATH=. uv run alembic upgrade head
```

Apply pending migrations.

```bash
PYTHONPATH=. uv run alembic history --verbose
```

Inspect migration chain details.

### 26.9 Testing

```bash
uv run pytest -q
```

Run full test suite.

```bash
uv run pytest tests/test_ingestion_orchestrator.py -q
```

Focused ingestion regression checks.

### 26.10 Ruff

```bash
uv run ruff check .
```

Run lint checks across repository.

### 26.11 Troubleshooting diagnostics

```bash
PYTHONPATH=. uv run python - <<'PY'
from app.core.config import get_settings
s = get_settings()
print("TITLE_TRANSLATION_BACKEND=", s.title_translation_backend)
print("GEMINI_CONFIGURED=", bool(s.gemini_api_key))
print("GROQ_CONFIGURED=", bool(s.groq_api_key))
PY
```

Quick translation config visibility.

---

## 27. Commands Seen in History But Dangerous or Context-Specific

VERIFIED FROM DEVELOPMENT HISTORY

Examples that appeared historically but should not be routine:

- `PYTHONPATH=. uv run alembic downgrade base`
- SQL `DROP ...` commands

Guidance:

- Treat these as incident/recovery operations only.
- Require explicit intent and backup awareness before running.

---

## 28. Not Verified Gaps

- Repository-specific fixed server port configuration is NOT VERIFIED from current code/docs.
- A production EURES provider implementation is NOT VERIFIED from current repository.
- A production EURAXESS provider implementation is NOT VERIFIED from current repository.

---

## 29. Quick Decision Tree

```text
Need fresh jobs?
  -> run refresh CLI
  -> check source_failures

Need translated titles?
  -> run translation backfill separately
  -> do not expect refresh to translate

Migration errors?
  -> run alembic current/heads with PYTHONPATH=.

Unexpected counts?
  -> run read-only source/translation/retention SQL checks
```
ref
---

## 30. Final Notes for Long-Term Use

- Prefer read-only diagnostics first.
- Keep refresh and translation workflows separate.
- Keep command output logs when debugging failures.
- Use focused tests before full-suite runs for faster iteration.
- If uncertain whether a command is safe, classify it before executing.
