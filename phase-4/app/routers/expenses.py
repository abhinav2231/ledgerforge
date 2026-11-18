"""FastAPI router for vendors, expense bills, approvals, payments, and spend reports."""

from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Expense, Vendor
from app.services.expense_service import (
    approve_expense_bill,
    ensure_expenses_seeded,
    get_spend_report_and_reconciliation,
    pay_expense_bill,
    serialize_expense,
    submit_expense_bill,
)

router = APIRouter(tags=["Vendors & Expenses"])


class ExpenseSubmitPayload(BaseModel):
    vendor_id: str
    bill_reference: str
    expense_date: date
    amount_excl_gst: float
    gst_rate_percent: float = 18.0
    category_account: Optional[int] = None
    department_id: Optional[str] = "D09"
    description: Optional[str] = None
    due_date: Optional[date] = None
    submitted_by: str = "U-0001"


class ExpenseApprovePayload(BaseModel):
    approved_by: str


class ExpensePayPayload(BaseModel):
    paid_date: Optional[date] = None
    payment_mode: str = "NEFT"
    paid_by: str = "U-0002"


@router.get("/vendors")
def list_vendors(db: Session = Depends(get_db)):
    ensure_expenses_seeded(db)
    vendors = db.query(Vendor).order_by(Vendor.vendor_id).all()
    return [
        {
            "vendor_id": v.vendor_id,
            "vendor_name": v.vendor_name,
            "primary_expense_account": v.primary_expense_account,
            "payment_terms_days": v.payment_terms_days,
            "city": v.city,
            "gst_registration": v.gst_registration,
            "is_active": v.is_active,
        }
        for v in vendors
    ]


@router.get("/expenses")
def list_expenses(
    status: Optional[str] = Query(None),
    vendor_id: Optional[str] = Query(None),
    skip: int = Query(0, ge=0, description="Pagination offset"),
    limit: int = Query(100, ge=1, le=1000, description="Pagination page size"),
    db: Session = Depends(get_db),
):
    ensure_expenses_seeded(db)
    q = db.query(Expense)
    if status:
        q = q.filter(Expense.status == status.strip().upper())
    if vendor_id:
        q = q.filter(Expense.vendor_id == vendor_id.strip())
    rows = q.order_by(Expense.expense_id).offset(skip).limit(limit).all()
    return [serialize_expense(r) for r in rows]


@router.post("/expenses", status_code=201)
def create_expense(payload: ExpenseSubmitPayload, db: Session = Depends(get_db)):
    return submit_expense_bill(
        db=db,
        vendor_id=payload.vendor_id,
        bill_reference=payload.bill_reference,
        expense_date=payload.expense_date,
        amount_excl_gst=payload.amount_excl_gst,
        gst_rate_percent=payload.gst_rate_percent,
        category_account=payload.category_account,
        department_id=payload.department_id,
        description=payload.description,
        due_date=payload.due_date,
        submitted_by=payload.submitted_by,
    )


@router.post("/expenses/{expense_id}/approve")
def approve_expense(expense_id: str, payload: ExpenseApprovePayload, db: Session = Depends(get_db)):
    return approve_expense_bill(db=db, expense_id=expense_id, approved_by=payload.approved_by)


@router.post("/expenses/{expense_id}/pay")
def pay_expense(expense_id: str, payload: ExpensePayPayload, db: Session = Depends(get_db)):
    return pay_expense_bill(
        db=db,
        expense_id=expense_id,
        paid_date=payload.paid_date,
        payment_mode=payload.payment_mode,
        paid_by=payload.paid_by,
    )


@router.get("/expenses/spend-report")
def get_monthly_and_vendor_spend_report(db: Session = Depends(get_db)):
    return get_spend_report_and_reconciliation(db=db)

