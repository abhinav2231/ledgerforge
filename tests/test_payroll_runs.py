from datetime import date
from decimal import Decimal
from pathlib import Path
import pytest
from starlette.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import PayrollRun, PayrollItem, JournalEntry, JournalLine
from app.services.payroll_run_service import (
    get_check2_reconciliation,
    format_check2_reconciliation_table,
    approve_and_post_payroll_run,
)


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def test_list_payroll_runs(client):
    res = client.get("/payroll-runs")
    assert res.status_code == 200
    runs = res.json()
    assert len(runs) >= 18
    # Verify first run
    first = runs[0]
    assert first["run_id"] == "PR-2025-04"
    assert first["employees_paid"] > 0
    assert first["total_employer_cost"] > 0


def test_get_payroll_run_detail_and_items(client):
    res = client.get("/payroll-runs/PR-2025-04")
    assert res.status_code == 200
    data = res.json()
    assert data["run_id"] == "PR-2025-04"
    assert data["employees_paid"] == 386
    assert data["payroll_items_count"] == 386

    # Check items pagination
    items_res = client.get("/payroll-runs/PR-2025-04/items?limit=10&offset=0")
    assert items_res.status_code == 200
    items_data = items_res.json()
    assert items_data["run_id"] == "PR-2025-04"
    assert items_data["total_items"] == 386
    assert len(items_data["items"]) == 10
    first_item = items_data["items"][0]
    assert "employee_id" in first_item
    assert "earned_fixed_pay" in first_item
    assert "employer_cost" in first_item


def test_check2_monthly_reconciliation(client):
    """Verify that all 18 historical months match between payroll_runs and accounts 5001-5005."""
    res = client.get("/payroll-runs/reconciliation/check-2")
    assert res.status_code == 200
    report = res.json()
    assert report["status"] == "PASSED"
    assert report["is_reconciled"] is True
    assert report["total_runs_audited"] >= 18
    assert report["matched_runs"] == report["total_runs_audited"]
    assert report["mismatched_runs"] == 0
    assert report["max_discrepancy"] < 0.01

    # Output ASCII report to docs/
    ascii_table = format_check2_reconciliation_table(report)
    docs_dir = Path("docs")
    docs_dir.mkdir(parents=True, exist_ok=True)
    with open(docs_dir / "day12_check2_reconciliation.txt", "w", encoding="utf-8") as f:
        f.write(ascii_table)
    with open(docs_dir / "check2_reconciliation.txt", "w", encoding="utf-8") as f:
        f.write(ascii_table)


