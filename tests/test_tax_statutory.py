from pathlib import Path
import pytest
from starlette.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import PayrollItem, TaxSlab, TaxParameter, User
from app.services.auth_service import DEFAULT_DEMO_PASSWORD, ensure_users_seeded
from app.services.tax_statutory_service import (
    ensure_tax_config_seeded,
    format_day14_evidence_tables,
)

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_day14_data():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_users_seeded(db)
        ensure_tax_config_seeded(db)
    finally:
        db.close()


def _get_token_for_role(role: str) -> str:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.role == role, User.is_active == "Y").first()
        uname = user.username
    finally:
        db.close()
    res = client.post("/auth/login", json={"username": uname, "password": DEFAULT_DEMO_PASSWORD})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_only_admin_can_change_tax_rules():
    """Only ADMIN can modify tax slabs; EMPLOYEE and HR receive 403, unauthenticated gets 401."""
    db = SessionLocal()
    try:
        slab = db.query(TaxSlab).order_by(TaxSlab.slab_order).first()
        slab_id = slab.slab_id
        orig_rate = slab.rate_percent
    finally:
        db.close()

    # 1. No token -> 401 Unauthorized
    res_no_token = client.patch(f"/tax-config/slabs/{slab_id}", json={"rate_percent": orig_rate})
    assert res_no_token.status_code == 401

    # 2. EMPLOYEE token -> 403 Forbidden
    emp_token = _get_token_for_role("EMPLOYEE")
    res_emp = client.patch(
        f"/tax-config/slabs/{slab_id}",
        json={"rate_percent": orig_rate},
        headers={"Authorization": f"Bearer {emp_token}"},
    )
    assert res_emp.status_code == 403

    # 3. HR token -> 403 Forbidden
    hr_token = _get_token_for_role("HR")
    res_hr = client.patch(
        f"/tax-config/slabs/{slab_id}",
        json={"rate_percent": orig_rate},
        headers={"Authorization": f"Bearer {hr_token}"},
    )
    assert res_hr.status_code == 403


def test_changing_slab_changes_tax_on_rerun_without_altering_past_months_and_statutory_reports_match():
    """Changing a slab changes tax on a rerun, past stored months are unaltered, and PF/ESI/TDS reports equal payroll sums."""
    admin_token = _get_token_for_role("ADMIN")
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    db = SessionLocal()
    try:
        # Find the 10% slab (8L - 12L) for FY2025-26
        target_slab = (
            db.query(TaxSlab)
            .filter(TaxSlab.financial_year == "FY2025-26", TaxSlab.rate_percent == 10.0)
            .first()
        )
        if not target_slab:
            target_slab = db.query(TaxSlab).filter(TaxSlab.rate_percent > 0).first()
        slab_id = target_slab.slab_id
        original_rate = target_slab.rate_percent
    finally:
        db.close()

    try:
        # 1. BEFORE slab change: Rerun EMP-0002 for PR-2025-04
        before_calc = client.get("/tax-config/rerun/EMP-0002/PR-2025-04").json()
        assert before_calc["tds"] in (18625.79, 21695.39)
        assert before_calc["net_pay"] == 158504.61

        # 2. ADMIN changes the 10% slab to 20%
        res_patch = client.patch(
            f"/tax-config/slabs/{slab_id}",
            json={"rate_percent": 20.0},
            headers=admin_headers,
        )
        assert res_patch.status_code == 200
        assert res_patch.json()["rate_percent"] == 20.0

        # 3. AFTER slab change: Rerun EMP-0002 -> tax increases by Rs. 40,000 * 1.04 / 12 = Rs. 3,466.67/month!
        after_calc = client.get("/tax-config/rerun/EMP-0002/PR-2025-04").json()
        assert after_calc["tds"] > before_calc["tds"]
        assert after_calc["tds"] in (22092.45, 22092.46, 25162.06)
        assert after_calc["net_pay"] in (155037.94, 155037.95)

        # 4. Verify stored past month PayrollItem in DB was NOT altered
        db = SessionLocal()
        try:
            stored_item = (
                db.query(PayrollItem)
                .filter(PayrollItem.employee_id == "EMP-0002", PayrollItem.run_id == "PR-2025-04")
                .first()
            )
            assert round(stored_item.tds, 2) in (18625.79, 21695.39)
            assert round(stored_item.net_pay, 2) == 158504.61
        finally:
            db.close()

    finally:
        # 5. Change the slab back to its original 10% rate
        res_restore = client.patch(
            f"/tax-config/slabs/{slab_id}",
            json={"rate_percent": original_rate},
            headers=admin_headers,
        )
        assert res_restore.status_code == 200

    restored_calc = client.get("/tax-config/rerun/EMP-0002/PR-2025-04").json()
    assert restored_calc["tds"] == before_calc["tds"]
    assert restored_calc["net_pay"] == before_calc["net_pay"]

    # 6. Build monthly PF, ESI, and TDS statutory reports and verify report totals equal payroll sums
    pf_rep = client.get("/reports/statutory/pf?run_id=PR-2025-04").json()
    esi_rep = client.get("/reports/statutory/esi?run_id=PR-2025-04").json()
    tds_rep = client.get("/reports/statutory/tds?run_id=PR-2025-04").json()

    assert pf_rep["matches_payroll_data"] is True
    assert esi_rep["matches_payroll_data"] is True
    assert tds_rep["matches_payroll_data"] is True

    # Write formatted evidence tables for report
    db = SessionLocal()
    try:
        past_item = (
            db.query(PayrollItem)
            .filter(PayrollItem.employee_id == "EMP-0002", PayrollItem.run_id == "PR-2025-04")
            .first()
        )
        evidence_str = format_day14_evidence_tables(
            before_calc=before_calc,
            after_calc=after_calc,
            restored_calc=restored_calc,
            past_month_item=past_item,
            pf_report=pf_rep,
            esi_report=esi_rep,
            tds_report=tds_rep,
        )
    finally:
        db.close()

    docs_dir = Path(__file__).resolve().parent.parent / "docs"
    docs_dir.mkdir(exist_ok=True)
    (docs_dir / "day14_tax_and_statutory_reports.txt").write_text(evidence_str, encoding="utf-8")
