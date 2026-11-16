from datetime import date
from typing import List
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import SalaryStructureCreate, SalaryStructureResponse
from app.services.salary_service import (
    create_salary_revision,
    get_employee_salary_history,
    get_salary_as_of_date,
)

router = APIRouter(tags=["Salaries"])


@router.get(
    "/employees/{employee_id}/salaries",
    response_model=List[SalaryStructureResponse],
)
def list_employee_salaries(employee_id: str, db: Session = Depends(get_db)):
    return get_employee_salary_history(db, employee_id)


@router.get(
    "/employees/{employee_id}/salaries/as-of",
    response_model=SalaryStructureResponse,
)
def get_employee_salary_on_date(
    employee_id: str,
    as_of: date = Query(..., description="Target date (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
):
    return get_salary_as_of_date(db, employee_id, as_of)


@router.get(
    "/salaries/{employee_id}",
    response_model=SalaryStructureResponse,
    summary="Get current salary structure for an employee",
)
def get_current_salary(employee_id: str, db: Session = Depends(get_db)):
    from fastapi import HTTPException
    from app.models import Employee, SalaryStructure

    emp = db.query(Employee).filter(Employee.employee_id == employee_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail=f"Employee '{employee_id}' not found.")
    sal = (
        db.query(SalaryStructure)
        .filter(SalaryStructure.employee_id == employee_id)
        .order_by(SalaryStructure.effective_from.desc())
        .first()
    )
    if not sal:
        raise HTTPException(status_code=404, detail=f"Salary structure not found for '{employee_id}'.")
    return sal


@router.post(
    "/salaries",
    response_model=SalaryStructureResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_salary_revision(
    payload: SalaryStructureCreate, db: Session = Depends(get_db)
):
    return create_salary_revision(db, payload)