def test_payroll_run_lifecycle_and_idempotency(client):
    """Test full state machine: DRAFT -> PROCESSED -> APPROVED (idempotent) -> PAID."""
    db = SessionLocal()
    test_run_id = "PR-2099-01"
    try:
        # Cleanup if leftover from previous run
        existing_items = db.query(PayrollItem).filter(PayrollItem.run_id == test_run_id).all()
        for it in existing_items:
            db.delete(it)
        existing_run = db.query(PayrollRun).filter(PayrollRun.run_id == test_run_id).first()
        if existing_run:
            db.delete(existing_run)
        db.commit()

        # 1. Create DRAFT run
        payload = {
            "period_start": "2099-01-01",
            "period_end": "2099-01-31",
            "run_by": "U-0001",
        }
        res_create = client.post("/payroll-runs", json=payload)
        assert res_create.status_code == 201
        draft = res_create.json()
        assert draft["run_id"] == test_run_id
        assert draft["status"] == "DRAFT"
        assert draft["idempotency_key"] == "payroll:2099-01:ZNT"

        # Refuse duplicate draft for same period
        res_dup = client.post("/payroll-runs", json=payload)
        assert res_dup.status_code == 400

        # Seed sample payroll items for this test run
        sample_item1 = PayrollItem(
            payroll_item_id="PI-TEST-001",
            run_id=test_run_id,
            employee_id="EMP-0002",
            period_start=date(2099, 1, 1),
            period_end=date(2099, 1, 31),
            department_id="D01",
            role_id="ROL-001",
            calendar_days=31,
            days_employed=31,
            lop_days=0.0,
            payable_days=31.0,
            monthly_fixed_gross=100000.0,
            basic=50000.0,
            hra=30000.0,
            conveyance=5000.0,
            medical=5000.0,
            special_allowance=10000.0,
            earned_fixed_pay=100000.0,
            overtime_hours_paid=0.0,
            overtime_pay=0.0,
            variable_pay=10000.0,
            variable_pay_type="BONUS",
            gross_pay=110000.0,
            pf_employee=6000.0,
            esi_employee=0.0,
            professional_tax=200.0,
            tds=10000.0,
            other_deductions=0.0,
            total_deductions=16200.0,
            net_pay=93800.0,
            pf_employer=6000.0,
            esi_employer=0.0,
            employer_cost=116000.0,
            calculation_note="Test item 1",
        )
        sample_item2 = PayrollItem(
            payroll_item_id="PI-TEST-002",
            run_id=test_run_id,
            employee_id="EMP-0011",
            period_start=date(2099, 1, 1),
            period_end=date(2099, 1, 31),
            department_id="D02",
            role_id="ROL-005",
            calendar_days=31,
            days_employed=31,
            lop_days=0.0,
            payable_days=31.0,
            monthly_fixed_gross=60000.0,
            basic=30000.0,
            hra=18000.0,
            conveyance=3000.0,
            medical=3000.0,
            special_allowance=6000.0,
            earned_fixed_pay=60000.0,
            overtime_hours_paid=5.0,
            overtime_pay=2500.0,
            variable_pay=0.0,
            variable_pay_type=None,
            gross_pay=62500.0,
            pf_employee=3600.0,
            esi_employee=469.0,
            professional_tax=200.0,
            tds=3000.0,
            other_deductions=500.0,
            total_deductions=7769.0,
            net_pay=54731.0,
            pf_employer=3600.0,
            esi_employer=2031.0,
            employer_cost=68131.0,
            calculation_note="Test item 2",
        )
        db.add(sample_item1)
        db.add(sample_item2)
        db.commit()

        # 2. Process run
        res_proc = client.post(f"/payroll-runs/{test_run_id}/process")
        assert res_proc.status_code == 200
        proc_data = res_proc.json()
        assert proc_data["status"] == "PROCESSED"
        assert proc_data["employees_paid"] == 2
        assert proc_data["total_gross"] == 172500.0
        assert proc_data["total_employer_cost"] == 184131.0

        # 3. Approve run (First click)
        res_app1 = client.post(
            f"/payroll-runs/{test_run_id}/approve",
            json={"approved_by": "U-0099"},
        )
        assert res_app1.status_code == 200
        app1_data = res_app1.json()
        assert app1_data["status"] == "APPROVED"
        assert app1_data["idempotent_replay"] is False
        je_id = app1_data["journal_entry_id"]
        assert je_id is not None

        # Verify posted JE in ledger
        je_row = db.query(JournalEntry).filter(JournalEntry.entry_id == je_id).first()
        assert je_row is not None
        assert je_row.status == "POSTED"
        assert je_row.total_debit == 184131.0
        assert je_row.total_credit == 184131.0

        # 4. Approve run (Second click - Idempotency protection)
        res_app2 = client.post(
            f"/payroll-runs/{test_run_id}/approve",
            json={"approved_by": "U-0099"},
        )
        assert res_app2.status_code == 200
        app2_data = res_app2.json()
        assert app2_data["journal_entry_id"] == je_id
        assert app2_data["idempotent_replay"] is True

        # Ensure no duplicate JE was created
        matching_jes = (
            db.query(JournalEntry)
            .filter(
                JournalEntry.source_type == "PAYROLL_RUN",
                JournalEntry.source_id == test_run_id,
            )
            .all()
        )
        assert len(matching_jes) == 1

        # 5. Pay run
        res_pay = client.post(
            f"/payroll-runs/{test_run_id}/pay",
            json={"pay_date": "2099-02-01"},
        )
        assert res_pay.status_code == 200
        pay_data = res_pay.json()
        assert pay_data["status"] == "PAID"
        assert pay_data["pay_date"] == "2099-02-01"

        # 6. Reverse run
        res_rev = client.post(
            f"/payroll-runs/{test_run_id}/reverse",
            json={"reason": "Audit correction", "created_by": "U-0001"},
        )
        assert res_rev.status_code == 200
        rev_data = res_rev.json()
        assert rev_data["status"] == "REVERSED"
        rev_je_id = rev_data["reversal_journal_entry_id"]

        # Check reversing JE
        rev_je = db.query(JournalEntry).filter(JournalEntry.entry_id == rev_je_id).first()
        assert rev_je is not None
        assert rev_je.source_type == "PAYROLL_RUN_REVERSAL"
        assert rev_je.total_debit == 184131.0
        assert rev_je.total_credit == 184131.0

    finally:
        # Cleanup
        try:
            db.query(JournalLine).filter(JournalLine.entry_id.in_([je_id, rev_je_id])).delete()
            db.query(JournalEntry).filter(JournalEntry.entry_id.in_([je_id, rev_je_id])).delete()
            db.query(PayrollItem).filter(PayrollItem.run_id == test_run_id).delete()
            db.query(PayrollRun).filter(PayrollRun.run_id == test_run_id).delete()
            db.commit()
        except Exception:
            pass
        db.close()


