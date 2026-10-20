"""Seed loader script to populate LedgerForge database with company organization data.

Supports loading from '03_Data/csv' (departments, roles, employees, employee_assignments)
with fallback to default seed data if CSVs are not present.
"""

import csv
import os
from datetime import datetime
from pathlib import Path
from decimal import Decimal
from typing import Optional, List, Dict, Any

from app.database import SessionLocal, engine
from app.models import Department, Role, Employee, EmployeeAssignment
from scripts.seed_example import INITIAL_DEPARTMENTS


def parse_date(val: Optional[str]):
    if not val or not val.strip():
        return None
    try:
        return datetime.strptime(val.strip(), "%Y-%m-%d").date()
    except Exception:
        return None


def parse_int(val: Optional[str]):
    if not val or not val.strip():
        return None
    try:
        return int(val.strip())
    except Exception:
        return None


def parse_decimal(val: Optional[str]):
    if not val or not val.strip():
        return None
    try:
        return Decimal(val.strip())
    except Exception:
        return None


def parse_str(val: Optional[str]):
    if val is None:
        return None
    s = val.strip()
    return s if s != "" else None


def find_csv_dir() -> Optional[Path]:
    candidates = [
        Path("03_Data/csv"),
        Path("../03_Data/csv"),
        Path("../../03_Data/csv"),
        Path("../Aura KIT/03_Data/csv"),
        Path(os.environ.get("CSV_DATA_DIR", "")),
    ]
    for p in candidates:
        if p and p.exists() and (p / "departments.csv").exists():
            return p.resolve()
    return None


def load_departments(db, csv_path: Path):
    with open(csv_path / "departments.csv", mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            dept = Department(
                department_id=row["department_id"].strip(),
                department_name=row["department_name"].strip(),
                cost_center=parse_str(row.get("cost_center")),
                description=parse_str(row.get("description")),
            )
            db.merge(dept)
    db.commit()


def load_roles(db, csv_path: Path):
    with open(csv_path / "roles.csv", mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            role = Role(
                role_id=row["role_id"].strip(),
                department_id=row["department_id"].strip(),
                role_title=row["role_title"].strip(),
                level=parse_int(row.get("level")),
                grade=parse_str(row.get("grade")),
                band_min_annual=parse_decimal(row.get("band_min_annual")),
                band_mid_annual=parse_decimal(row.get("band_mid_annual")),
                band_max_annual=parse_decimal(row.get("band_max_annual")),
                overtime_eligible=parse_str(row.get("overtime_eligible")),
                band_year=parse_int(row.get("band_year")),
            )
            db.merge(role)
    db.commit()


def load_employees(db, csv_path: Path):
    with open(csv_path / "employees.csv", mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        # First pass: insert employees without manager_id to satisfy self-referential FK
        rows = list(reader)
        for row in rows:
            emp = Employee(
                employee_id=row["employee_id"].strip(),
                first_name=row["first_name"].strip(),
                last_name=row["last_name"].strip(),
                full_name=row["full_name"].strip(),
                work_email=row["work_email"].strip(),
                gender=parse_str(row.get("gender")),
                date_of_birth=parse_date(row.get("date_of_birth")),
                hire_date=parse_date(row["hire_date"]),
                exit_date=parse_date(row.get("exit_date")),
                employment_status=row["employment_status"].strip(),
                employment_type=row["employment_type"].strip(),
                department_id=row["department_id"].strip(),
                role_id=row["role_id"].strip(),
                manager_id=None,  # Set on second pass
                work_location=parse_str(row.get("work_location")),
                work_mode=parse_str(row.get("work_mode")),
                highest_education=parse_str(row.get("highest_education")),
                prior_experience_years=parse_decimal(row.get("prior_experience_years")),
                career_gap_months=parse_int(row.get("career_gap_months")),
                commute_distance_km=parse_decimal(row.get("commute_distance_km")),
                pf_applicable=parse_str(row.get("pf_applicable")),
                esi_applicable=parse_str(row.get("esi_applicable")),
                notice_period_days=parse_int(row.get("notice_period_days")),
                resignation_date=parse_date(row.get("resignation_date")),
                exit_type=parse_str(row.get("exit_type")),
                exit_reason=parse_str(row.get("exit_reason")),
                created_at=parse_str(row.get("created_at")),
            )
            db.merge(emp)
        db.commit()

        # Second pass: update manager_id
        for row in rows:
            mgr_id = parse_str(row.get("manager_id"))
            if mgr_id:
                emp = db.query(Employee).filter_by(employee_id=row["employee_id"].strip()).first()
                if emp:
                    emp.manager_id = mgr_id
        db.commit()


def load_employee_assignments(db, csv_path: Path):
    with open(csv_path / "employee_assignments.csv", mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            assignment = EmployeeAssignment(
                assignment_id=row["assignment_id"].strip(),
                employee_id=row["employee_id"].strip(),
                effective_from=parse_date(row["effective_from"]),
                effective_to=parse_date(row.get("effective_to")),
                department_id=row["department_id"].strip(),
                role_id=row["role_id"].strip(),
                job_level=parse_int(row.get("job_level")),
                manager_id=parse_str(row.get("manager_id")),
                change_reason=parse_str(row.get("change_reason")),
            )
            db.merge(assignment)
    db.commit()


def seed():
    csv_dir = find_csv_dir()
    db = SessionLocal()
    try:
        if csv_dir and (csv_dir / "departments.csv").exists():
            print(f"Loading data from CSV directory: {csv_dir}")
            print("Clearing existing records...")
            db.query(EmployeeAssignment).delete()
            db.query(Employee).delete()
            db.query(Role).delete()
            db.query(Department).delete()
            db.commit()

            print("Loading departments...")
            load_departments(db, csv_dir)
            print("Loading roles...")
            load_roles(db, csv_dir)
            print("Loading employees...")
            load_employees(db, csv_dir)
            print("Loading employee assignments...")
            load_employee_assignments(db, csv_dir)

            dept_count = db.query(Department).count()
            role_count = db.query(Role).count()
            emp_count = db.query(Employee).count()
            assign_count = db.query(EmployeeAssignment).count()
            print(
                f"Successfully seeded database: {dept_count} departments, {role_count} roles, "
                f"{emp_count} employees, {assign_count} assignments."
            )
        else:
            print("CSV directory not found, loading default departments...")
            db.query(EmployeeAssignment).delete()
            db.query(Employee).delete()
            db.query(Role).delete()
            db.query(Department).delete()
            for dept in INITIAL_DEPARTMENTS:
                db.add(Department(**dept))
            db.commit()
            print("Successfully seeded 11 default departments.")
    except Exception as e:
        db.rollback()
        print(f"Error seeding database: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
