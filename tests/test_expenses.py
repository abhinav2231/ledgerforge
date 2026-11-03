"""Tests for vendors, expense bills, separation of duties, duplicate detection, and spend reconciliation."""

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Expense, JournalEntry, JournalLine
from app.services.expense_service import (
    ensure_expenses_seeded,
    format_monthly_expense_comparison_table,
    get_spend_report_and_reconciliation,
)
from app.services.ledger_service import account_balance

client = TestClient(app)


@pytest.fixture(autouse=True)
def seed_day11_data():
    """Ensure database tables and initial dataset are populated."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_expenses_seeded(db)
    finally:
        db.close()


def test_monthly_spend_totals_match_csv():
    """Verify monthly spend totals match official expense records across all 18 months."""
    res = client.get("/expenses/spend-report")
    assert res.status_code == 200
    report = res.json()
    assert report["all_months_match_csv"] is True
    assert len(report["monthly_comparison"]) == 18
    for m_row in report["monthly_comparison"]:
        assert m_row["status"] == "MATCH"
        assert m_row["difference"] == 0.0

    # Save formatted table for report documentation
    docs_dir = Path(__file__).resolve().parent.parent / "docs"
    docs_dir.mkdir(exist_ok=True)
    table_str = format_monthly_expense_comparison_table(report)
    (docs_dir / "day11_monthly_expense_comparison.txt").write_text(table_str, encoding="utf-8")
    (docs_dir / "monthly_expense_comparison.txt").write_text(table_str, encoding="utf-8")


def test_bill_cannot_be_paid_before_approval_and_separation_of_duties():
    """Verify bills cannot be paid prior to approval, separation of duties is enforced, and expenses are not double-counted."""
    db = SessionLocal()
    try:
        exp_5104_before = account_balance(db, 5104)["balance"]
        gst_1200_before = account_balance(db, 1200)["balance"]
        ap_2001_before = account_balance(db, 2001)["balance"]
        bank_1001_before = account_balance(db, 1001)["balance"]

        # 1. Submit a new bill (50,000 + 18% GST = 59,000) by U-0100
        res_sub = client.post(
            "/expenses",
            json={
                "vendor_id": "V-001",
                "bill_reference": "BILL-TEST-DAY11-001",
                "expense_date": "2025-09-10",
                "amount_excl_gst": 50000.0,
                "gst_rate_percent": 18.0,
                "category_account": 5104,
                "department_id": "D01",
                "description": "Cloud server cluster test",
                "submitted_by": "U-0100",
            },
        )
        assert res_sub.status_code == 201
        bill = res_sub.json()
        exp_id = bill["expense_id"]
        assert bill["status"] == "SUBMITTED"
        assert bill["ledger_entry_id"] is None

        # 2. Attempt to pay BEFORE approval -> must be refused (400)
        res_early_pay = client.post(
            f"/expenses/{exp_id}/pay",
            json={"paid_date": "2025-09-12", "payment_mode": "NEFT", "paid_by": "U-0200"},
        )
        assert res_early_pay.status_code == 400
        assert "cannot be paid before approval" in res_early_pay.json()["detail"]

        # 3. Attempt self-approval by U-0100 -> must be refused (Separation of duties)
        res_self_app = client.post(
            f"/expenses/{exp_id}/approve",
            json={"approved_by": "U-0100"},
        )
        assert res_self_app.status_code == 400
        assert "Separation of duties violation" in res_self_app.json()["detail"]

        # 4. Approve by a different user (U-0200) -> posts Expense (5104) + GST (1200) vs Payable (2001)
        res_app = client.post(
            f"/expenses/{exp_id}/approve",
            json={"approved_by": "U-0200"},
        )
        assert res_app.status_code == 200
        app_bill = res_app.json()
        assert app_bill["status"] == "APPROVED"
        assert app_bill["ledger_entry_id"] is not None

        assert round(account_balance(db, 5104)["balance"] - exp_5104_before, 2) == 50000.0
        assert round(account_balance(db, 1200)["balance"] - gst_1200_before, 2) == 9000.0
        assert round(account_balance(db, 2001)["balance"] - ap_2001_before, 2) == 59000.0

        # 5. Pay the approved bill -> clears Payable (2001) and credits Bank (1001); Expense (5104) is NOT counted twice
        res_pay = client.post(
            f"/expenses/{exp_id}/pay",
            json={"paid_date": "2025-09-15", "payment_mode": "NEFT", "paid_by": "U-0200"},
        )
        assert res_pay.status_code == 200
        paid_bill = res_pay.json()
        assert paid_bill["status"] == "PAID"
        assert paid_bill["payment_ledger_entry_id"] is not None

        # Expense 5104 remains +50,000 (not doubled), Payable 2001 returns to original balance, Bank decreases by 59,000
        assert round(account_balance(db, 5104)["balance"] - exp_5104_before, 2) == 50000.0
        assert round(account_balance(db, 2001)["balance"], 2) == round(ap_2001_before, 2)
        assert round(bank_1001_before - account_balance(db, 1001)["balance"], 2) == 59000.0

        # Clean up test records
        for je_id in [app_bill["ledger_entry_id"], paid_bill["payment_ledger_entry_id"]]:
            db.query(JournalLine).filter(JournalLine.entry_id == je_id).delete()
            db.query(JournalEntry).filter(JournalEntry.entry_id == je_id).delete()
        db.query(Expense).filter(Expense.expense_id == exp_id).delete()
        db.commit()
    finally:
        db.close()


def test_duplicate_bill_detector():
    """Verify duplicate bill detector flags exact bill reference and same vendor+date+amount."""
    db = SessionLocal()
    created_id = None
    try:
        # 1. Create initial bill
        res1 = client.post(
            "/expenses",
            json={
                "vendor_id": "V-002",
                "bill_reference": "BILL-DUP-CHECK-99",
                "expense_date": "2025-09-18",
                "amount_excl_gst": 25000.0,
                "gst_rate_percent": 18.0,
                "submitted_by": "U-0101",
            },
        )
        assert res1.status_code == 201
        created_id = res1.json()["expense_id"]

        # 2. Submit duplicate with same vendor_id + bill_reference -> refused with 409 Conflict
        res_dup_ref = client.post(
            "/expenses",
            json={
                "vendor_id": "V-002",
                "bill_reference": "BILL-DUP-CHECK-99",
                "expense_date": "2025-09-25",
                "amount_excl_gst": 99999.0,
                "gst_rate_percent": 18.0,
                "submitted_by": "U-0101",
            },
        )
        assert res_dup_ref.status_code == 409
        assert "Duplicate bill detected" in res_dup_ref.json()["detail"]

        # 3. Submit likely duplicate with different reference but same vendor_id + expense_date + total_amount -> 409 Conflict
        res_dup_amt = client.post(
            "/expenses",
            json={
                "vendor_id": "V-002",
                "bill_reference": "BILL-DIFFERENT-REF-99",
                "expense_date": "2025-09-18",
                "amount_excl_gst": 25000.0,
                "gst_rate_percent": 18.0,
                "submitted_by": "U-0101",
            },
        )
        assert res_dup_amt.status_code == 409
        assert "Likely duplicate bill detected" in res_dup_amt.json()["detail"]
    finally:
        if created_id:
            db.query(Expense).filter(Expense.expense_id == created_id).delete()
            db.commit()
        db.close()

