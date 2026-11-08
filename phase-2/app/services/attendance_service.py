from calendar import monthrange
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, Optional, Union
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Attendance, Employee, Holiday, LeaveBalance, LeaveRequest, LeaveType


def normalize_emp_id(emp_id: str, db: Session) -> str:
    """Accept either EMP0002 or EMP-0002 format."""
    clean_id = emp_id.strip()
    # Try exact match first
    if db.query(Employee).filter(Employee.employee_id == clean_id).first():
        return clean_id

    # If without dash like EMP0002, try EMP-0002
    if clean_id.startswith("EMP") and "-" not in clean_id:
        dash_id = f"EMP-{clean_id[3:]}"
        if db.query(Employee).filter(Employee.employee_id == dash_id).first():
            return dash_id

    # If with dash like EMP-0002, try EMP0002
    if clean_id.startswith("EMP-"):
        nodash_id = f"EMP{clean_id[4:]}"
        if db.query(Employee).filter(Employee.employee_id == nodash_id).first():
            return nodash_id

    return clean_id


def parse_month_bounds(month_val: Union[str, date], year: Optional[int] = None, month: Optional[int] = None) -> tuple[str, date, date]:
    """Parse month input into YYYY-MM string and (start_date, end_date) range."""
    if year is not None and month is not None:
        y, m = int(year), int(month)
    elif isinstance(month_val, str):
        parts = month_val.strip().split("-")
        y = int(parts[0])
        m = int(parts[1])
    elif isinstance(month_val, date):
        y = month_val.year
        m = month_val.month
    else:
        raise ValueError(f"Invalid month value: {month_val}")

    month_str = f"{y:04d}-{m:02d}"
    last_day = monthrange(y, m)[1]
    start_date = date(y, m, 1)
    end_date = date(y, m, last_day)
    return month_str, start_date, end_date


def calculate_working_days(start_date: date, end_date: date, db: Session) -> float:
    """Calculate working days skipping Saturdays, Sundays, and company holidays."""
    if end_date < start_date:
        raise ValueError("end_date cannot be before start_date")

    holiday_records = (
        db.query(Holiday.holiday_date)
        .filter(Holiday.holiday_date >= start_date, Holiday.holiday_date <= end_date)
        .all()
    )
    holiday_set = {h[0] for h in holiday_records}

    working_days = 0
    curr = start_date
    while curr <= end_date:
        if curr.weekday() not in (5, 6) and curr not in holiday_set:
            working_days += 1
        curr += timedelta(days=1)

    return float(working_days)


def monthly_summary(
    employee_id: str,
    month: Optional[str] = None,
    db: Optional[Session] = None,
    year: Optional[int] = None,
    month_num: Optional[int] = None,
) -> Dict[str, Any]:
    """Query attendance and leave records for an employee in a given month.
    
    Returns breakdown:
    - days_present: PRESENT rows (+ MISSING_CHECKOUT counted as present)
    - days_wfh: WFH rows
    - days_absent: ABSENT / ABSENT_LOP rows
    - days_late: LATE status or late_flag == 'Y'
    - missing_checkout_count: MISSING_CHECKOUT rows
    - approved_paid_leave_days: sum of approved paid leave days falling in that month
    - lop_days: Loss of Pay days (unexcused ABSENT + approved LWP/unpaid leave)
    - overtime_hours: sum of overtime_hours for the month
    """
    if db is None:
        raise ValueError("Database session is required")

    norm_emp_id = normalize_emp_id(employee_id, db)
    month_str, start_date, end_date = parse_month_bounds(
        month or f"{year:04d}-{month_num:02d}", year=year, month=month_num
    )

    # 1. Query attendance records for the target month
    records = (
        db.query(Attendance)
        .filter(
            Attendance.employee_id == norm_emp_id,
            Attendance.attendance_date >= start_date,
            Attendance.attendance_date <= end_date,
        )
        .all()
    )

    days_present = 0
    days_wfh = 0
    days_absent = 0
    days_late = 0
    missing_checkout_count = 0
    attendance_paid_leave_count = 0
    attendance_lop_days = 0.0
    overtime_sum = 0.0

    for r in records:
        st = (r.status or "").upper().strip()
        dq = (r.data_quality_flag or "").upper().strip()
        late_f = (r.late_flag or "").upper().strip()

        # Check MISSING_CHECKOUT
        is_missing_checkout = (dq == "MISSING_CHECKOUT") or (st == "MISSING_CHECKOUT")
        if is_missing_checkout:
            missing_checkout_count += 1

        # Deterministic MISSING_CHECKOUT rule:
        # Rows marked MISSING_CHECKOUT are counted as 1.0 Present day so the employee
        # is not unfairly docked pay, but receive 0.0 overtime hours.
        if st == "PRESENT" or st == "MISSING_CHECKOUT":
            days_present += 1
        elif st == "WFH":
            days_wfh += 1
        elif st in ("ABSENT", "ABSENT_LOP"):
            days_absent += 1
            attendance_lop_days += 1.0
        elif st == "PAID_LEAVE":
            attendance_paid_leave_count += 1
        elif st == "UNPAID_LEAVE":
            attendance_lop_days += 1.0
        elif st == "HALF_DAY_UNPAID":
            attendance_lop_days += 0.5

        if late_f == "Y" or st == "LATE":
            days_late += 1

        if r.overtime_hours and not is_missing_checkout:
            overtime_sum += float(r.overtime_hours)

    # 2. Query approved leave requests falling in this month
    # Get paid vs unpaid leave types
    leave_types = {lt.leave_type_code: lt.pay_type for lt in db.query(LeaveType).all()}

    holiday_records = (
        db.query(Holiday.holiday_date)
        .filter(Holiday.holiday_date >= start_date, Holiday.holiday_date <= end_date)
        .all()
    )
    holiday_set = {h[0] for h in holiday_records}

    approved_requests = (
        db.query(LeaveRequest)
        .filter(
            LeaveRequest.employee_id == norm_emp_id,
            LeaveRequest.status.in_(["APPROVED", "Approved"]),
            LeaveRequest.start_date <= end_date,
            LeaveRequest.end_date >= start_date,
        )
        .all()
    )

    lr_paid_days = 0.0
    lr_unpaid_days = 0.0

    for req in approved_requests:
        req_start = max(req.start_date, start_date)
        req_end = min(req.end_date, end_date)
        pay_type = leave_types.get(req.leave_type_code, "Paid")

        curr = req_start
        working_days_in_month = 0.0
        while curr <= req_end:
            if curr.weekday() not in (5, 6) and curr not in holiday_set:
                working_days_in_month += 1.0
            curr += timedelta(days=1)

        if pay_type == "Paid":
            lr_paid_days += working_days_in_month
        else:
            lr_unpaid_days += working_days_in_month

    approved_paid_leave_days = float(max(attendance_paid_leave_count, lr_paid_days))
    lop_days = float(attendance_lop_days if attendance_lop_days > 0 else (days_absent + lr_unpaid_days))

    return {
        "employee_id": norm_emp_id,
        "month": month_str,
        "days_present": days_present,
        "days_wfh": days_wfh,
        "days_absent": days_absent,
        "days_late": days_late,
        "missing_checkout_count": missing_checkout_count,
        "approved_paid_leave_days": approved_paid_leave_days,
        "lop_days": lop_days,
        "overtime_hours": round(overtime_sum, 2),
    }


