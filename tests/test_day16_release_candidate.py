"""Tests for Day 16 Release Candidate: /api/v1 Versioning, Background Bulk Payroll Queue, and Container Safety (LF-16)."""

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import User
from app.services.auth_service import DEFAULT_DEMO_PASSWORD, ensure_users_seeded
from app.services.payroll_run_service import ensure_payroll_runs_seeded

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_day16():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_users_seeded(db)
        ensure_payroll_runs_seeded(db)
    finally:
        db.close()


def test_api_v1_versioned_routes_work_across_all_modules():
    """Task 16 Item 2: Verify core routes respond under /api/v1 prefix."""
    r_health = client.get("/api/v1/health")
    assert r_health.status_code == 200
    assert r_health.json()["api_prefix"] == "/api/v1"

    r_dept = client.get("/api/v1/departments")
    assert r_dept.status_code == 200
    assert len(r_dept.json()) >= 11

    r_emp = client.get("/api/v1/employees?limit=5")
    assert r_emp.status_code == 200
    assert len(r_emp.json()) == 5

    r_tb = client.get("/api/v1/reports/trial-balance")
    assert r_tb.status_code == 200
    assert r_tb.json()["is_balanced"] is True

    r_pnl = client.get("/api/v1/reports/profit-and-loss")
    assert r_pnl.status_code == 200
    assert r_pnl.json()["net_profit"] != 0


def test_bulk_18_month_payroll_background_job_and_progress_endpoint():
    """Task 16 Item 1 & Checklist 4: Run 18-month payroll as a background job and verify progress reaches 100%."""
    res_post = client.post("/api/v1/jobs/payroll-bulk")
    assert res_post.status_code == 202
    job_data = res_post.json()
    job_id = job_data["job_id"]
    assert job_id.startswith("JOB-")

    # Poll the progress endpoint (TestClient executes FastAPI BackgroundTasks before returning)
    res_prog = client.get(f"/api/v1/jobs/{job_id}")
    assert res_prog.status_code == 200
    prog = res_prog.json()
    assert prog["status"] == "COMPLETED"
    assert prog["total_steps"] == 18
    assert prog["completed_steps"] == 18
    assert prog["progress_percent"] == 100.0
    assert prog["result_summary"]["months_processed"] == 18
    assert prog["result_summary"]["total_payslip_rows"] == 7340
    assert prog["result_summary"]["ledger_reconciled_all_18_months"] is True
    assert prog["result_summary"]["max_ledger_diff"] == 0.0


def test_api_v1_rbac_and_salaries_weakest_area_coverage():
    """Task 16 Item 3: Strengthen test coverage on /api/v1/salaries, /api/v1/auth, and error branches."""
    # 1. Test /api/v1/salaries/{employee_id}
    r_sal = client.get("/api/v1/salaries/EMP-0002")
    assert r_sal.status_code == 200
    assert r_sal.json()["employee_id"] == "EMP-0002"

    r_sal_404 = client.get("/api/v1/salaries/EMP-999999")
    assert r_sal_404.status_code == 404

    # 2. Test /api/v1/auth/login and /api/v1/auth/me
    db = SessionLocal()
    try:
        admin_user = db.query(User).filter(User.role == "ADMIN", User.is_active == "Y").first()
        uname = admin_user.username
    finally:
        db.close()

    r_login = client.post("/api/v1/auth/login", json={"username": uname, "password": DEFAULT_DEMO_PASSWORD})
    assert r_login.status_code == 200
    token = r_login.json()["access_token"]

    r_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r_me.status_code == 200
    assert r_me.json()["role"] == "ADMIN"

    # 3. Non-existent job returns 404
    r_bad_job = client.get("/api/v1/jobs/JOB-DOESNOTEXIST")
    assert r_bad_job.status_code == 404


def test_dockerfile_and_docker_compose_contain_no_secrets():
    """Task 16 Item 4, 5 & Checklist 3: Verify Dockerfile, .dockerignore, and docker-compose.yml exist and bake no secrets."""
    root = Path(__file__).resolve().parent.parent
    dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")
    dockerignore = (root / ".dockerignore").read_text(encoding="utf-8")
    compose = (root / "docker-compose.yml").read_text(encoding="utf-8")

    assert ".env" in dockerignore
    assert "COPY .env" not in dockerfile
    assert "services:" in compose
    assert "db:" in compose
    assert "redis:" in compose
    assert "api:" in compose
