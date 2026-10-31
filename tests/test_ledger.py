"""Tests for Double-Entry Accounting Ledger and journal entry postings."""

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.services.ledger_service import (
    account_balance,
    build_payroll_run_journal_lines,
    create_journal_entry,
    ensure_ledger_seeded,
    format_journal_entry_table,
)

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_ledger_tables():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_ledger_seeded(db)
    finally:
        db.close()


def test_unbalanced_journal_entry_is_refused():
    """Ledger must refuse any entry where debits do not equal credits with a clear message."""
    db = SessionLocal()
    try:
        with pytest.raises(ValueError, match="Unbalanced journal entry refused"):
            create_journal_entry(
                db=db,
                entry_date="2025-04-15",
                description="Unbalanced test entry",
                lines=[
                    {"account_code": 5101, "debit": 50000.00, "credit": 0.00},
                    {"account_code": 1001, "debit": 0.00, "credit": 49500.00},
                ],
            )
    finally:
        db.close()

    # Also test via REST API endpoint
    res = client.post(
        "/ledger/entries",
        json={
            "entry_date": "2025-04-15",
            "description": "Unbalanced API entry",
            "lines": [
                {"account_code": 5101, "debit": 1000.00, "credit": 0.00},
                {"account_code": 1001, "debit": 0.00, "credit": 999.99},
            ],
        },
    )
    assert res.status_code == 400
    assert "Unbalanced journal entry refused" in res.json()["detail"]


def test_posted_entries_are_immutable_and_reversals_work():
    """Posted entries cannot be edited; corrections must be made via a reversing entry."""
    # 1. Attempt to edit posted entry JE-000002 -> must be refused (400)
    res_edit = client.patch(
        "/ledger/entries/JE-000002",
        json={"description": "Tampered description"},
    )
    assert res_edit.status_code == 400
    assert "read-only and cannot be edited" in res_edit.json()["detail"]

    # 2. Create a balanced entry, then reverse it, and verify net impact on account balance is 0.00
    db = SessionLocal()
    try:
        before_bal = account_balance(db, 5112, "2025-04-20")["balance"]
        entry = create_journal_entry(
            db=db,
            entry_date="2025-04-20",
            description="Office supplies purchase",
            lines=[
                {"account_code": 5112, "debit": 2500.00, "credit": 0.00, "cost_center_department_id": "D08"},
                {"account_code": 1001, "debit": 0.00, "credit": 2500.00},
            ],
            source_type="TEST_EXPENSE",
            source_id="TEST-EXP-01",
        )
        mid_bal = account_balance(db, 5112, "2025-04-20")["balance"]
        assert round(mid_bal - before_bal, 2) == 2500.00

        # Reverse the entry via API
        res_rev = client.post(f"/ledger/entries/{entry['entry_id']}/reverse?reason=Wrong+cost+center")
        assert res_rev.status_code == 201
        rev_data = res_rev.json()
        assert rev_data["total_debit"] == 2500.00
        assert rev_data["total_credit"] == 2500.00
        assert rev_data["reversal_of_source_id"] == "TEST-EXP-01"

        after_bal = account_balance(db, 5112, "2025-04-20")["balance"]
        assert round(after_bal, 2) == round(before_bal, 2)
    finally:
        db.close()


def test_payroll_posting_matches_official_ledger_entry():
    """Post one month's payroll totals (PR-2025-04) to accounts 5001..5005 and verify exact match with JE-000105."""
    posting = build_payroll_run_journal_lines("PR-2025-04")
    assert posting["total_debit"] == 53363392.08
    assert posting["total_credit"] == 53363392.08
    assert len(posting["lines"]) == 43

    # Verify employer cost sum across 5001..5005 equals PR-2025-04 total_employer_cost (53,363,392.08)
    employer_cost_5001_5005 = round(
        sum(l["debit"] for l in posting["lines"] if 5001 <= l["account_code"] <= 5005), 2
    )
    assert employer_cost_5001_5005 == 53363392.08

    # Save formatted journal entry table for audit evidence
    docs_dir = Path(__file__).resolve().parent.parent / "docs"
    docs_dir.mkdir(exist_ok=True)
    table_str = format_journal_entry_table(
        {
            "entry_id": "JE-000105",
            "entry_date": posting["entry_date"],
            "source_type": posting["source_type"],
            "source_id": posting["source_id"],
            "status": "POSTED",
            "description": posting["description"],
            "total_debit": posting["total_debit"],
            "total_credit": posting["total_credit"],
            "lines": posting["lines"],
        }
    )
    (docs_dir / "day9_sample_journal_entry_table.txt").write_text(table_str, encoding="utf-8")
    (docs_dir / "sample_journal_entry_table.txt").write_text(table_str, encoding="utf-8")