def apply_leave(
    employee_id: str,
    leave_type_code: str,
    start_date: date,
    end_date: date,
    reason: Optional[str] = None,
    db: Optional[Session] = None,
    leave_request_id: Optional[str] = None,
) -> LeaveRequest:
    """Apply for leave, calculate working days skipping weekends and holidays."""
    if db is None:
        raise ValueError("Database session is required")

    norm_emp_id = normalize_emp_id(employee_id, db)
    working_days = calculate_working_days(start_date, end_date, db)

    if not leave_request_id:
        import uuid
        leave_request_id = f"LR-{uuid.uuid4().hex[:6].upper()}"

    request = LeaveRequest(
        leave_request_id=leave_request_id,
        employee_id=norm_emp_id,
        leave_type_code=leave_type_code,
        start_date=start_date,
        end_date=end_date,
        days=working_days,
        reason=reason,
        status="APPLIED",
        applied_on=date.today(),
        approver_id=None,
        decided_on=None,
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return request


def approve_leave_request(request_id: str, db: Session) -> LeaveRequest:
    """Approve a leave request and deduct days from LeaveBalance."""
    req = db.query(LeaveRequest).filter(LeaveRequest.leave_request_id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Leave request not found")

    # Look up LeaveBalance
    balance = (
        db.query(LeaveBalance)
        .filter(
            LeaveBalance.employee_id == req.employee_id,
            LeaveBalance.leave_type_id == req.leave_type_code,
        )
        .first()
    )

    if not balance:
        balance = db.query(LeaveBalance).filter(LeaveBalance.employee_id == req.employee_id).first()

    if not balance:
        raise HTTPException(status_code=400, detail="Insufficient leave balance")

    # Determine remaining balance
    if balance.leave_type_id == req.leave_type_code:
        remaining = balance.remaining
    elif req.leave_type_code == "CL" and balance.cl_balance is not None:
        remaining = balance.cl_balance
    elif req.leave_type_code == "SL" and balance.sl_balance is not None:
        remaining = balance.sl_balance
    elif req.leave_type_code == "EL" and balance.el_balance is not None:
        remaining = balance.el_balance
    else:
        remaining = balance.remaining

    if remaining is None or remaining < req.days:
        raise HTTPException(status_code=400, detail="Insufficient leave balance")

    # Deduct days
    balance.remaining = float(balance.remaining or 0.0) - float(req.days)
    balance.used = float(balance.used or 0.0) + float(req.days)

    if req.leave_type_code == "CL" and balance.cl_balance is not None:
        balance.cl_balance = float(balance.cl_balance) - float(req.days)
        balance.cl_used = float(balance.cl_used or 0.0) + float(req.days)
    elif req.leave_type_code == "SL" and balance.sl_balance is not None:
        balance.sl_balance = float(balance.sl_balance) - float(req.days)
        balance.sl_used = float(balance.sl_used or 0.0) + float(req.days)
    elif req.leave_type_code == "EL" and balance.el_balance is not None:
        balance.el_balance = float(balance.el_balance) - float(req.days)
        balance.el_used_fy = float(balance.el_used_fy or 0.0) + float(req.days)

    req.status = "APPROVED"
    req.decided_on = date.today()
    db.commit()
    db.refresh(req)
    return req


def reject_leave_request(request_id: str, db: Session) -> LeaveRequest:
    """Reject a leave request without modifying LeaveBalance."""
    req = db.query(LeaveRequest).filter(LeaveRequest.leave_request_id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Leave request not found")

    req.status = "REJECTED"
    req.decided_on = date.today()
    db.commit()
    db.refresh(req)
    return req
