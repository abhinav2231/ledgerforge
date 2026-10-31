"""FastAPI router for general ledger operations and journal entries."""

from datetime import date
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ChartOfAccount, JournalEntry, JournalLine
from app.services.ledger_service import (
    account_balance,
    build_payroll_run_journal_lines,
    create_journal_entry,
    ensure_ledger_seeded,
    reverse_journal_entry,
    update_journal_entry,
)

router = APIRouter(prefix="/ledger", tags=["Ledger"])


class JournalLineInput(BaseModel):
    account_code: int
    debit: float = 0.0
    credit: float = 0.0
    cost_center_department_id: Optional[str] = None
    line_description: Optional[str] = None


class JournalEntryCreate(BaseModel):
    entry_date: date
    description: str
    source_type: str = "MANUAL"
    source_id: Optional[str] = None
    lines: List[JournalLineInput]


@router.get("/accounts")
def list_chart_of_accounts(db: Session = Depends(get_db)):
    ensure_ledger_seeded(db)
    accounts = db.query(ChartOfAccount).order_by(ChartOfAccount.account_code).all()
    return [
        {
            "account_code": a.account_code,
            "account_name": a.account_name,
            "account_type": a.account_type,
            "normal_balance": a.normal_balance,
            "parent_code": a.parent_code,
            "is_group": a.is_group,
            "statement": a.statement,
        }
        for a in accounts
    ]


@router.get("/accounts/{account_code}/balance")
def get_account_balance(
    account_code: int,
    as_of_date: Optional[str] = Query(None, description="YYYY-MM-DD date"),
    db: Session = Depends(get_db),
):
    return account_balance(db=db, account_code=account_code, as_of_date=as_of_date)


@router.post("/entries", status_code=201)
def post_journal_entry(payload: JournalEntryCreate, db: Session = Depends(get_db)):
    try:
        return create_journal_entry(
            db=db,
            entry_date=payload.entry_date,
            description=payload.description,
            lines=[line.model_dump() for line in payload.lines],
            source_type=payload.source_type,
            source_id=payload.source_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/entries/{entry_id}")
def patch_posted_entry_refused(entry_id: str, payload: Dict[str, Any], db: Session = Depends(get_db)):
    """Refuse edits to posted entries (immutability rule)."""
    update_journal_entry(db=db, entry_id=entry_id, **payload)


@router.post("/entries/{entry_id}/reverse", status_code=201)
def reverse_posted_entry(
    entry_id: str,
    reason: str = Query("Correction / Reversal"),
    db: Session = Depends(get_db),
):
    return reverse_journal_entry(db=db, entry_id=entry_id, reason=reason)


@router.post("/payroll-postings/{run_id}")
def generate_payroll_journal_posting(run_id: str):
    """Generate and return the double-entry journal posting for a payroll run."""
    try:
        return build_payroll_run_journal_lines(run_id=run_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

