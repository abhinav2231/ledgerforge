"""FastAPI router for employee payslips (JSON and PDF) with role-based access control."""

from typing import Literal, Optional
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
) -> tuple[str, str]:
    """Use explicit headers/query params first, then JWT Bearer token, then owner default."""
    if x_employee_id or viewer_id or x_role or viewer_role:
        return (x_employee_id or viewer_id or employee_id), (x_role or viewer_role or "EMPLOYEE")

    auth_header = request.headers.get("Authorization", "").strip()
    token = extract_clean_token(auth_header) if auth_header else None
    payload = decode_access_token(token) if token else None
    if payload:
        return (
            payload.get("employee_id") or employee_id,
            payload.get("role") or "EMPLOYEE",
        )

    return employee_id, "EMPLOYEE"


def _build_pdf_response(payslip: dict) -> Response:
    """Render payslip PDF as a downloadable attachment so Swagger UI saves a real .pdf file."""
    pdf_bytes = render_payslip_pdf(payslip)
    filename = f"Payslip_{payslip['employee']['employee_id']}_{payslip['run_id']}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(
    "/{employee_id}/{run_id}",
    responses={
        200: {
            "description": "Payslip data as JSON (default) or downloadable PDF when format=pdf.",
            "content": {
                "application/json": {},
                "application/pdf": {"schema": {"type": "string", "format": "binary"}},
            },
        }
    },
)
def get_employee_payslip(
    employee_id: str,
    run_id: str,
    request: Request,
    format: Literal["json", "pdf"] = Query("json", description="Output format: 'json' or 'pdf'"),
    viewer_id: Optional[str] = Query(None, description="Optional caller employee_id for browser testing"),
    viewer_role: Optional[str] = Query(None, description="Optional caller role (e.g. HR/ADMIN) for browser testing"),
    x_employee_id: Optional[str] = Header(None, alias="X-Employee-ID"),
    x_role: Optional[str] = Header(None, alias="X-Role"),
    db: Session = Depends(get_db),
):
    """Fetch a payslip as JSON or downloadable PDF for an employee and payroll run."""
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
        return _build_pdf_response(payslip)

    return payslip


@router.get(
    "/{employee_id}/{run_id}/pdf",
    responses={
        200: {
            "description": "Downloadable PDF payslip.",
            "content": {
                "application/pdf": {"schema": {"type": "string", "format": "binary"}},
            },
        }
    },
)
def get_employee_payslip_pdf(
    employee_id: str,
    run_id: str,
    request: Request,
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
    return _build_pdf_response(payslip)
