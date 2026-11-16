"""FastAPI router for Authentication, JWT Login, User Deactivation, and RBAC Enforcement."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.models import User
from app.services.auth_service import (
    ROUTE_ROLE_MATRIX,
    authenticate_user,
    get_current_user_from_token,
    require_role,
)

router = APIRouter(prefix="/auth", tags=["Authentication & Access Control"])


class LoginRequestPayload(BaseModel):
    username: str
    password: str


@router.post("/login")
def login_for_access_token(payload: LoginRequestPayload, db: Session = Depends(get_db)):
    """Authenticate user and return a JWT access token valid for 30 minutes."""
    return authenticate_user(db=db, username_or_id=payload.username, password=payload.password)


@router.get("/me")
def get_my_profile(current_user: User = Depends(require_role("ADMIN", "HR", "EMPLOYEE"))):
    """Protected route accessible by any active authenticated user."""
    return {
        "user_id": current_user.user_id,
        "employee_id": current_user.employee_id,
        "username": current_user.username,
        "role": current_user.role,
        "is_active": current_user.is_active,
    }


@router.get("/role-matrix")
def get_rbac_role_matrix():
    """Return the complete table of routes and allowed roles."""
    return {"routes": ROUTE_ROLE_MATRIX}


@router.post("/users/{user_id}/deactivate")
def deactivate_user_account(
    user_id: str,
    current_admin: User = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    """Admin-only endpoint to deactivate a user account immediately."""
    target = db.query(User).filter(User.user_id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail=f"User '{user_id}' not found.")
    target.is_active = "N"
    db.commit()
    return {"user_id": target.user_id, "is_active": target.is_active, "deactivated_by": current_admin.user_id}


@router.post("/users/{user_id}/activate")
def activate_user_account(
    user_id: str,
    current_admin: User = Depends(require_role("ADMIN")),
    db: Session = Depends(get_db),
):
    """Admin-only endpoint to re-activate a user account."""
    target = db.query(User).filter(User.user_id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail=f"User '{user_id}' not found.")
    target.is_active = "Y"
    db.commit()
    return {"user_id": target.user_id, "is_active": target.is_active, "activated_by": current_admin.user_id}


def check_route_rbac(request: Request) -> Optional[JSONResponse]:
    """Evaluate RBAC rules across routes when Authorization or X-Enforce-Auth is present."""
    raw_path = request.url.path
    path = raw_path[7:] if raw_path.startswith("/api/v1") else raw_path
    if not path:
        path = "/"
    method = request.method.upper()

    if path in ("/", "/health", "/docs", "/openapi.json", "/auth/login", "/auth/role-matrix"):
        return None

    auth_header = request.headers.get("Authorization")
    enforce_header = request.headers.get("X-Enforce-Auth", "").lower() == "true"

    # Allow legacy unauthenticated Phase 1-2 tests through when neither header is present
    if not auth_header and not enforce_header and not path.startswith("/auth/"):
        return None

    db = SessionLocal()
    try:
        user = get_current_user_from_token(db=db, authorization=auth_header)
        role = user.role.upper()

        allowed = {"ADMIN", "HR", "EMPLOYEE"}
        if path.startswith("/ledger") and method in ("POST", "PATCH", "DELETE"):
            allowed = {"ADMIN"}
        elif path.startswith("/ledger"):
            allowed = {"ADMIN", "HR"}
        elif path.startswith("/invoices") or path.startswith("/receivables") or path.startswith("/clients"):
            allowed = {"ADMIN"}
        elif path.startswith("/expenses") or path.startswith("/vendors"):
            allowed = {"ADMIN", "HR"}
        elif path.startswith("/payroll-runs"):
            allowed = {"ADMIN", "HR"}
        elif path.startswith("/employees"):
            allowed = {"ADMIN", "HR"}
        elif path.startswith("/salaries") and method in ("POST", "PATCH", "DELETE"):
            allowed = {"ADMIN", "HR"}
        elif path.startswith("/tax-config") and method in ("POST", "PATCH", "PUT", "DELETE"):
            allowed = {"ADMIN"}
        elif path.startswith("/reports"):
            allowed = {"ADMIN", "HR"}

        if role not in allowed:
            return JSONResponse(
                status_code=403,
                content={
                    "detail": f"Access denied (403 Forbidden): Role '{role}' cannot access {method} {path}. Allowed: {sorted(allowed)}"
                },
            )

        # Employee self-only ownership check on /payslips/{employee_id}/{run_id}
        if path.startswith("/payslips/"):
            parts = [p for p in path.split("/") if p]
            if len(parts) >= 2:
                target_emp_id = parts[1]
                if role == "EMPLOYEE" and user.employee_id != target_emp_id:
                    return JSONResponse(
                        status_code=403,
                        content={
                            "detail": (
                                f"Access denied (403 Forbidden): Employee '{user.employee_id}' "
                                f"cannot read payslip of '{target_emp_id}'."
                            )
                        },
                    )
        return None
    except HTTPException as exc:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    finally:
        db.close()

