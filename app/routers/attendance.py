from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Attendance, LeaveBalance, LeaveRequest
from app.schemas import (
    LeaveApplyRequest,
    LeaveBalanceResponse,
    LeaveResponse,
    MonthlySummaryResponse,
)
from app.services.attendance_service import (
    apply_leave,
    approve_leave_request,
    monthly_summary,
    normalize_emp_id,
    reject_leave_request,
)

router = APIRouter(tags=["Attendance & Leaves"])


@router.get(
    "/attendance/{employee_id}/summary",
    response_model=MonthlySummaryResponse,
    summary="Get monthly attendance summary for an employee",
)
def get_monthly_summary(
    employee_id: str,
    month: str = Query(..., description="Target month in YYYY-MM format"),
    db: Session = Depends(get_db),
):
    try:
        return monthly_summary(employee_id=employee_id, month=month, db=db)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post(
    "/leaves",
    response_model=LeaveResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Apply for leave",
)
def apply_for_leave(
    payload: LeaveApplyRequest,
    db: Session = Depends(get_db),
):
    leave_type = payload.leave_type_code or payload.leave_type_id
    if not leave_type:
        raise HTTPException(status_code=400, detail="leave_type_code is required")

    try:
        req = apply_leave(
            employee_id=payload.employee_id,
            leave_type_code=leave_type,
            start_date=payload.start_date,
            end_date=payload.end_date,
            reason=payload.reason,
            db=db,
            leave_request_id=payload.leave_request_id,
        )
        return req
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post(
    "/leaves/{request_id}/approve",
    response_model=LeaveResponse,
    summary="Approve a leave request",
)
def approve_leave(
    request_id: str,
    db: Session = Depends(get_db),
):
    return approve_leave_request(request_id=request_id, db=db)


@router.post(
    "/leaves/{request_id}/reject",
    response_model=LeaveResponse,
    summary="Reject a leave request",
)
def reject_leave(
    request_id: str,
    db: Session = Depends(get_db),
):
    return reject_leave_request(request_id=request_id, db=db)


@router.get(
    "/leaves/{request_id}",
    response_model=LeaveResponse,
    summary="Get a leave request by ID",
)
def get_leave_request(
    request_id: str,
    db: Session = Depends(get_db),
):
    req = db.query(LeaveRequest).filter(LeaveRequest.leave_request_id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Leave request not found")
    return req


@router.get(
    "/employees/{employee_id}/leave-balance",
    response_model=LeaveBalanceResponse,
    summary="Get current leave balance for an employee",
)
def get_leave_balance(
    employee_id: str,
    leave_type_code: Optional[str] = Query(None, description="Optional leave type code (CL, SL, EL)"),
    db: Session = Depends(get_db),
):
    norm_id = normalize_emp_id(employee_id, db)
    query = db.query(LeaveBalance).filter(LeaveBalance.employee_id == norm_id)
    if leave_type_code:
        query = query.filter(LeaveBalance.leave_type_id == leave_type_code)
    bal = query.first()
    if not bal:
        raise HTTPException(status_code=404, detail="Leave balance not found")
    return bal
