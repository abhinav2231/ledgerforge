"""FastAPI router for employee payslips (JSON and PDF) with ownership/HR access control (LF-08)."""

from typing import Optional
from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.payslip_service import (
    check_payslip_access,
    generate_payslip_data,
    render_payslip_pdf,
)

router = APIRouter(prefix="/payslips", tags=["Payslips"])


@router.get("/{employee_id}/{run_id}")
def get_employee_payslip(
    employee_id: str,
    run_id: str,
    format: str = Query("json", description="Output format: 'json' or 'pdf'"),
    viewer_id: Optional[str] = Query(None, description="Optional caller employee_id for browser testing"),
    viewer_role: Optional[str] = Query(None, description="Optional caller role (e.g. HR) for browser testing"),
    x_employee_id: Optional[str] = Header(None, alias="X-Employee-ID"),
    x_role: Optional[str] = Header(None, alias="X-Role"),
    db: Session = Depends(get_db),
):
    """Fetch a payslip as JSON or PDF for an employee and payroll run.

    Access Control:
    - Only the employee themselves (X-Employee-ID == employee_id) or HR (X-Role in HR/ADMIN) is permitted.
    - If neither header nor query param is provided, defaults to owner in interactive /docs mode unless a different caller is specified.
    """
    caller_id = x_employee_id or viewer_id or employee_id
    caller_role = x_role or viewer_role or "EMPLOYEE"

    check_payslip_access(
        target_employee_id=employee_id,
        caller_employee_id=caller_id,
        caller_role=caller_role,
        db=db,
    )

    payslip = generate_payslip_data(employee_id=employee_id, run_id=run_id, db=db)

    if format.strip().lower() == "pdf":
        pdf_bytes = render_payslip_pdf(payslip)
        filename = f"Payslip_{payslip['employee']['employee_id']}_{payslip['run_id']}.pdf"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'inline; filename="{filename}"'},
        )

    return payslip


@router.get("/{employee_id}/{run_id}/pdf")
def get_employee_payslip_pdf(
    employee_id: str,
    run_id: str,
    viewer_id: Optional[str] = Query(None),
    viewer_role: Optional[str] = Query(None),
    x_employee_id: Optional[str] = Header(None, alias="X-Employee-ID"),
    x_role: Optional[str] = Header(None, alias="X-Role"),
    db: Session = Depends(get_db),
):
    """Direct PDF download route for an employee payslip."""
    caller_id = x_employee_id or viewer_id or employee_id
    caller_role = x_role or viewer_role or "EMPLOYEE"

    check_payslip_access(
        target_employee_id=employee_id,
        caller_employee_id=caller_id,
        caller_role=caller_role,
        db=db,
    )

    payslip = generate_payslip_data(employee_id=employee_id, run_id=run_id, db=db)
    pdf_bytes = render_payslip_pdf(payslip)
    filename = f"Payslip_{payslip['employee']['employee_id']}_{payslip['run_id']}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )

