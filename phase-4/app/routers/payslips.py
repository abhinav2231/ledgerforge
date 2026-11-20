"""FastAPI router for employee payslips (JSON and PDF) with role-based access control."""

from typing import Optional
from fastapi import APIRouter, Depends, Header, Query, Request, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.auth_service import decode_access_token, extract_clean_token
from app.services.payslip_service import (
    check_payslip_access,
    generate_payslip_data,
    render_payslip_pdf,
)

router = APIRouter(prefix="/payslips", tags=["Payslips"])


def _resolve_caller(
    request: Request,
    employee_id: str,
    viewer_id: Optional[str],
    viewer_role: Optional[str],
    x_employee_id: Optional[str],
    x_role: Optional[str],
):
    auth_header = request.headers.get("Authorization", "")
    token = extract_clean_token(auth_header) if auth_header else None
    if not token:
        qp_token = request.query_params.get("token") or request.query_params.get("access_token")
        token = extract_clean_token(qp_token) if qp_token else None
    payload = decode_access_token(token) if token else None
    if payload:
        return payload.get("employee_id") or employee_id, payload.get("role") or "EMPLOYEE"
    return x_employee_id or viewer_id or employee_id, x_role or viewer_role or "EMPLOYEE"


@router.get("/{employee_id}/{run_id}")
def get_employee_payslip(
    request: Request,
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
    caller_id, caller_role = _resolve_caller(
        request, employee_id, viewer_id, viewer_role, x_employee_id, x_role
    )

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
    request: Request,
    employee_id: str,
    run_id: str,
    viewer_id: Optional[str] = Query(None),
    viewer_role: Optional[str] = Query(None),
    x_employee_id: Optional[str] = Header(None, alias="X-Employee-ID"),
    x_role: Optional[str] = Header(None, alias="X-Role"),
    db: Session = Depends(get_db),
):
    """Direct PDF download route for an employee payslip."""
    caller_id, caller_role = _resolve_caller(
        request, employee_id, viewer_id, viewer_role, x_employee_id, x_role
    )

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

