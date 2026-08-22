from pathlib import Path

from app.services.assistance.legacy_generation_audit import (
    LEGACY_GENERATION_PATHS,
    LegacyConflictType,
    LegacyPathCategory,
    legacy_generation_paths,
)


def test_conflict_register_identifies_master_first_production_path() -> None:
    paths = legacy_generation_paths()
    generator = next(
        item
        for item in paths
        if item.symbol == "DocumentGenerator.generate_application_documents"
    )

    assert generator.category == LegacyPathCategory.LEGACY_ISOLATED
    assert LegacyConflictType.FRESH_DOCUMENT_SYNTHESIS in generator.conflicts
    assert LegacyConflictType.MASTER_BYPASS in generator.conflicts
    assert "generated/generated/applications" in generator.output


def test_cli_is_registered_as_authoritative_production_entrypoint() -> None:
    cli = next(
        item for item in LEGACY_GENERATION_PATHS if item.path == "app/cli/assistance.py"
    )

    assert cli.category == LegacyPathCategory.AUTHORITATIVE_PRODUCTION_PATH
    assert "assistance CLI entrypoint" in cli.callers
    assert cli.conflicts == ()


def test_renderers_and_pdf_finalizer_are_shared_infrastructure() -> None:
    paths = legacy_generation_paths()
    shared = {
        item.path
        for item in paths
        if item.category == LegacyPathCategory.SHARED_INFRASTRUCTURE
    }

    assert "app/services/assistance/resume_renderer.py" in shared
    assert "app/services/assistance/cover_letter_renderer.py" in shared
    assert "app/services/assistance/pdf_finalization.py" in shared


def test_bullet_rewriting_is_registered_as_legacy_test_only() -> None:
    item = next(
        item
        for item in legacy_generation_paths()
        if item.symbol == "DocumentGenerator._rewrite_resume_bullet"
    )

    assert item.category == LegacyPathCategory.LEGACY_TEST_UTILITY
    assert LegacyConflictType.LOCKED_CONTENT_REWRITE in item.conflicts


def test_phase3_mutation_is_not_listed_as_a_legacy_generation_path() -> None:
    assert not any(
        Path(item.path).name == "master_mutation.py"
        for item in legacy_generation_paths()
    )
