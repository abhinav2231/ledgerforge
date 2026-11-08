from datetime import date, timedelta
from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import Employee, SalaryStructure
from app.schemas import SalaryStructureCreate


def _ensure_employee_exists(db: Session, employee_id: str) -> Employee:
    emp = db.query(Employee).filter(Employee.employee_id == employee_id).first()
    if not emp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Employee '{employee_id}' not found",
        )
    return emp


def get_employee_salary_history(db: Session, employee_id: str) -> list[SalaryStructure]:
    _ensure_employee_exists(db, employee_id)
    return (
        db.query(SalaryStructure)
        .filter(SalaryStructure.employee_id == employee_id)
        .order_by(SalaryStructure.effective_from.asc())
        .all()
    )


def get_salary_as_of_date(
    db: Session, employee_id: str, target_date: date
) -> SalaryStructure:
    _ensure_employee_exists(db, employee_id)

    record = (
        db.query(SalaryStructure)
        .filter(
            SalaryStructure.employee_id == employee_id,
            SalaryStructure.effective_from <= target_date,
            or_(
                SalaryStructure.effective_to.is_(None),
                SalaryStructure.effective_to >= target_date,
            ),
        )
        .order_by(SalaryStructure.effective_from.desc())
        .first()
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No active salary structure found for '{employee_id}' on {target_date}",
        )
    return record


def create_salary_revision(
    db: Session, payload: SalaryStructureCreate
) -> SalaryStructure:
    _ensure_employee_exists(db, payload.employee_id)

    if payload.effective_to and payload.effective_to < payload.effective_from:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="effective_to cannot be earlier than effective_from",
        )

    existing = (
        db.query(SalaryStructure)
        .filter(SalaryStructure.salary_id == payload.salary_id)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Salary structure '{payload.salary_id}' already exists",
        )

    current_open = (
        db.query(SalaryStructure)
        .filter(
            SalaryStructure.employee_id == payload.employee_id,
            SalaryStructure.effective_to.is_(None),
            SalaryStructure.effective_from < payload.effective_from,
        )
        .first()
    )
    if current_open:
        current_open.effective_to = payload.effective_from - timedelta(days=1)

    revision = SalaryStructure(**payload.model_dump())
    db.add(revision)
    db.commit()
    db.refresh(revision)
    return revision