def test_atomic_rollback_on_failure(client, monkeypatch):
    """Test that failure during ledger posting rolls back the entire transaction atomically."""
    db = SessionLocal()
    rollback_run_id = "PR-2099-02"
    try:
        # Cleanup
        db.query(PayrollItem).filter(PayrollItem.run_id == rollback_run_id).delete()
        db.query(PayrollRun).filter(PayrollRun.run_id == rollback_run_id).delete()
        db.commit()

        # Create DRAFT and add item
        client.post(
            "/payroll-runs",
            json={
                "period_start": "2099-02-01",
                "period_end": "2099-02-28",
                "run_by": "U-0001",
            },
        )
        item = PayrollItem(
            payroll_item_id="PI-ROLLBACK-001",
            run_id=rollback_run_id,
            employee_id="EMP-0002",
            period_start=date(2099, 2, 1),
            period_end=date(2099, 2, 28),
            department_id="D01",
            calendar_days=28,
            days_employed=28,
            payable_days=28.0,
            monthly_fixed_gross=50000.0,
            basic=25000.0,
            hra=15000.0,
            earned_fixed_pay=50000.0,
            gross_pay=50000.0,
            total_deductions=5000.0,
            net_pay=45000.0,
            employer_cost=50000.0,
        )
        db.add(item)
        db.commit()

        # Process run
        client.post(f"/payroll-runs/{rollback_run_id}/process")

        # Mock an error right before commit
        from app.services import payroll_run_service

        def mock_error(*args, **kwargs):
            raise RuntimeError("Simulated database failure during ledger posting")

        monkeypatch.setattr(payroll_run_service, "create_journal_entry", mock_error)

        res = client.post(
            f"/payroll-runs/{rollback_run_id}/approve",
            json={"approved_by": "U-0099"},
        )
        assert res.status_code == 500
        assert "Simulated database failure" in res.json()["detail"]

        # Verify atomic rollback: run status should remain PROCESSED and no journal entry exists
        db.expire_all()
        run = db.query(PayrollRun).filter(PayrollRun.run_id == rollback_run_id).first()
        assert run.status == "PROCESSED"
        assert run.journal_entry_id is None

        # Verify no orphan journal entries were created
        jes = db.query(JournalEntry).filter(JournalEntry.source_id == rollback_run_id).all()
        assert len(jes) == 0

    finally:
        try:
            db.query(PayrollItem).filter(PayrollItem.run_id == rollback_run_id).delete()
            db.query(PayrollRun).filter(PayrollRun.run_id == rollback_run_id).delete()
            db.commit()
        except Exception:
            pass
        db.close()

