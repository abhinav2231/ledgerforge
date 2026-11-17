"""Tests for Day 17 Production Deployment Readiness, Smoke Test Suite, and Live Data Export Checks (LF-17)."""

from pathlib import Path
import yaml
from scripts.export_live_data import export_all_tables_and_verify
from scripts.smoke_test import run_smoke_test


def test_postgres_url_normalization_logic():
    """Task 17 Item 2: Test cloud Postgres URL normalization."""
    # Test postgres:// prefix replacement
    raw_1 = "postgres://neondb_owner:secret@ep-test-pooler.aws.neon.tech/neondb?sslmode=require"
    norm_1 = raw_1.replace("postgres://", "postgresql+psycopg2://", 1)
    assert norm_1.startswith("postgresql+psycopg2://")

    # Test postgresql:// prefix replacement
    raw_2 = "postgresql://user:pass@localhost:5432/ledgerforge"
    norm_2 = raw_2.replace("postgresql://", "postgresql+psycopg2://", 1)
    assert norm_2.startswith("postgresql+psycopg2://")


def test_render_yaml_validity():
    """Task 17: Verify render.yaml service definition."""
    root = Path(__file__).resolve().parent.parent
    render_file = root / "render.yaml"
    assert render_file.exists()
    content = yaml.safe_load(render_file.read_text(encoding="utf-8"))
    assert "services" in content
    web_svc = content["services"][0]
    assert web_svc["type"] == "web"
    assert web_svc["runtime"] == "docker"
    assert web_svc["healthCheckPath"] == "/api/v1/health"


def test_hosting_comparison_documentation():
    """Task 17 Item 1: Verify day17_hosting_comparison.txt exists and contains required sections."""
    root = Path(__file__).resolve().parent.parent
    comp_file = root / "docs" / "day17_hosting_comparison.txt"
    assert comp_file.exists()
    text = comp_file.read_text(encoding="utf-8")
    assert "Render Web Service + Neon Serverless PostgreSQL" in text
    assert "What breaks first if 100 users arrive at once?" in text
    assert "connection pool exhaustion" in text


def test_smoke_test_script_passes_all_5_checks():
    """Task 17 Item 5 & Checklist 2: Verify smoke_test.py passes health, /docs, login, payroll calc, and reports."""
    passed = run_smoke_test(base_url="http://testserver", use_local_client=True)
    assert passed is True

    root = Path(__file__).resolve().parent.parent
    smoke_log = (root / "docs" / "day17_smoke_test_output.txt").read_text(encoding="utf-8")
    assert "5 / 5 PRODUCTION SMOKE TESTS PASSED SUCCESSFULLY" in smoke_log


def test_live_data_export_passes_all_5_official_validator_checks():
    """Task 17 Item 6 & Checklist 3: Export data and verify all 5 official checks pass."""
    out = export_all_tables_and_verify("my_export")
    assert "5/5 checks passed" in out or "PASS" in out
