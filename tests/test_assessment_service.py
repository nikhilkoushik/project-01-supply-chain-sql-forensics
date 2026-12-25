"""Assessment service and command-line contract tests."""

import json
import os
import subprocess
import sys

from decimal import Decimal
from pathlib import Path

import pytest

from engine.assessment_service import (
    AssessmentRun,
    run_assessment,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]

CLI = (
    PROJECT_ROOT
    / "python"
    / "04_policy_database_integration.py"
)

DATABASE = "supply_chain_forensics_dev"

ASSESSMENT_DATE = "2026-12-09"


@pytest.mark.parametrize(
    "database_url",
    [
        (
            "postgresql+psycopg://"
            "sc_policy_reader@localhost/"
            "supply_chain_forensics"
        ),
        (
            "postgresql+psycopg://"
            "administrator@localhost/"
            "supply_chain_forensics_dev"
        ),
        (
            "sqlite:///unexpected.db"
        ),
    ],
)
def test_invalid_database_configuration(
    monkeypatch,
    database_url,
):

    def unexpected_connection(*args, **kwargs):

        pytest.fail(
            "Invalid configuration attempted to connect"
        )

    monkeypatch.setattr(
        "engine.assessment_service.create_engine",
        unexpected_connection,
    )

    with pytest.raises(ValueError):

        run_assessment(
            database_url=database_url,
            expected_database=DATABASE,
            assessment_date=ASSESSMENT_DATE,
        )


def execute_cli(database_url, output_format):

    env = os.environ.copy()

    env["DATABASE_URL"] = database_url

    return subprocess.run(
        [
            sys.executable,
            str(CLI),
            "--assessment-date",
            ASSESSMENT_DATE,
            "--database",
            DATABASE,
            "--format",
            output_format,
        ],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=210,
    )


@pytest.fixture
def restricted_database_url():

    url = os.environ.get(
        "FORENSICS_TEST_DATABASE_URL"
    )

    if not url:

        pytest.skip(
            "Database-backed CLI tests require "
            "FORENSICS_TEST_DATABASE_URL"
        )

    return url


def test_cli_failure_preserves_output_contract():

    invalid_url = (
        "postgresql+psycopg://"
        "sc_policy_reader:fake-secret@localhost/"
        "supply_chain_forensics"
    )

    result = execute_cli(
        invalid_url,
        "json",
    )

    assert result.returncode != 0

    assert result.stdout == ""

    assert "Assessment failed" in result.stderr

    assert "fake-secret" not in result.stderr


def test_database_json_output(
    restricted_database_url,
):

    result = execute_cli(
        restricted_database_url,
        "json",
    )

    assert result.returncode == 0, result.stderr

    payload = json.loads(result.stdout)

    report = AssessmentRun.model_validate_json(
        result.stdout
    )

    assert payload["schema_version"] == "1.0"

    assert report.database == DATABASE

    assert report.database_role == "sc_policy_reader"

    assert report.transaction_read_only is True

    assert (
        report.transaction_isolation
        == "repeatable read"
    )

    assert (
        report.delivery.observed
        == Decimal("93.2269")
    )

    assert (
        report.seller.observed
        == Decimal("90.997")
    )

    assert (
        report.delivery.evidence.eligible
        == 96470
    )

    assert (
        report.procurement.evidence.total_cases
        == 220186
    )

    assert (
        report.procurement.evidence.within_target
        == 112824
    )

    assert (
        report.procurement.evidence.insufficient_evidence
        == 13911
    )

    assert report.completed_at >= report.started_at


def test_database_text_output(
    restricted_database_url,
):

    result = execute_cli(
        restricted_database_url,
        "text",
    )

    assert result.returncode == 0, result.stderr

    assert "Run ID:" in result.stdout

    assert "OL-DEL-001" in result.stdout

    assert "93.2269" in result.stdout

    assert "90.997" in result.stdout

    assert "220186" in result.stdout

    assert "Historical what-if" in result.stdout
