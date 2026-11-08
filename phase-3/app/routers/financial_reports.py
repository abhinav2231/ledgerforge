"""FastAPI router for Core Financial Statements: Trial Balance, Profit & Loss, and Balance Sheet."""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.financial_reports_service import (
    export_trial_balance_csv,
    format_day15_financial_statements_evidence,
    generate_balance_sheet,
    generate_profit_and_loss,
    generate_trial_balance,
)

router = APIRouter(prefix="/reports", tags=["Financial Reports"])


@router.get("/trial-balance")
def get_trial_balance(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    as_of_date: Optional[str] = Query(None),
    export_csv: bool = Query(False),
    db: Session = Depends(get_db),
):
    """Generate Trial Balance report across all active leaf accounts."""
    tb = generate_trial_balance(
        db=db,
        start_date=start_date,
        end_date=end_date,
        as_of_date=as_of_date,
    )
    if export_csv:
        csv_file = export_trial_balance_csv(
            db=db,
            filepath="my_trial_balance.csv",
            start_date=start_date,
            end_date=end_date,
            as_of_date=as_of_date,
        )
        tb["exported_csv"] = csv_file
    return tb


@router.get("/profit-and-loss")
def get_profit_and_loss(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    financial_year: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """Generate Profit & Loss (Income Statement) report."""
    return generate_profit_and_loss(
        db=db,
        start_date=start_date,
        end_date=end_date,
        financial_year=financial_year,
    )


@router.get("/balance-sheet")
def get_balance_sheet(
    as_of_date: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """Generate Balance Sheet verifying Assets = Liabilities + Equity + Current Profit."""
    return generate_balance_sheet(db=db, as_of_date=as_of_date)


@router.get("/statements-summary")
def get_financial_statements_summary(db: Session = Depends(get_db)):
    """Return the complete formatted text financial statements summary."""
    return {"summary": format_day15_financial_statements_evidence(db=db)}

