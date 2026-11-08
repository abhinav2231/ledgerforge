"""FastAPI router for Configurable Tax Slabs (Admin-only) and Statutory PF, ESI, TDS Reports."""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.services.auth_service import require_role
from app.services.tax_statutory_service import (
    generate_statutory_report,
    list_tax_configuration,
    rerun_employee_month_with_db_tax_rules,
    update_tax_slab_rate,
)

router = APIRouter(tags=["Configurable Tax & Statutory Reports"])


class TaxSlabUpdatePayload(BaseModel):
    rate_percent: float
    income_from: Optional[float] = None
    income_to: Optional[float] = None


@router.get("/tax-config")
def get_tax_configuration(
    financial_year: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """List configurable tax slabs, tax parameters, and statutory rates from database tables."""
    return list_tax_configuration(db=db, financial_year=financial_year)


@router.patch("/tax-config/slabs/{slab_id}")
def modify_tax_slab(
    slab_id: str,
    payload: TaxSlabUpdatePayload,
    current_admin: User = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    """Admin-only endpoint to change a tax slab rate."""
    res = update_tax_slab_rate(
        db=db,
        slab_id=slab_id,
        new_rate_percent=payload.rate_percent,
        income_from=payload.income_from,
        income_to=payload.income_to,
    )
    res["updated_by"] = current_admin.user_id
    return res


@router.get("/tax-config/rerun/{employee_id}/{run_id}")
def rerun_employee_tax_calculation(
    employee_id: str,
    run_id: str,
    db: Session = Depends(get_db),
):
    """Rerun an employee's monthly tax calculation dynamically from current database tax slabs."""
    return rerun_employee_month_with_db_tax_rules(db=db, employee_id=employee_id, run_id=run_id)


@router.get("/reports/statutory/{report_type}")
def get_monthly_statutory_report(
    report_type: str,
    run_id: str = Query("PR-2025-04"),
    db: Session = Depends(get_db),
):
    """Generate monthly PF, ESI, or TDS statutory report and verify against payroll sums."""
    return generate_statutory_report(db=db, report_type=report_type, run_id=run_id)

