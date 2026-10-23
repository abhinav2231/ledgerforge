from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models import SalaryStructure

client = TestClient(app)


def test_march_salary_preserved_after_june_raise():
    """Verify the system knows what was paid in March even after a June raise."""
    sample_emp = client.get("/employees?limit=1").json()["items"][0]
    emp_id = sample_emp["employee_id"]

    db = SessionLocal()
    db.query(SalaryStructure).filter(
        SalaryStructure.salary_id.in_(["SAL_TEST_MAR", "SAL_TEST_JUN"])
    ).delete(synchronize_session=False)
    db.commit()
    db.close()

    try:
        # 1. Create initial salary effective Jan 1, 2025 (600,000 CTC)
        jan_payload = {
            "salary_id": "SAL_TEST_MAR",
            "employee_id": emp_id,
            "effective_from": "2025-01-01",
            "effective_to": None,
            "annual_ctc": 600000.0,
            "basic_monthly": 20000.0,
            "hra_monthly": 10000.0,
            "special_allowance_monthly": 20000.0,
            "revision_reason": "Initial Hire Band",
        }
        r1 = client.post("/salaries", json=jan_payload)
        assert r1.status_code == 201

        # 2. Give a June raise effective June 1, 2025 (750,000 CTC)
        jun_payload = {
            "salary_id": "SAL_TEST_JUN",
            "employee_id": emp_id,
            "effective_from": "2025-06-01",
            "effective_to": None,
            "annual_ctc": 750000.0,
            "basic_monthly": 25000.0,
            "hra_monthly": 12500.0,
            "special_allowance_monthly": 25000.0,
            "revision_reason": "Mid-Year Promotion Raise",
        }
        r2 = client.post("/salaries", json=jun_payload)
        assert r2.status_code == 201

        # 3. Query what was paid in March (2025-03-15) -> Must return 600,000!
        march_resp = client.get(
            f"/employees/{emp_id}/salaries/as-of?as_of=2025-03-15"
        )
        assert march_resp.status_code == 200
        assert march_resp.json()["annual_ctc"] == 600000.0
        assert march_resp.json()["effective_to"] == "2025-05-31"

        # 4. Query what is paid in July (2025-07-15) -> Must return 750,000!
        july_resp = client.get(
            f"/employees/{emp_id}/salaries/as-of?as_of=2025-07-15"
        )
        assert july_resp.status_code == 200
        assert july_resp.json()["annual_ctc"] == 750000.0
        assert july_resp.json()["effective_to"] is None

        # 5. Verify full history list
        hist_resp = client.get(f"/employees/{emp_id}/salaries")
        assert hist_resp.status_code == 200
        assert len(hist_resp.json()) >= 2
    finally:
        db = SessionLocal()
        db.query(SalaryStructure).filter(
            SalaryStructure.salary_id.in_(["SAL_TEST_MAR", "SAL_TEST_JUN"])
        ).delete(synchronize_session=False)
        db.commit()
        db.close()
