import os
import sys
from datetime import datetime
from pathlib import Path

# Add project root to sys.path so the script can be run directly from terminal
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
    Holiday,
    LeaveType,
    LeaveBalance,
    LeaveRequest,
    Attendance,
    ChartOfAccount,
    JournalEntry,
    JournalLine,
    Client,
    Invoice,
    InvoiceItem,
    InvoicePayment,
    Vendor,
    Expense,
    PayrollRun,
    PayrollItem,
    User,
    TaxSlab,
    TaxParameter,
    StatutoryRate,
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


def clear_attendance_and_leave_tables():
    """Clear tables in proper foreign key order (children before parents)."""
    db = SessionLocal()
    try:
        db.query(Attendance).delete()
        db.query(LeaveRequest).delete()
        db.query(LeaveBalance).delete()
        db.query(LeaveType).delete()
        db.query(Holiday).delete()
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def clear_day6_tables():
    """Backward compatibility alias for clear_attendance_and_leave_tables."""
    clear_attendance_and_leave_tables()


def load_table_holidays(csv_dir: Path) -> int:
    csv_path = csv_dir / "holidays.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        db.query(Holiday).delete()
        records = []
        for _, row in df.iterrows():
            records.append(
                Holiday(
                    holiday_date=clean_date(row["holiday_date"]),
                    holiday_name=clean_str(row["holiday_name"]),
                    holiday_type=clean_str(row.get("holiday_type")),
                    weekday=clean_str(row.get("weekday")),
                    falls_on_weekend=clean_str(row.get("falls_on_weekend")) or "N",
                    calendar_note=clean_str(row.get("calendar_note")),
                )
            )
        db.bulk_save_objects(records)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_leave_types(csv_dir: Path) -> int:
    csv_path = csv_dir / "leave_types.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        db.query(LeaveType).delete()
        records = []
        for _, row in df.iterrows():
            records.append(
                LeaveType(
                    leave_type_code=clean_str(row["leave_type_code"]),
                    leave_type_name=clean_str(row["leave_type_name"]),
                    pay_type=clean_str(row.get("pay_type")) or "Paid",
                    annual_quota_days=clean_int(row.get("annual_quota_days"), default=0),
                    prorated_for_joiners=clean_str(row.get("prorated_for_joiners")) or "Y",
                    carry_forward_allowed=clean_str(row.get("carry_forward_allowed")) or "N",
                    max_carry_forward_days=clean_int(row.get("max_carry_forward_days"), default=0),
                    policy_note=clean_str(row.get("policy_note")),
                )
            )
        db.bulk_save_objects(records)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_leave_balances(csv_dir: Path) -> int:
    csv_path = csv_dir / "leave_balances.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        db.query(LeaveBalance).delete()
        records = []
        for _, row in df.iterrows():
            cl_ent = clean_float(row.get("cl_entitlement")) or 0.0
            cl_u = clean_float(row.get("cl_used")) or 0.0
            cl_b = clean_float(row.get("cl_balance")) or 0.0
            sl_ent = clean_float(row.get("sl_entitlement")) or 0.0
            sl_u = clean_float(row.get("sl_used")) or 0.0
            sl_b = clean_float(row.get("sl_balance")) or 0.0
            el_u = clean_float(row.get("el_used_fy")) or 0.0
            el_b = clean_float(row.get("el_balance")) or 0.0
            pending = clean_float(row.get("pending_days")) or 0.0

            total_alloc = cl_ent + sl_ent + el_b + el_u
            total_used = cl_u + sl_u + el_u
            total_rem = cl_b + sl_b + el_b

            records.append(
                LeaveBalance(
                    employee_id=clean_str(row["employee_id"]),
                    as_of_date=clean_date(row.get("as_of_date")),
                    financial_year=clean_str(row.get("financial_year")),
                    allocated=total_alloc,
                    used=total_used,
                    remaining=total_rem,
                    cl_entitlement=cl_ent,
                    cl_used=cl_u,
                    cl_balance=cl_b,
                    sl_entitlement=sl_ent,
                    sl_used=sl_u,
                    sl_balance=sl_b,
                    el_used_fy=el_u,
                    el_balance=el_b,
                    pending_days=pending,
                )
            )
        db.bulk_save_objects(records)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_leave_requests(csv_dir: Path) -> int:
    csv_path = csv_dir / "leave_requests.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        db.query(LeaveRequest).delete()
        records = []
        for _, row in df.iterrows():
            records.append(
                LeaveRequest(
                    leave_request_id=clean_str(row["leave_request_id"]),
                    employee_id=clean_str(row["employee_id"]),
                    leave_type_code=clean_str(row["leave_type_code"]),
                    start_date=clean_date(row["start_date"]),
                    end_date=clean_date(row["end_date"]),
                    days=clean_float(row.get("days")) or 0.0,
                    reason=clean_str(row.get("reason")),
                    status=clean_str(row.get("status")) or "APPLIED",
                    applied_on=clean_date(row.get("applied_on")),
                    approver_id=clean_str(row.get("approver_id")),
                    decided_on=clean_date(row.get("decided_on")),
                )
            )
        db.bulk_save_objects(records)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_attendance(csv_dir: Path) -> int:
    csv_path = csv_dir / "attendance.csv"
    if not csv_path.exists():
        return 0
    db = SessionLocal()
    total_loaded = 0
    try:
        db.query(Attendance).delete()
        db.commit()
        for chunk in pd.read_csv(csv_path, chunksize=10000):
            chunk["overtime_hours"] = chunk["overtime_hours"].fillna(0)
            chunk["attendance_date"] = pd.to_datetime(chunk["attendance_date"]).dt.date
            chunk = chunk.where(pd.notnull(chunk), None)
            records = chunk.to_dict(orient="records")
            db.execute(Attendance.__table__.insert(), records)
            total_loaded += len(records)
        db.commit()
        return total_loaded
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_chart_of_accounts(csv_dir: Path) -> int:
    csv_path = csv_dir / "chart_of_accounts.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        db.query(JournalLine).delete()
        db.query(JournalEntry).delete()
        db.query(ChartOfAccount).delete()
        db.commit()
        records = [
            ChartOfAccount(
                account_code=clean_int(row["account_code"]),
                account_name=clean_str(row["account_name"]),
                account_type=clean_str(row["account_type"]),
                normal_balance=clean_str(row["normal_balance"]),
                parent_code=clean_int(row.get("parent_code")),
                is_group=clean_str(row.get("is_group")) or "N",
                statement=clean_str(row.get("statement")),
                is_active=clean_str(row.get("is_active")) or "Y",
            )
            for _, row in df.iterrows()
        ]
        db.bulk_save_objects(records)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_journal_entries(csv_dir: Path) -> int:
    csv_path = csv_dir / "journal_entries.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        db.query(JournalEntry).delete()
        records = [
            JournalEntry(
                entry_id=clean_str(row["entry_id"]),
                entry_date=clean_date(row["entry_date"]),
                posting_period=clean_str(row["posting_period"]),
                financial_year=clean_str(row["financial_year"]),
                description=clean_str(row["description"]),
                source_type=clean_str(row["source_type"]),
                source_id=clean_str(row.get("source_id")),
                status=clean_str(row.get("status")) or "POSTED",
                total_debit=clean_float(row["total_debit"]) or 0.0,
                total_credit=clean_float(row["total_credit"]) or 0.0,
                reversal_of_source_id=clean_str(row.get("reversal_of_source_id")),
                created_by=clean_str(row.get("created_by")),
                created_at=clean_str(row.get("created_at")),
            )
            for _, row in df.iterrows()
        ]
        db.bulk_save_objects(records)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_journal_lines(csv_dir: Path) -> int:
    csv_path = csv_dir / "journal_lines.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        db.query(JournalLine).delete()
        records = [
            JournalLine(
                line_id=clean_str(row["line_id"]),
                entry_id=clean_str(row["entry_id"]),
                line_no=clean_int(row["line_no"]),
                account_code=clean_int(row["account_code"]),
                debit=clean_float(row.get("debit")) or 0.0,
                credit=clean_float(row.get("credit")) or 0.0,
                cost_center_department_id=clean_str(row.get("cost_center_department_id")),
                line_description=clean_str(row.get("line_description")),
            )
            for _, row in df.iterrows()
        ]
        db.bulk_save_objects(records)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_clients(csv_dir: Path) -> int:
    csv_path = csv_dir / "clients.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        db.query(InvoicePayment).delete()
        db.query(InvoiceItem).delete()
        db.query(Invoice).delete()
        db.query(Client).delete()
        db.commit()
        records = [
            Client(
                client_id=clean_str(row["client_id"]),
                client_name=clean_str(row["client_name"]),
                industry=clean_str(row.get("industry")),
                city=clean_str(row.get("city")),
                state_or_region=clean_str(row.get("state_or_region")),
                country=clean_str(row.get("country")) or "India",
                client_type=clean_str(row.get("client_type")),
                gst_registration=clean_str(row.get("gst_registration")),
                payment_terms_days=clean_int(row.get("payment_terms_days"), default=30),
                payment_behaviour=clean_str(row.get("payment_behaviour")),
                primary_service_line=clean_int(row.get("primary_service_line")),
                contact_email=clean_str(row.get("contact_email")),
                onboarded_on=clean_date(row.get("onboarded_on")),
                is_active=clean_str(row.get("is_active")) or "Y",
            )
            for _, row in df.iterrows()
        ]
        db.bulk_save_objects(records)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_invoices(csv_dir: Path) -> int:
    csv_path = csv_dir / "invoices.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        db.query(Invoice).delete()
        records = [
            Invoice(
                invoice_id=clean_str(row["invoice_id"]),
                invoice_number=clean_str(row["invoice_number"]),
                client_id=clean_str(row["client_id"]),
                invoice_date=clean_date(row["invoice_date"]),
                due_date=clean_date(row["due_date"]),
                service_line_account=clean_int(row.get("service_line_account"), default=4001),
                currency=clean_str(row.get("currency")) or "INR",
                subtotal=clean_float(row["subtotal"]) or 0.0,
                gst_rate_percent=clean_float(row.get("gst_rate_percent")) or 18.0,
                gst_amount=clean_float(row["gst_amount"]) or 0.0,
                total_amount=clean_float(row["total_amount"]) or 0.0,
                amount_paid=clean_float(row.get("amount_paid")) or 0.0,
                balance_due=clean_float(row["balance_due"]) or 0.0,
                status=clean_str(row["status"]) or "DRAFT",
                last_payment_date=clean_date(row.get("last_payment_date")),
                po_number=clean_str(row.get("po_number")),
                carried_in_from_prior_period=clean_str(row.get("carried_in_from_prior_period")) or "N",
                created_by=clean_str(row.get("created_by")),
                created_at=clean_str(row.get("created_at")),
                ledger_entry_id=clean_str(row.get("ledger_entry_id")),
            )
            for _, row in df.iterrows()
        ]
        db.bulk_save_objects(records)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_invoice_items(csv_dir: Path) -> int:
    csv_path = csv_dir / "invoice_items.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        db.query(InvoiceItem).delete()
        records = [
            InvoiceItem(
                invoice_item_id=clean_str(row["invoice_item_id"]),
                invoice_id=clean_str(row["invoice_id"]),
                line_no=clean_int(row["line_no"], default=1),
                description=clean_str(row["description"]) or "",
                quantity=clean_float(row.get("quantity")) or 1.0,
                unit_price=clean_float(row.get("unit_price")) or 0.0,
                amount=clean_float(row["amount"]) or 0.0,
                revenue_account=clean_int(row.get("revenue_account"), default=4001),
            )
            for _, row in df.iterrows()
        ]
        db.bulk_save_objects(records)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_invoice_payments(csv_dir: Path) -> int:
    csv_path = csv_dir / "invoice_payments.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        db.query(InvoicePayment).delete()
        records = [
            InvoicePayment(
                payment_id=clean_str(row["payment_id"]),
                invoice_id=clean_str(row["invoice_id"]),
                payment_date=clean_date(row["payment_date"]),
                amount=clean_float(row["amount"]) or 0.0,
                payment_mode=clean_str(row.get("payment_mode")) or "NEFT",
                reference_no=clean_str(row.get("reference_no")),
                received_by=clean_str(row.get("received_by")),
                ledger_entry_id=clean_str(row.get("ledger_entry_id")),
            )
            for _, row in df.iterrows()
        ]
        db.bulk_save_objects(records)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_vendors(csv_dir: Path) -> int:
    csv_path = csv_dir / "vendors.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        db.query(Expense).delete()
        db.query(Vendor).delete()
        db.commit()
        records = [
            Vendor(
                vendor_id=clean_str(row["vendor_id"]),
                vendor_name=clean_str(row["vendor_name"]),
                primary_expense_account=clean_int(row.get("primary_expense_account"), default=5101),
                payment_terms_days=clean_int(row.get("payment_terms_days"), default=30),
                city=clean_str(row.get("city")),
                gst_registration=clean_str(row.get("gst_registration")),
                is_active=clean_str(row.get("is_active")) or "Y",
            )
            for _, row in df.iterrows()
        ]
        db.bulk_save_objects(records)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_expenses(csv_dir: Path) -> int:
    csv_path = csv_dir / "expenses.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        db.query(Expense).delete()
        records = [
            Expense(
                expense_id=clean_str(row["expense_id"]),
                expense_date=clean_date(row["expense_date"]),
                category_account=clean_int(row["category_account"], default=5101),
                vendor_id=clean_str(row["vendor_id"]),
                bill_reference=clean_str(row["bill_reference"]) or "",
                description=clean_str(row.get("description")),
                department_id=clean_str(row.get("department_id")),
                amount_excl_gst=clean_float(row["amount_excl_gst"]) or 0.0,
                gst_rate_percent=clean_float(row.get("gst_rate_percent")) or 0.0,
                gst_amount=clean_float(row.get("gst_amount")) or 0.0,
                total_amount=clean_float(row["total_amount"]) or 0.0,
                due_date=clean_date(row.get("due_date")),
                paid_date=clean_date(row.get("paid_date")),
                status=clean_str(row["status"]) or "SUBMITTED",
                payment_mode=clean_str(row.get("payment_mode")),
                submitted_by=clean_str(row.get("submitted_by")) or "U-0001",
                approved_by=clean_str(row.get("approved_by")),
                ledger_entry_id=clean_str(row.get("ledger_entry_id")),
                payment_ledger_entry_id=clean_str(row.get("payment_ledger_entry_id")),
            )
            for _, row in df.iterrows()
        ]
        db.bulk_save_objects(records)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_payroll_runs(csv_dir: Path) -> int:
    csv_path = csv_dir / "payroll_runs.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        db.query(PayrollItem).delete()
        db.query(PayrollRun).delete()
        db.commit()
        records = [
            PayrollRun(
                run_id=clean_str(row["run_id"]),
                period_start=clean_date(row["period_start"]),
                period_end=clean_date(row["period_end"]),
                pay_date=clean_date(row["pay_date"]),
                employees_paid=clean_int(row.get("employees_paid"), default=0),
                total_gross=clean_float(row.get("total_gross")) or 0.0,
                total_deductions=clean_float(row.get("total_deductions")) or 0.0,
                total_net=clean_float(row.get("total_net")) or 0.0,
                total_employer_contributions=clean_float(row.get("total_employer_contributions")) or 0.0,
                total_employer_cost=clean_float(row.get("total_employer_cost")) or 0.0,
                status=clean_str(row.get("status")) or "DRAFT",
                run_by=clean_str(row.get("run_by")),
                approved_by=clean_str(row.get("approved_by")),
                created_at=clean_str(row.get("created_at")),
                approved_at=clean_str(row.get("approved_at")),
                idempotency_key=clean_str(row.get("idempotency_key")),
                journal_entry_id=clean_str(row.get("journal_entry_id")),
                calculation_version=clean_str(row.get("calculation_version")) or "payroll-engine-1.0",
            )
            for _, row in df.iterrows()
        ]
        db.bulk_save_objects(records)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_payroll_items(csv_dir: Path) -> int:
    csv_path = csv_dir / "payroll_items.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        db.query(PayrollItem).delete()
        records = [
            PayrollItem(
                payroll_item_id=clean_str(row["payroll_item_id"]),
                run_id=clean_str(row["run_id"]),
                employee_id=clean_str(row["employee_id"]),
                period_start=clean_date(row["period_start"]),
                period_end=clean_date(row["period_end"]),
                department_id=clean_str(row.get("department_id")),
                role_id=clean_str(row.get("role_id")),
                calendar_days=clean_int(row.get("calendar_days"), default=30),
                days_employed=clean_int(row.get("days_employed"), default=30),
                lop_days=clean_float(row.get("lop_days")) or 0.0,
                payable_days=clean_float(row.get("payable_days")) or 0.0,
                monthly_fixed_gross=clean_float(row.get("monthly_fixed_gross")) or 0.0,
                basic=clean_float(row.get("basic")) or 0.0,
                hra=clean_float(row.get("hra")) or 0.0,
                conveyance=clean_float(row.get("conveyance")) or 0.0,
                medical=clean_float(row.get("medical")) or 0.0,
                special_allowance=clean_float(row.get("special_allowance")) or 0.0,
                earned_fixed_pay=clean_float(row.get("earned_fixed_pay")) or 0.0,
                overtime_hours_paid=clean_float(row.get("overtime_hours_paid")) or 0.0,
                overtime_pay=clean_float(row.get("overtime_pay")) or 0.0,
                variable_pay=clean_float(row.get("variable_pay")) or 0.0,
                variable_pay_type=clean_str(row.get("variable_pay_type")),
                gross_pay=clean_float(row.get("gross_pay")) or 0.0,
                pf_employee=clean_float(row.get("pf_employee")) or 0.0,
                esi_employee=clean_float(row.get("esi_employee")) or 0.0,
                professional_tax=clean_float(row.get("professional_tax")) or 0.0,
                tds=clean_float(row.get("tds")) or 0.0,
                other_deductions=clean_float(row.get("other_deductions")) or 0.0,
                total_deductions=clean_float(row.get("total_deductions")) or 0.0,
                net_pay=clean_float(row.get("net_pay")) or 0.0,
                pf_employer=clean_float(row.get("pf_employer")) or 0.0,
                esi_employer=clean_float(row.get("esi_employer")) or 0.0,
                employer_cost=clean_float(row.get("employer_cost")) or 0.0,
                calculation_note=clean_str(row.get("calculation_note")),
            )
            for _, row in df.iterrows()
        ]
        chunk_size = 2000
        for i in range(0, len(records), chunk_size):
            db.bulk_save_objects(records[i : i + chunk_size])
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_users(csv_dir: Path) -> int:
    csv_path = csv_dir / "users.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    from app.services.auth_service import hash_password

    # Generate one strong bcrypt hash for the default demo password ("Pass@123")
    default_demo_hash = hash_password("Pass@123")

    db = SessionLocal()
    try:
        db.query(User).delete()
        db.commit()
        records = [
            User(
                user_id=clean_str(row["user_id"]),
                employee_id=clean_str(row.get("employee_id")),
                username=clean_str(row["username"]),
                password_hash=default_demo_hash,
                role=clean_str(row.get("role")) or "EMPLOYEE",
                is_active=clean_str(row.get("is_active")) or "Y",
                mfa_enabled=clean_str(row.get("mfa_enabled")) or "N",
                last_login_at=clean_str(row.get("last_login_at")),
                created_at=clean_str(row.get("created_at")),
                password_policy_note=clean_str(row.get("password_policy_note")),
            )
            for _, row in df.iterrows()
        ]
        db.bulk_save_objects(records)
        db.commit()
        return len(df)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_tax_slabs(csv_dir: Path) -> int:
    csv_path = csv_dir / "tax_slabs.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        db.query(TaxSlab).delete()
        db.commit()
        records = []
        for idx, row in df.iterrows():
            sid = clean_str(row.get("slab_id")) or f"SLAB-{idx + 1:03d}"
            fy = clean_str(row.get("financial_year")) or "FY2025-26"
            regime = clean_str(row.get("regime")) or "NEW"
            order = clean_int(row.get("slab_order"), default=idx + 1)
            inc_from = clean_float(row.get("income_from") if "income_from" in row else row.get("min_income")) or 0.0
            raw_to = row.get("income_to") if "income_to" in row else row.get("max_income")
            inc_to = clean_float(raw_to)
            rate = clean_float(row.get("rate_percent") if "rate_percent" in row else row.get("tax_rate_percent")) or 0.0
            records.append(
                TaxSlab(
                    slab_id=sid,
                    financial_year=fy,
                    regime=regime,
                    slab_order=order,
                    income_from=inc_from,
                    income_to=inc_to,
                    rate_percent=rate,
                    effective_from=clean_str(row.get("effective_from")),
                    effective_to=clean_str(row.get("effective_to")),
                    notes=clean_str(row.get("notes") if "notes" in row else row.get("note")),
                )
            )
        db.bulk_save_objects(records)
        db.commit()
        return len(records)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_tax_parameters(csv_dir: Path) -> int:
    csv_path = csv_dir / "tax_parameters.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        db.query(TaxParameter).delete()
        db.commit()
        records = []
        for idx, row in df.iterrows():
            pid = clean_str(row.get("param_id") if "param_id" in row else row.get("parameter_id")) or f"TP-{idx + 1:03d}"
            fy = clean_str(row.get("financial_year")) or "FY2025-26"
            regime = clean_str(row.get("regime")) or "NEW"
            pname = clean_str(row.get("parameter_name") if "parameter_name" in row else (row.get("param_name") if "param_name" in row else row.get("parameter"))) or f"param_{idx}"
            pval = clean_float(row.get("parameter_value") if "parameter_value" in row else row.get("value")) or 0.0
            records.append(
                TaxParameter(
                    param_id=pid,
                    financial_year=fy,
                    regime=regime,
                    parameter_name=pname,
                    parameter_value=pval,
                    unit=clean_str(row.get("unit")),
                    notes=clean_str(row.get("notes") if "notes" in row else row.get("note")),
                )
            )
        db.bulk_save_objects(records)
        db.commit()
        return len(records)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_table_statutory_rates(csv_dir: Path) -> int:
    csv_path = csv_dir / "statutory_rates.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    db = SessionLocal()
    try:
        db.query(StatutoryRate).delete()
        db.commit()
        records = []
        for idx, row in df.iterrows():
            rid = clean_str(row.get("rate_id")) or f"SR-{idx + 1:03d}"
            code = clean_str(row.get("component_code") if "component_code" in row else (row.get("code") if "code" in row else row.get("parameter"))) or f"COMP-{idx}"
            records.append(
                StatutoryRate(
                    rate_id=rid,
                    component_code=code,
                    description=clean_str(row.get("description") if "description" in row else row.get("note")),
                    employee_rate_percent=clean_float(row.get("employee_rate_percent")) or 0.0,
                    employer_rate_percent=clean_float(row.get("employer_rate_percent")) or 0.0,
                    wage_ceiling_monthly=clean_float(row.get("wage_ceiling_monthly")),
                    fixed_monthly_amount=clean_float(row.get("fixed_monthly_amount")),
                    effective_from=clean_str(row.get("effective_from")),
                    effective_to=clean_str(row.get("effective_to")),
                    notes=clean_str(row.get("notes") if "notes" in row else row.get("note")),
                )
            )
        db.bulk_save_objects(records)
        db.commit()
        return len(records)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def print_verification_table(csv_counts: dict):
    db = SessionLocal()
    try:
        tables = [
            "departments",
            "roles",
            "employees",
            "employee_assignments",
            "salary_structures",
            "holidays",
            "leave_types",
            "leave_balances",
            "leave_requests",
            "attendance",
            "chart_of_accounts",
            "journal_entries",
            "journal_lines",
            "clients",
            "invoices",
            "invoice_items",
            "invoice_payments",
            "vendors",
            "expenses",
            "payroll_runs",
            "payroll_items",
            "users",
            "tax_slabs",
            "tax_parameters",
            "statutory_rates",
        ]

        db_counts = {
            "departments": db.query(Department).count(),
            "roles": db.query(Role).count(),
            "employees": db.query(Employee).count(),
            "employee_assignments": db.query(EmployeeAssignment).count(),
            "salary_structures": db.query(SalaryStructure).count(),
            "holidays": db.query(Holiday).count(),
            "leave_types": db.query(LeaveType).count(),
            "leave_balances": db.query(LeaveBalance).count(),
            "leave_requests": db.query(LeaveRequest).count(),
            "attendance": db.query(Attendance).count(),
            "chart_of_accounts": db.query(ChartOfAccount).count(),
            "journal_entries": db.query(JournalEntry).count(),
            "journal_lines": db.query(JournalLine).count(),
            "clients": db.query(Client).count(),
            "invoices": db.query(Invoice).count(),
            "invoice_items": db.query(InvoiceItem).count(),
            "invoice_payments": db.query(InvoicePayment).count(),
            "vendors": db.query(Vendor).count(),
            "expenses": db.query(Expense).count(),
            "payroll_runs": db.query(PayrollRun).count(),
            "payroll_items": db.query(PayrollItem).count(),
            "users": db.query(User).count(),
            "tax_slabs": db.query(TaxSlab).count(),
            "tax_parameters": db.query(TaxParameter).count(),
            "statutory_rates": db.query(StatutoryRate).count(),
        }

        print("\n" + "=" * 62)
        print(f"{'Table Name':<24} | {'CSV Rows':>10} | {'DB Rows':>10} | {'Status':<8}")
        print("-" * 62)
        for table in tables:
            if table in csv_counts:
                c_cnt = csv_counts[table]
                d_cnt = db_counts.get(table, 0)
                status = "MATCH" if c_cnt == d_cnt else "MISMATCH"
                print(f"{table:<24} | {c_cnt:>10} | {d_cnt:>10} | {status:<8}")
        print("=" * 62 + "\n")
    finally:
        db.close()


