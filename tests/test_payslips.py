"""Tests for Day 8 Payslip API, Indian formatting, ownership refusal, and PDF generation (LF-08)."""

from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app
from app.services.payslip_service import format_inr, generate_payslip_data, render_payslip_pdf

client = TestClient(app)


def test_indian_number_formatting():
    """Verify Indian numbering format (lakhs and crores) to 2 decimal places."""
    assert format_inr(0) == "0.00"
    assert format_inr(200) == "200.00"
    assert format_inr(1800) == "1,800.00"
    assert format_inr(25000) == "25,000.00"
    assert format_inr(123456) == "1,23,456.00"
    assert format_inr(158504.61) == "1,58,504.61"
    assert format_inr(12345678.9) == "1,23,45,678.90"


def test_stranger_is_refused_payslip_access():
    """Only the owner or HR may fetch a payslip; a stranger must receive 403 Forbidden."""
    # EMP-0004 (non-HR employee) tries to access EMP-0002's payslip
    res = client.get(
        "/payslips/EMP-0002/PR-2025-04",
        headers={"X-Employee-ID": "EMP-0004", "X-Role": "EMPLOYEE"},
    )
    assert res.status_code == 403
    assert "Access refused" in res.json()["detail"]

    # Stranger also refused on PDF endpoint
    res_pdf = client.get(
        "/payslips/EMP-0002/PR-2025-04?format=pdf",
        headers={"X-Employee-ID": "EMP-0098", "X-Role": "EMPLOYEE"},
    )
    assert res_pdf.status_code == 403


def test_owner_and_hr_can_fetch_payslip():
    """Owner and HR role can both fetch payslip data and PDF."""
    # 1. Owner access
    res_owner = client.get(
        "/payslips/EMP-0002/PR-2025-04",
        headers={"X-Employee-ID": "EMP-0002", "X-Role": "EMPLOYEE"},
    )
    assert res_owner.status_code == 200
    data = res_owner.json()
    assert data["employee"]["employee_id"] == "EMP-0002"
    assert data["gross_pay"] == 179130.40
    assert data["total_deductions"] == 20625.79
    assert data["net_pay"] == 158504.61
    assert data["formatted_inr"]["net_pay"] == "1,58,504.61"

    # 2. HR access to another employee's payslip
    res_hr = client.get(
        "/payslips/EMP-0002/PR-2025-04",
        headers={"X-Employee-ID": "EMP-0001", "X-Role": "HR"},
    )
    assert res_hr.status_code == 200
    assert res_hr.json()["net_pay"] == 158504.61


def test_three_employees_pdf_and_engine_totals_match_official_data():
    """Compare 3 employees' generated payslips and PDFs against payroll_items.csv by hand."""
    expected_three = [
        ("EMP-0002", "PR-2025-04", 179130.40, 20625.79, 158504.61, "1,58,504.61"),
        ("EMP-0011", "PR-2025-04", 36969.21, 1334.69, 35634.52, "35,634.52"),
        ("EMP-0131", "PR-2025-04", 31527.20, 1366.81, 30160.39, "30,160.39"),
    ]

    docs_dir = Path(__file__).resolve().parent.parent / "docs"
    docs_dir.mkdir(exist_ok=True)

    for emp_id, run_id, exp_gross, exp_ded, exp_net, exp_net_inr in expected_three:
        res = client.get(
            f"/payslips/{emp_id}/{run_id}",
            headers={"X-Employee-ID": emp_id, "X-Role": "EMPLOYEE"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["gross_pay"] == exp_gross
        assert body["total_deductions"] == exp_ded
        assert body["net_pay"] == exp_net
        assert body["formatted_inr"]["net_pay"] == exp_net_inr

        # Fetch PDF and verify PDF header, content, and save sample PDF
        res_pdf = client.get(
            f"/payslips/{emp_id}/{run_id}?format=pdf",
            headers={"X-Employee-ID": emp_id, "X-Role": "EMPLOYEE"},
        )
        assert res_pdf.status_code == 200
        assert res_pdf.headers["content-type"] == "application/pdf"
        pdf_bytes = res_pdf.content
        assert pdf_bytes.startswith(b"%PDF-1.4")
        assert exp_net_inr.encode("latin-1") in pdf_bytes

        # Save sample PDF for report evidence
        sample_path = docs_dir / f"sample_payslip_{emp_id}_{run_id}.pdf"
        sample_path.write_bytes(pdf_bytes)
        assert sample_path.exists()

