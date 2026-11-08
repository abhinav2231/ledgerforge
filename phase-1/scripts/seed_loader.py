import os
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import pandas as pd
from app.database import SessionLocal, Base, engine
from app.models import (
    Department,
    Role,
    Employee,
    EmployeeAssignment,
    SalaryStructure,
)


def find_csv_dir() -> Path:
    """Locate data/csv or 03_Data/csv folder in project root or parent directory."""
    env_dir = os.getenv("CSV_DATA_DIR")
    if env_dir and Path(env_dir).exists():
        return Path(env_dir)

    base = Path(__file__).resolve().parent.parent
    candidates = [
        base / "data" / "csv",
        base / "data",
        base.parent / "data" / "csv",
        base.parent / "data",
        base / "03_Data" / "csv",
        base.parent / "03_Data" / "csv",
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError(
        "Could not find data folder. Place 'data/csv' or '03_Data/csv' in the project root."
    )


def clean_str(val):
    if pd.isna(val):
        return None
    s = str(val).strip()
    return s if s else None


def clean_int(val, default=None):
    if pd.isna(val) or str(val).strip() == "":
        return default
    return int(float(val))


def clean_float(val):
    if pd.isna(val) or str(val).strip() == "":
        return None
    return float(val)


def clean_date(val):
    if pd.isna(val) or not str(val).strip():
        return None
    s = str(val).strip().split(" ")[0]
    return datetime.strptime(s, "%Y-%m-%d").date()


def load_table_departments(csv_dir: Path) -> int:
    df = pd.read_csv(csv_dir / "departments.csv")
    db = SessionLocal()
    try:
        for _, row in df.iterrows():
            dept = Department(
                department_id=clean_str(row["department_id"]),
                department_name=clean_str(row["department_name"]),
                cost_center=clean_str(row.get("cost_center")),
                description=clean_str(row.get("description")),
            )
            db.merge(dept)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_roles(csv_dir: Path) -> int:
    df = pd.read_csv(csv_dir / "roles.csv")
    db = SessionLocal()
    try:
        for _, row in df.iterrows():
            role = Role(
                role_id=clean_str(row["role_id"]),
                department_id=clean_str(row["department_id"]),
                role_title=clean_str(row["role_title"]),
                level=clean_int(row.get("level")),
                grade=clean_str(row.get("grade")),
                band_min_annual=clean_float(row.get("band_min_annual")),
                band_mid_annual=clean_float(row.get("band_mid_annual")),
                band_max_annual=clean_float(row.get("band_max_annual")),
                overtime_eligible=clean_str(row.get("overtime_eligible")) or "N",
                band_year=clean_int(row.get("band_year")),
            )
            db.merge(role)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_employees(csv_dir: Path) -> int:
    df = pd.read_csv(csv_dir / "employees.csv")
    db = SessionLocal()
    try:
        manager_map = {}
        for _, row in df.iterrows():
            emp_id = clean_str(row["employee_id"])
            mgr_id = clean_str(row.get("manager_id"))
            if mgr_id:
                manager_map[emp_id] = mgr_id

            emp = Employee(
                employee_id=emp_id,
                first_name=clean_str(row["first_name"]),
                last_name=clean_str(row["last_name"]),
                full_name=clean_str(row["full_name"]),
                work_email=clean_str(row["work_email"]),
                gender=clean_str(row.get("gender")),
                date_of_birth=clean_date(row.get("date_of_birth")),
                hire_date=clean_date(row["hire_date"]),
                exit_date=clean_date(row.get("exit_date")),
                employment_status=clean_str(row["employment_status"]),
                employment_type=clean_str(row["employment_type"]),
                department_id=clean_str(row["department_id"]),
                role_id=clean_str(row["role_id"]),
                manager_id=None,
                work_location=clean_str(row.get("work_location")),
                work_mode=clean_str(row.get("work_mode")),
                highest_education=clean_str(row.get("highest_education")),
                prior_experience_years=clean_float(row.get("prior_experience_years")),
                career_gap_months=clean_int(row.get("career_gap_months"), default=0),
                commute_distance_km=clean_float(row.get("commute_distance_km")),
                pf_applicable=clean_str(row.get("pf_applicable")) or "Y",
                esi_applicable=clean_str(row.get("esi_applicable")) or "N",
                notice_period_days=clean_int(row.get("notice_period_days"), default=30),
                resignation_date=clean_date(row.get("resignation_date")),
                exit_type=clean_str(row.get("exit_type")),
                exit_reason=clean_str(row.get("exit_reason")),
                created_at=clean_str(row.get("created_at")),
            )
            db.merge(emp)

        db.flush()

        for emp_id, mgr_id in manager_map.items():
            db.query(Employee).filter(Employee.employee_id == emp_id).update(
                {"manager_id": mgr_id}
            )

        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_assignments(csv_dir: Path) -> int:
    df = pd.read_csv(csv_dir / "employee_assignments.csv")
    db = SessionLocal()
    try:
        for _, row in df.iterrows():
            assign = EmployeeAssignment(
                assignment_id=clean_str(row["assignment_id"]),
                employee_id=clean_str(row["employee_id"]),
                effective_from=clean_date(row["effective_from"]),
                effective_to=clean_date(row.get("effective_to")),
                department_id=clean_str(row["department_id"]),
                role_id=clean_str(row["role_id"]),
                job_level=clean_int(row.get("job_level")),
                manager_id=clean_str(row.get("manager_id")),
                change_reason=clean_str(row.get("change_reason")),
            )
            db.merge(assign)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_salaries(csv_dir: Path) -> int:
    # Automatically supports salary_structures.csv or salaries.csv if present in 03_Data/csv
    candidates = ["salary_structures.csv", "employee_salaries.csv", "salaries.csv"]
    csv_path = next((csv_dir / name for name in candidates if (csv_dir / name).exists()), None)
    if not csv_path:
        return 0

    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        # Check if table is already seeded for idempotency & performance
        existing_count = db.query(SalaryStructure).count()
        if existing_count >= len(df):
            return existing_count

        for idx, row in df.iterrows():
            sal_id = (
                clean_str(row.get("salary_id"))
                or clean_str(row.get("structure_id"))
                or f"SAL_{idx + 1:05d}"
            )
            monthly_amount = clean_float(row.get("monthly_amount")) or 0.0
            annual_ctc = (
                clean_float(row.get("annual_ctc"))
                or clean_float(row.get("base_annual"))
                or clean_float(row.get("ctc_annual"))
                or round(monthly_amount * 12, 2)
            )
            basic = clean_float(row.get("basic_monthly")) or round(annual_ctc / 12 * 0.40, 2)
            hra = clean_float(row.get("hra_monthly")) or round(basic * 0.50, 2)
            special = clean_float(row.get("special_allowance_monthly")) or round(
                (annual_ctc / 12) - basic - hra, 2
            )

            sal = SalaryStructure(
                salary_id=sal_id,
                employee_id=clean_str(row["employee_id"]),
                effective_from=clean_date(row["effective_from"]),
                effective_to=clean_date(row.get("effective_to")),
                annual_ctc=annual_ctc,
                basic_monthly=basic,
                hra_monthly=hra,
                da_monthly=clean_float(row.get("da_monthly")) or 0.0,
                special_allowance_monthly=special,
                lta_monthly=clean_float(row.get("lta_monthly")) or 0.0,
                pf_employer_monthly=clean_float(row.get("pf_employer_monthly")) or 0.0,
                esi_employer_monthly=clean_float(row.get("esi_employer_monthly")) or 0.0,
                gratuity_monthly=clean_float(row.get("gratuity_monthly")) or 0.0,
                revision_reason=clean_str(row.get("revision_reason"))
                or clean_str(row.get("change_reason")),
            )
            db.merge(sal)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def print_verification_table(csv_counts: dict):
    db = SessionLocal()
    try:
        tables = ["departments", "roles", "employees", "employee_assignments"]
        if "salary_structures" in csv_counts:
            tables.append("salary_structures")

        db_counts = {
            "departments": db.query(Department).count(),
            "roles": db.query(Role).count(),
            "employees": db.query(Employee).count(),
            "employee_assignments": db.query(EmployeeAssignment).count(),
        }
        if "salary_structures" in csv_counts:
            db_counts["salary_structures"] = db.query(SalaryStructure).count()

        print("\n" + "=" * 62)
        print(f"{'Table Name':<24} | {'CSV Rows':>10} | {'DB Rows':>10} | {'Status':<8}")
        print("-" * 62)
        for table in tables:
            c_cnt = csv_counts[table]
            d_cnt = db_counts[table]
            status = "MATCH" if c_cnt == d_cnt else "MISMATCH"
            print(f"{table:<24} | {c_cnt:>10} | {d_cnt:>10} | {status:<8}")
        print("=" * 62 + "\n")
    finally:
        db.close()


def run_seed_loader():
    Base.metadata.create_all(bind=engine)
    csv_dir = find_csv_dir()
    print(f"Loading company data from: {csv_dir}")
    print("Loading order: departments -> roles -> employees -> employee_assignments -> salary_structures")

    csv_counts = {
        "departments": load_table_departments(csv_dir),
        "roles": load_table_roles(csv_dir),
        "employees": load_table_employees(csv_dir),
        "employee_assignments": load_table_assignments(csv_dir),
    }

    candidates = ["salary_structures.csv", "employee_salaries.csv", "salaries.csv"]
    if any((csv_dir / name).exists() for name in candidates):
        csv_counts["salary_structures"] = load_table_salaries(csv_dir)

    print_verification_table(csv_counts)


if __name__ == "__main__":
    run_seed_loader()

