from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Department, Employee, Role
from app.schemas import (
    EmployeeCreate,
    EmployeeResponse,
    EmployeeUpdate,
    PaginatedEmployeeResponse,
    TeamResponse,
)

router = APIRouter(prefix="/employees", tags=["Employees"])


@router.get("")
@router.get("/", include_in_schema=False)
def list_employees(
    search: Optional[str] = Query(
        None, description="Search by name, employee_id, or work_email"
    ),
    department_id: Optional[str] = Query(None, description="Filter by department_id"),
    employment_status: Optional[str] = Query(
        None, description="Filter by employment_status (e.g., Active, Exited)"
    ),
    limit: int = Query(50, ge=1, le=200, description="Page size"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    skip: Optional[int] = Query(None, ge=0, description="Pagination skip offset"),
    db: Session = Depends(get_db),
):
    actual_offset = skip if skip is not None else offset
    query = db.query(Employee)

    if department_id:
        query = query.filter(Employee.department_id == department_id)

    if employment_status:
        query = query.filter(Employee.employment_status == employment_status)

    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Employee.full_name.ilike(pattern),
                Employee.first_name.ilike(pattern),
                Employee.last_name.ilike(pattern),
                Employee.work_email.ilike(pattern),
                Employee.employee_id.ilike(pattern),
            )
        )

    total = query.count()
    items = query.order_by(Employee.employee_id).offset(actual_offset).limit(limit).all()

    if skip is not None:
        return [
            {
                "employee_id": e.employee_id,
                "first_name": e.first_name,
                "last_name": e.last_name,
                "work_email": e.work_email,
                "department_id": e.department_id,
                "employment_status": e.employment_status,
            }
            for e in items
        ]

    return {
        "total": total,
        "limit": limit,
        "offset": actual_offset,
        "items": items,
        "has_more": (actual_offset + limit) < total,
    }


@router.get("/{employee_id}", response_model=EmployeeResponse)
def get_employee(employee_id: str, db: Session = Depends(get_db)):
    emp = db.query(Employee).filter(Employee.employee_id == employee_id).first()
    if not emp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Employee '{employee_id}' not found",
        )
    return emp


@router.post("", response_model=EmployeeResponse, status_code=status.HTTP_201_CREATED)
@router.post(
    "/",
    response_model=EmployeeResponse,
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def create_employee(payload: EmployeeCreate, db: Session = Depends(get_db)):
    existing = (
        db.query(Employee)
        .filter(
            or_(
                Employee.employee_id == payload.employee_id,
                Employee.work_email == payload.work_email,
            )
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Employee with this ID or work_email already exists",
        )

    if (
        not db.query(Department)
        .filter(Department.department_id == payload.department_id)
        .first()
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Department '{payload.department_id}' not found",
        )

    if not db.query(Role).filter(Role.role_id == payload.role_id).first():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Role '{payload.role_id}' not found",
        )

    if payload.manager_id:
        if (
            not db.query(Employee)
            .filter(Employee.employee_id == payload.manager_id)
            .first()
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Manager '{payload.manager_id}' not found",
            )

    new_emp = Employee(**payload.model_dump())
    db.add(new_emp)
    db.commit()
    db.refresh(new_emp)
    return new_emp


@router.patch("/{employee_id}", response_model=EmployeeResponse)
def update_employee(
    employee_id: str, payload: EmployeeUpdate, db: Session = Depends(get_db)
):
    emp = db.query(Employee).filter(Employee.employee_id == employee_id).first()
    if not emp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Employee '{employee_id}' not found",
        )

    updates = payload.model_dump(exclude_unset=True)

    if "department_id" in updates and updates["department_id"]:
        if (
            not db.query(Department)
            .filter(Department.department_id == updates["department_id"])
            .first()
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Department '{updates['department_id']}' not found",
            )

    if "role_id" in updates and updates["role_id"]:
        if not db.query(Role).filter(Role.role_id == updates["role_id"]).first():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Role '{updates['role_id']}' not found",
            )

    for field, value in updates.items():
        setattr(emp, field, value)

    db.commit()
    db.refresh(emp)
    return emp


@router.delete("/{employee_id}", response_model=EmployeeResponse)
def soft_delete_employee(
    employee_id: str,
    exit_date: Optional[date] = Query(
        None, description="Exit date (defaults to today if omitted)"
    ),
    exit_reason: Optional[str] = Query(
        "Soft deleted via API", description="Reason for exit"
    ),
    db: Session = Depends(get_db),
):
    """Soft-delete: sets exit_date and marks status 'Exited' without deleting history."""
    emp = db.query(Employee).filter(Employee.employee_id == employee_id).first()
    if not emp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Employee '{employee_id}' not found",
        )

    emp.exit_date = exit_date or date.today()
    emp.employment_status = "Exited"
    emp.exit_type = emp.exit_type or "Voluntary"
    emp.exit_reason = exit_reason

    db.commit()
    db.refresh(emp)
    return emp


@router.get("/{employee_id}/team", response_model=TeamResponse)
def get_employee_team(employee_id: str, db: Session = Depends(get_db)):
    manager = db.query(Employee).filter(Employee.employee_id == employee_id).first()
    if not manager:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Employee '{employee_id}' not found",
        )

    direct_reports = (
        db.query(Employee)
        .filter(Employee.manager_id == employee_id)
        .order_by(Employee.employee_id)
        .all()
    )

    return {
        "manager": manager,
        "direct_reports_count": len(direct_reports),
        "direct_reports": direct_reports,
    }
