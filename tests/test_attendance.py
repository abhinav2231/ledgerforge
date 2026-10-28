from datetime import date
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import Holiday, LeaveBalance, LeaveRequest
from app.services.attendance_service import calculate_working_days, monthly_summary

client = TestClient(app)


def test_monthly_summary_matches_hand_counts():
    """Verify monthly_summary output against ground-truth hand counts from attendance.csv."""
    db = SessionLocal()
    try:
        # 1. EMP-0002 in 2025-04
        s_0002 = monthly_summary("EMP-0002", "2025-04", db=db)
        assert s_0002["days_present"] == 2
        assert s_0002["days_wfh"] == 18
        assert s_0002["days_absent"] == 0
        assert s_0002["days_late"] == 1
        assert s_0002["missing_checkout_count"] == 0
        assert s_0002["approved_paid_leave_days"] == 0.0
        assert s_0002["lop_days"] == 0.0
        assert s_0002["overtime_hours"] == 0.0

        # 2. EMP-0011 in 2025-04
        s_0011 = monthly_summary("EMP-0011", "2025-04", db=db)
        assert s_0011["days_present"] == 7
        assert s_0011["days_wfh"] == 10
        assert s_0011["days_absent"] == 0
        assert s_0011["days_late"] == 1
        assert s_0011["missing_checkout_count"] == 0
        assert s_0011["approved_paid_leave_days"] == 2.0
        assert s_0011["lop_days"] == 0.5
        assert s_0011["overtime_hours"] == 1.5

        # 3. EMP-0029 in 2025-04
        s_0029 = monthly_summary("EMP-0029", "2025-04", db=db)
        assert s_0029["days_present"] == 12
        assert s_0029["days_wfh"] == 7
        assert s_0029["days_absent"] == 1
        assert s_0029["days_late"] == 7
        assert s_0029["missing_checkout_count"] == 0
        assert s_0029["approved_paid_leave_days"] == 0.0
        assert s_0029["lop_days"] == 1.0
        assert s_0029["overtime_hours"] == 0.0

        # 4. EMP-0098 in 2025-04 (has MISSING_CHECKOUT)
        s_0098 = monthly_summary("EMP-0098", "2025-04", db=db)
        assert s_0098["days_present"] == 18
        assert s_0098["days_wfh"] == 1
        assert s_0098["days_absent"] == 0
        assert s_0098["days_late"] == 2
        assert s_0098["missing_checkout_count"] == 1
        assert s_0098["lop_days"] == 0.5
    finally:
        db.close()


def test_attendance_summary_endpoint():
    """Verify GET /attendance/{employee_id}/summary?month=YYYY-MM API."""
    resp = client.get("/attendance/EMP-0002/summary?month=2025-04")
    assert resp.status_code == 200
    data = resp.json()
    assert data["employee_id"] == "EMP-0002"
    assert data["month"] == "2025-04"
    assert data["days_present"] == 2
    assert data["days_wfh"] == 18
    assert data["days_late"] == 1

    # Also test without dash in employee_id
    resp_nodash = client.get("/attendance/EMP0002/summary?month=2025-04")
    assert resp_nodash.status_code == 200
    assert resp_nodash.json()["days_wfh"] == 18


def test_apply_leave_skips_weekends_and_holidays():
    """Verify leave application excludes Saturdays, Sundays, and official holidays."""
    db = SessionLocal()
    try:
        # Good Friday holiday is on 2025-04-18 (Friday)
        # Saturday is 2025-04-19, Sunday is 2025-04-20
        # If applying from Thursday 2025-04-17 to Monday 2025-04-21 (5 calendar days):
        # 04-17 (Thu) = 1 working day
        # 04-18 (Fri) = Holiday (0)
        # 04-19 (Sat) = Weekend (0)
        # 04-20 (Sun) = Weekend (0)
        # 04-21 (Mon) = 1 working day
        # Expected: 2 working days
        days = calculate_working_days(date(2025, 4, 17), date(2025, 4, 21), db=db)
        assert days == 2.0

        # Via API POST /leaves
        payload = {
            "leave_request_id": "TEST_LR_WEEKEND_HOLIDAY",
            "employee_id": "EMP-0002",
            "leave_type_code": "CL",
            "start_date": "2025-04-17",
            "end_date": "2025-04-21",
            "reason": "Long weekend trip",
        }
        resp = client.post("/leaves", json=payload)
        assert resp.status_code == 201
        data = resp.json()
        assert data["days"] == 2.0
        assert data["status"] == "APPLIED"

        # Cleanup test request
        db.query(LeaveRequest).filter(LeaveRequest.leave_request_id == "TEST_LR_WEEKEND_HOLIDAY").delete()
        db.commit()
    finally:
        db.close()


