from typing import Optional
from fastapi import APIRouter, Depends, Query, Body
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.services import payroll_run_service

router = APIRouter(prefix="/payroll-runs", tags=["Payroll Runs"])


class PayrollRunCreateRequest(BaseModel):
    period_start: str
    period_end: str
    pay_date: Optional[str] = None
    run_by: Optional[str] = "U-0001"


class PayrollRunApproveRequest(BaseModel):
    approved_by: Optional[str] = "U-0001"


class PayrollRunPayRequest(BaseModel):
    pay_date: Optional[str] = None


class PayrollRunReverseRequest(BaseModel):
    reason: Optional[str] = "Correction / Reversal"
    created_by: Optional[str] = "U-0001"


@router.get("")
def list_payroll_runs(
    status: Optional[str] = Query(None, description="Filter by status (e.g. DRAFT, PROCESSED, APPROVED, PAID)"),
    skip: int = Query(0, ge=0, description="Pagination offset"),
    limit: int = Query(100, ge=1, le=1000, description="Pagination page size"),
    db: Session = Depends(get_db),
):
    """List all payroll runs with summary financials."""
    runs = payroll_run_service.get_all_payroll_runs(db=db, status=status)
    return runs[skip : skip + limit]


@router.get("/reconciliation/check-2")
def check2_reconciliation(db: Session = Depends(get_db)):
    """Run Check 2 reconciliation across all historical and active payroll runs."""
    return payroll_run_service.get_check2_reconciliation(db=db)


@router.get("/{run_id}")
def get_payroll_run(run_id: str, db: Session = Depends(get_db)):
    """Get detailed financial summary of a payroll run."""
    return payroll_run_service.get_payroll_run_by_id(db=db, run_id=run_id)


@router.get("/{run_id}/items")
def get_payroll_run_items(
    run_id: str,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Get paginated payroll items for a specific payroll run."""
    return payroll_run_service.get_payroll_run_items(db=db, run_id=run_id, limit=limit, offset=offset)


@router.post("", status_code=201)
def create_payroll_run_draft(
    payload: PayrollRunCreateRequest,
    db: Session = Depends(get_db),
):
    """Create a new DRAFT payroll run with an idempotency key."""
    return payroll_run_service.create_payroll_run_draft(
        db=db,
        period_start=payload.period_start,
        period_end=payload.period_end,
        pay_date=payload.pay_date,
        run_by=payload.run_by or "U-0001",
    )


@router.post("/{run_id}/process")
def process_payroll_run(
    run_id: str,
    db: Session = Depends(get_db),
):
    """Process employee calculations and aggregate totals for a payroll run."""
    return payroll_run_service.process_payroll_run(db=db, run_id=run_id)


@router.post("/{run_id}/approve")
def approve_payroll_run(
    run_id: str,
    payload: Optional[PayrollRunApproveRequest] = Body(None),
    db: Session = Depends(get_db),
):
    """Approve a processed payroll run and post the accrual entry to the general ledger.

    Protected by idempotency: repeating the approval request returns the existing
    posted journal entry without duplicate rows.
    """
    approved_by = payload.approved_by if payload and payload.approved_by else "U-0001"
    return payroll_run_service.approve_and_post_payroll_run(
        db=db, run_id=run_id, approved_by=approved_by
    )


@router.post("/{run_id}/pay")
def pay_payroll_run(
    run_id: str,
    payload: Optional[PayrollRunPayRequest] = Body(None),
    db: Session = Depends(get_db),
):
    """Mark an approved payroll run as paid."""
    pay_date = payload.pay_date if payload else None
    return payroll_run_service.pay_payroll_run(db=db, run_id=run_id, pay_date=pay_date)


@router.post("/{run_id}/reverse")
def reverse_payroll_run(
    run_id: str,
    payload: Optional[PayrollRunReverseRequest] = Body(None),
    db: Session = Depends(get_db),
):
    """Reverse an approved or paid payroll run and post a reversing journal entry."""
    reason = payload.reason if payload and payload.reason else "Correction / Reversal"
    created_by = payload.created_by if payload and payload.created_by else "U-0001"
    return payroll_run_service.reverse_payroll_run(
        db=db, run_id=run_id, reason=reason, created_by=created_by
    )

