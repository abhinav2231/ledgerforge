from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models import Employee

client = TestClient(app)


def test_list_employees_pagination():
    response = client.get("/employees?limit=10&offset=0")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 745
    assert data["limit"] == 10
    assert data["offset"] == 0
    assert len(data["items"]) == 10


def test_list_employees_filter_by_department():
    sample = client.get("/employees?limit=1").json()["items"][0]
    dept_id = sample["department_id"]

    response = client.get(f"/employees?department_id={dept_id}&limit=25")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] > 0
    assert all(emp["department_id"] == dept_id for emp in data["items"])


def test_list_employees_search():
    sample = client.get("/employees?limit=1").json()["items"][0]
    emp_id = sample["employee_id"]

    response = client.get(f"/employees?search={emp_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 1
    assert any(emp["employee_id"] == emp_id for emp in data["items"])


def test_get_single_employee():
    sample = client.get("/employees?limit=1").json()["items"][0]
    emp_id = sample["employee_id"]

    response = client.get(f"/employees/{emp_id}")
    assert response.status_code == 200
    assert response.json()["employee_id"] == emp_id


def test_get_employee_not_found_404():
    response = client.get("/employees/EMP_NON_EXISTENT_99999")
    assert response.status_code == 404


def test_create_employee_validation_error_422():
    invalid_payload = {
        "employee_id": "E9999",
        "first_name": "Test",
        "last_name": "User",
        "full_name": "Test User",
        "work_email": "not-an-email",  # Invalid email triggers 422
        "hire_date": "invalid-date",   # Invalid date triggers 422
        "department_id": "D01",
        "role_id": "R01",
    }
    response = client.post("/employees", json=invalid_payload)
    assert response.status_code == 422


def test_create_patch_and_soft_delete_employee():
    sample = client.get("/employees?limit=1").json()["items"][0]
    test_id = "EMP_TEST_DAY4"

    # Ensure clean state before test
    db = SessionLocal()
    db.query(Employee).filter(Employee.employee_id == test_id).delete()
    db.commit()
    db.close()

    try:
        # 1. POST (Create)
        payload = {
            "employee_id": test_id,
            "first_name": "Aarav",
            "last_name": "Sharma",
            "full_name": "Aarav Sharma",
            "work_email": "aarav.sharma.day4test@zenithnova.com",
            "hire_date": "2025-01-15",
            "employment_status": "Active",
            "employment_type": "Full-Time",
            "department_id": sample["department_id"],
            "role_id": sample["role_id"],
            "manager_id": sample["employee_id"],
        }
        create_resp = client.post("/employees", json=payload)
        assert create_resp.status_code == 201

        # 2. PATCH (Partial Update)
        patch_resp = client.patch(
            f"/employees/{test_id}",
            json={"work_location": "Bengaluru", "work_mode": "Hybrid"},
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["work_location"] == "Bengaluru"

        # 3. DELETE (Soft Delete — sets exit_date, never destroys record)
        del_resp = client.delete(f"/employees/{test_id}?exit_date=2025-06-30")
        assert del_resp.status_code == 200
        deleted_data = del_resp.json()
        assert deleted_data["exit_date"] == "2025-06-30"
        assert deleted_data["employment_status"] == "Exited"

        # Verify record still exists in DB (history preserved)
        get_resp = client.get(f"/employees/{test_id}")
        assert get_resp.status_code == 200
        assert get_resp.json()["exit_date"] == "2025-06-30"
    finally:
        # Clean up test row so DB stays at 745 for seed count checks
        db = SessionLocal()
        db.query(Employee).filter(Employee.employee_id == test_id).delete()
        db.commit()
        db.close()


def test_get_employee_team():
    sample = client.get("/employees?limit=1").json()["items"][0]
    emp_id = sample["employee_id"]

    response = client.get(f"/employees/{emp_id}/team")
    assert response.status_code == 200
    data = response.json()
    assert data["manager"]["employee_id"] == emp_id
    assert isinstance(data["direct_reports"], list)
    assert data["direct_reports_count"] == len(data["direct_reports"])


def test_get_employee_team_not_found_404():
    response = client.get("/employees/UNKNOWN_MGR_999/team")
    assert response.status_code == 404