def test_leave_approval_deducts_remaining_balance():
    """Verify approving a leave request deducts days from balance and marks APPROVED."""
    db = SessionLocal()
    test_req_id = "TEST_LR_APPROVE_SUCCESS"
    test_emp = "EMP-0004"
    try:
        # Fetch initial balance
        bal = db.query(LeaveBalance).filter(LeaveBalance.employee_id == test_emp).first()
        initial_remaining = bal.remaining
        initial_used = bal.used

        # Create leave request for 2 days
        payload = {
            "leave_request_id": test_req_id,
            "employee_id": test_emp,
            "leave_type_code": "CL",
            "start_date": "2025-05-06",
            "end_date": "2025-05-07",
            "reason": "Personal work",
        }
        res_create = client.post("/leaves", json=payload)
        assert res_create.status_code == 201
        assert res_create.json()["days"] == 2.0

        # Approve leave
        res_approve = client.post(f"/leaves/{test_req_id}/approve")
        assert res_approve.status_code == 200
        assert res_approve.json()["status"] == "APPROVED"

        # Check balance in database
        db.refresh(bal)
        assert bal.remaining == initial_remaining - 2.0
        assert bal.used == initial_used + 2.0
    finally:
        db.query(LeaveRequest).filter(LeaveRequest.leave_request_id == test_req_id).delete()
        db.commit()
        db.close()


def test_leave_approval_insufficient_balance_400():
    """Verify approving leave with insufficient balance raises 400 Bad Request."""
    db = SessionLocal()
    test_req_id = "TEST_LR_INSUFFICIENT"
    test_emp = "EMP-0004"
    try:
        # Create leave request for 999 days (exceeds any balance)
        payload = {
            "leave_request_id": test_req_id,
            "employee_id": test_emp,
            "leave_type_code": "CL",
            "start_date": "2025-06-01",
            "end_date": "2029-01-01",
            "reason": "Sabbatical",
        }
        res_create = client.post("/leaves", json=payload)
        assert res_create.status_code == 201

        # Attempt to approve
        res_approve = client.post(f"/leaves/{test_req_id}/approve")
        assert res_approve.status_code == 400
        assert "Insufficient leave balance" in res_approve.json()["detail"]
    finally:
        db.query(LeaveRequest).filter(LeaveRequest.leave_request_id == test_req_id).delete()
        db.commit()
        db.close()


def test_leave_rejection_leaves_balance_untouched():
    """Verify rejecting leave sets status REJECTED without modifying balance."""
    db = SessionLocal()
    test_req_id = "TEST_LR_REJECT_TEST"
    test_emp = "EMP-0004"
    try:
        bal = db.query(LeaveBalance).filter(LeaveBalance.employee_id == test_emp).first()
        initial_remaining = bal.remaining
        initial_used = bal.used

        payload = {
            "leave_request_id": test_req_id,
            "employee_id": test_emp,
            "leave_type_code": "CL",
            "start_date": "2025-07-01",
            "end_date": "2025-07-02",
            "reason": "Test reject",
        }
        res_create = client.post("/leaves", json=payload)
        assert res_create.status_code == 201

        res_reject = client.post(f"/leaves/{test_req_id}/reject")
        assert res_reject.status_code == 200
        assert res_reject.json()["status"] == "REJECTED"

        db.refresh(bal)
        assert bal.remaining == initial_remaining
        assert bal.used == initial_used
    finally:
        db.query(LeaveRequest).filter(LeaveRequest.leave_request_id == test_req_id).delete()
        db.commit()
        db.close()
