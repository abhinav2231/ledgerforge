"""Tests for Day 19 Streaming CSV/Excel Exports, Incremental Delta Export, OpenAPI Examples, README & Mermaid Diagram (LF-19)."""

import io
from pathlib import Path
import pandas as pd
from fastapi.testclient import TestClient

from app.main import app
from scripts.verify_day19_exports import run_export_comparison

client = TestClient(app)


def test_streaming_exports_csv_and_excel_with_date_filters():
    """Task 19 Item 1: Export employees, payroll, and ledger as CSV and Excel with date filters."""
    r_emp = client.get("/api/v1/exports/employees?format=csv")
    assert r_emp.status_code == 200
    assert "text/csv" in r_emp.headers["content-type"]
    emp_df = pd.read_csv(io.StringIO(r_emp.text))
    assert len(emp_df) >= 350

    r_pay_xlsx = client.get("/api/v1/exports/payroll?format=xlsx&start_date=2025-04-01&end_date=2025-04-30")
    assert r_pay_xlsx.status_code == 200
    assert "spreadsheetml" in r_pay_xlsx.headers["content-type"]
    assert len(r_pay_xlsx.content) > 2000

    r_led = client.get("/api/v1/exports/ledger?format=csv&start_date=2025-04-01&end_date=2025-04-30")
    assert r_led.status_code == 200
    led_df = pd.read_csv(io.StringIO(r_led.text))
    assert len(led_df) > 0
    assert "account_code" in led_df.columns


def test_exported_payroll_rows_equal_official_7340_rows():
    """Task 19 Checklist 1: Exported payroll rows equal the official 7,340 rows."""
    report = run_export_comparison()
    assert "7,340" in report
    assert "FAIL" not in report

    root = Path(__file__).resolve().parent.parent
    assert (root / "docs" / "day19_export_comparison.txt").exists()


def test_incremental_export_since_date_returns_subset():
    """Task 19 Item 2: Incremental export returns only records on or after `since`."""
    r_inc = client.get("/api/v1/exports/incremental?since=2026-08-01")
    assert r_inc.status_code == 200
    data = r_inc.json()
    assert data["export_type"] == "incremental_delta"
    assert data["since"] == "2026-08-01"
    assert 0 < data["counts"]["payroll_items"] < 7340
    assert data["counts"]["total_records"] > 0

    # Invalid date returns 400
    r_bad = client.get("/api/v1/exports/incremental?since=not-a-date")
    assert r_bad.status_code == 400


def test_every_openapi_endpoint_has_an_example():
    """Task 19 Item 3 & Checklist 3: Every endpoint in OpenAPI /docs has an explicit example."""
    schema = client.get("/openapi.json").json()
    paths = schema.get("paths", {})
    assert len(paths) >= 20
    for path, path_item in paths.items():
        for method, op in path_item.items():
            if method.lower() not in {"get", "post", "put", "patch", "delete"}:
                continue
            responses = op.get("responses", {})
            success_codes = [c for c in ("200", "201", "202") if c in responses]
            assert success_codes, f"{method.upper()} {path} missing success response"
            has_example = any(
                any("example" in m or "examples" in m for m in responses[c].get("content", {}).values())
                for c in success_codes
            )
            assert has_example, f"{method.upper()} {path} is missing an OpenAPI example!"


def test_readme_has_10_examples_and_mermaid_architecture_diagram_exists():
    """Task 19 Items 4-5 & Checklist 4: README has 10 copy-paste examples and Mermaid architecture diagram."""
    root = Path(__file__).resolve().parent.parent
    readme = (root / "README.md").read_text(encoding="utf-8")
    arch = (root / "docs" / "architecture.md").read_text(encoding="utf-8")
    assert "```mermaid" in readme
    assert "```mermaid" in arch
    assert "### 10." in readme
    assert "aura-workforce-ledgerforge.onrender.com" in readme