def run_seed_loader():
    Base.metadata.create_all(bind=engine)
    csv_dir = find_csv_dir()
    print(f"Loading company data from: {csv_dir}")
    print("Clearing child tables before reloading...")
    clear_attendance_and_leave_tables()

    print("Loading order:")
    print("1. departments -> roles -> employees -> employee_assignments -> salary_structures")
    print("2. holidays -> leave_types")
    print("3. leave_balances -> leave_requests")
    print("4. attendance (chunked 10,000 rows)")
    print("5. chart_of_accounts -> journal_entries -> journal_lines")
    print("6. clients -> invoices -> invoice_items -> invoice_payments")
    print("7. vendors -> expenses")
    print("8. payroll_runs -> payroll_items")
    print("9. users")
    print("10. tax_slabs -> tax_parameters -> statutory_rates")

    csv_counts = {
        "departments": load_table_departments(csv_dir),
        "roles": load_table_roles(csv_dir),
        "employees": load_table_employees(csv_dir),
        "employee_assignments": load_table_assignments(csv_dir),
    }

    candidates = ["salary_structures.csv", "employee_salaries.csv", "salaries.csv"]
    if any((csv_dir / name).exists() for name in candidates):
        csv_counts["salary_structures"] = load_table_salaries(csv_dir)

    csv_counts["holidays"] = load_table_holidays(csv_dir)
    csv_counts["leave_types"] = load_table_leave_types(csv_dir)
    csv_counts["leave_balances"] = load_table_leave_balances(csv_dir)
    csv_counts["leave_requests"] = load_table_leave_requests(csv_dir)
    csv_counts["attendance"] = load_table_attendance(csv_dir)
    csv_counts["chart_of_accounts"] = load_table_chart_of_accounts(csv_dir)
    csv_counts["journal_entries"] = load_table_journal_entries(csv_dir)
    csv_counts["journal_lines"] = load_table_journal_lines(csv_dir)
    csv_counts["clients"] = load_table_clients(csv_dir)
    csv_counts["invoices"] = load_table_invoices(csv_dir)
    csv_counts["invoice_items"] = load_table_invoice_items(csv_dir)
    csv_counts["invoice_payments"] = load_table_invoice_payments(csv_dir)
    csv_counts["vendors"] = load_table_vendors(csv_dir)
    csv_counts["expenses"] = load_table_expenses(csv_dir)
    csv_counts["payroll_runs"] = load_table_payroll_runs(csv_dir)
    csv_counts["payroll_items"] = load_table_payroll_items(csv_dir)
    csv_counts["users"] = load_table_users(csv_dir)
    csv_counts["tax_slabs"] = load_table_tax_slabs(csv_dir)
    csv_counts["tax_parameters"] = load_table_tax_parameters(csv_dir)
    csv_counts["statutory_rates"] = load_table_statutory_rates(csv_dir)

    print_verification_table(csv_counts)


if __name__ == "__main__":
    run_seed_loader()

