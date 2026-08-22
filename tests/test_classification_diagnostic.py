from __future__ import annotations

import json
from argparse import Namespace
from pathlib import Path
from typing import NoReturn

from _pytest.capture import CaptureFixture
from _pytest.monkeypatch import MonkeyPatch

from app.cli import assistance
from app.services.assistance.job_analysis import JobRequirements, JobSnapshot
from app.services.assistance.master_application_generation import (
    diagnose_master_first_classification,
)

ROOT = Path(__file__).resolve().parents[1]


def _job() -> JobSnapshot:
    return JobSnapshot(
        id="diagnostic-test",
        company="SAP Romania",
        job_title="Full Stack Cloud Native Developer",
        source="url",
        job_url="https://example.test/sap-role",
        original_url="https://example.test/sap-role",
        location="Bangalore",
        original_description="Full vacancy text for diagnostic inspection.",
        requirements=JobRequirements(),
    )


def test_diagnostic_reuses_classifier_and_exposes_structured_state() -> None:
    report = diagnose_master_first_classification(_job())

    assert report["vacancy"]["url"] == "https://example.test/sap-role"
    assert "substantive_responsibilities" in report
    assert "technical_requirements" in report
    assert "workflows" in report
    assert "domain_context" in report
    assert "deliverables" in report
    assert "mandatory_qualifications" in report
    assert "evidence_overlap" in report
    assert "domain_decision_inputs" in report
    assert "classification_result" in report
    assert report["classification_result"]["classification_status"] in {
        "FALLBACK_TRANSFERABLE",
        "NO_SAFE_DOMAIN_MATCH",
        "DOMAIN_SELECTED",
    }


def test_cli_diagnostic_stops_before_document_generation(
    monkeypatch: MonkeyPatch, capsys: CaptureFixture[str]
) -> None:
    async def resolve(_args: Namespace) -> JobSnapshot:
        return _job()

    def fail_generation() -> NoReturn:
        raise AssertionError("diagnostic mode must not generate documents")

    monkeypatch.setattr(assistance, "_resolve_snapshot", resolve)
    monkeypatch.setattr(assistance, "generate_master_first_documents", fail_generation)

    exit_code = assistance.main(
        ["--url", "https://example.test/sap-role", "--diagnose-classification"]
    )
    output = json.loads(capsys.readouterr().out)

    assert exit_code == 0
    assert output["vacancy"]["company"] == "SAP Romania"
    assert output["classification_result"]["classification_status"]


def test_diagnostic_does_not_load_masters_or_create_output(tmp_path: Path) -> None:
    before = {
        path: path.read_bytes() for path in (ROOT / "standards").glob("*/master_*.docx")
    }

    report = diagnose_master_first_classification(_job())

    after = {path: path.read_bytes() for path in before}
    assert after == before
    assert not list(tmp_path.iterdir())
    assert "master" not in json.dumps(report).lower()
