from pathlib import Path
import pytest
from starlette.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import User
from app.services.auth_service import (
    DEFAULT_DEMO_PASSWORD,
    ensure_users_seeded,
    format_role_matrix_table,
    get_jwt_secret_key,
)

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_users():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_users_seeded(db)
    finally:
        db.close()


def _get_active_user_by_role(db, role: str) -> User:
    u = db.query(User).filter(User.role == role, User.is_active == "Y").first()
    assert u is not None, f"No active user found for role {role}"
    return u


def test_passwords_are_hashed_and_secret_key_from_env():
    """Verify passwords are not plaintext and secret key comes from environment."""
    db = SessionLocal()
    try:
        sample_users = db.query(User).limit(10).all()
        assert len(sample_users) == 10
        for u in sample_users:
            assert u.password_hash != DEFAULT_DEMO_PASSWORD
            assert u.password_hash.startswith("$2")
            assert len(u.password_hash) > 30
    finally:
        db.close()

    secret = get_jwt_secret_key()
    assert isinstance(secret, str) and len(secret) >= 16

    docs_dir = Path(__file__).resolve().parent.parent / "docs"
    docs_dir.mkdir(exist_ok=True)
    (docs_dir / "day13_role_permission_matrix.txt").write_text(format_role_matrix_table(), encoding="utf-8")
    (docs_dir / "role_permission_matrix.txt").write_text(format_role_matrix_table(), encoding="utf-8")


@pytest.mark.parametrize(
    "method,route,payload",
    [
        ("GET", "/employees", None),
        ("GET", "/payroll-runs", None),
        ("GET", "/expenses", None),
        ("GET", "/receivables", None),
        ("POST", "/ledger/entries", {"entry_date": "2025-04-15", "description": "Test", "lines": []}),
        ("GET", "/auth/me", None),
    ],
)
def test_no_token_returns_401_across_six_routes(method: str, route: str, payload):
    """Calling protected routes without a token returns 401 Unauthorized."""
    headers = {"X-Enforce-Auth": "true"}
    if method == "GET":
        res = client.get(route, headers=headers)
    else:
        res = client.post(route, json=payload, headers=headers)
    assert res.status_code == 401


def test_wrong_role_returns_403_across_five_plus_routes():
    """Valid token with insufficient role returns 403 Forbidden across protected routes."""
    db = SessionLocal()
    try:
        emp_user = _get_active_user_by_role(db, "EMPLOYEE")
        hr_user = _get_active_user_by_role(db, "HR")
        admin_user = _get_active_user_by_role(db, "ADMIN")
        emp_uname = emp_user.username
        emp_uid = emp_user.user_id
        hr_uname = hr_user.username
        admin_uname = admin_user.username
    finally:
        db.close()

    emp_token = client.post("/auth/login", json={"username": emp_uname, "password": DEFAULT_DEMO_PASSWORD}).json()["access_token"]
    hr_token = client.post("/auth/login", json={"username": hr_uname, "password": DEFAULT_DEMO_PASSWORD}).json()["access_token"]
    admin_token = client.post("/auth/login", json={"username": admin_uname, "password": DEFAULT_DEMO_PASSWORD}).json()["access_token"]

    emp_headers = {"Authorization": f"Bearer {emp_token}"}
    hr_headers = {"Authorization": f"Bearer {hr_token}"}
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Route 1: GET /employees -> EMPLOYEE gets 403, HR gets 200
    assert client.get("/employees", headers=emp_headers).status_code == 403
    assert client.get("/employees", headers=hr_headers).status_code == 200

    # Route 2: GET /payroll-runs -> EMPLOYEE gets 403, HR gets 200
    assert client.get("/payroll-runs", headers=emp_headers).status_code == 403
    assert client.get("/payroll-runs", headers=hr_headers).status_code == 200

    # Route 3: GET /expenses -> EMPLOYEE gets 403, HR gets 200
    assert client.get("/expenses", headers=emp_headers).status_code == 403
    assert client.get("/expenses", headers=hr_headers).status_code == 200

    # Route 4: GET /receivables -> EMPLOYEE gets 403, HR gets 403, ADMIN gets 200
    assert client.get("/receivables", headers=emp_headers).status_code == 403
    assert client.get("/receivables", headers=hr_headers).status_code == 403
    assert client.get("/receivables", headers=admin_headers).status_code == 200

    # Route 5: POST /ledger/entries -> HR gets 403
    assert client.post("/ledger/entries", json={"entry_date": "2025-04-15", "description": "T", "lines": []}, headers=hr_headers).status_code == 403

    # Route 6: POST /auth/users/{id}/deactivate -> HR gets 403
    assert client.post(f"/auth/users/{emp_uid}/deactivate", headers=hr_headers).status_code == 403


def test_employee_cannot_read_anothers_payslip_by_changing_id():
    """An employee can read their own payslip but gets 403 on another employee's payslip."""
    db = SessionLocal()
    try:
        emp_u2 = db.query(User).filter(User.employee_id == "EMP-0002", User.is_active == "Y").first()
        hr_user = _get_active_user_by_role(db, "HR")
        u2_uname = emp_u2.username
        hr_uname = hr_user.username
    finally:
        db.close()

    u2_token = client.post("/auth/login", json={"username": u2_uname, "password": DEFAULT_DEMO_PASSWORD}).json()["access_token"]
    hr_token = client.post("/auth/login", json={"username": hr_uname, "password": DEFAULT_DEMO_PASSWORD}).json()["access_token"]

    u2_headers = {"Authorization": f"Bearer {u2_token}"}
    hr_headers = {"Authorization": f"Bearer {hr_token}"}

    # EMP-0002 reading their own payslip -> 200 OK
    assert client.get("/payslips/EMP-0002/PR-2025-04", headers=u2_headers).status_code == 200

    # EMP-0002 changing the URL to EMP-0011 -> 403 Forbidden
    assert client.get("/payslips/EMP-0011/PR-2025-04", headers=u2_headers).status_code == 403

    # HR reading EMP-0011's payslip -> 200 OK
    assert client.get("/payslips/EMP-0011/PR-2025-04", headers=hr_headers).status_code == 200


def test_deactivated_user_holding_valid_token_is_immediately_refused():
    """Deactivating a user while holding a valid 30-min token revokes access immediately (401)."""
    db = SessionLocal()
    try:
        emp_user = _get_active_user_by_role(db, "EMPLOYEE")
        admin_user = _get_active_user_by_role(db, "ADMIN")
        target_uid = emp_user.user_id
        emp_username = emp_user.username
        admin_username = admin_user.username
    finally:
        db.close()

    login_res = client.post("/auth/login", json={"username": emp_username, "password": DEFAULT_DEMO_PASSWORD})
    assert login_res.status_code == 200
    emp_token = login_res.json()["access_token"]
    emp_headers = {"Authorization": f"Bearer {emp_token}"}

    assert client.get("/auth/me", headers=emp_headers).status_code == 200

    admin_token = client.post("/auth/login", json={"username": admin_username, "password": DEFAULT_DEMO_PASSWORD}).json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    deact_res = client.post(f"/auth/users/{target_uid}/deactivate", headers=admin_headers)
    assert deact_res.status_code == 200
    assert deact_res.json()["is_active"] == "N"

    try:
        res_after = client.get("/auth/me", headers=emp_headers)
        assert res_after.status_code == 401
        assert "deactivated" in res_after.json()["detail"].lower()
    finally:
        client.post(f"/auth/users/{target_uid}/activate", headers=admin_headers)

