"""Export live database tables to CSV and run official verify_ledgerforge.py checks (LF-17)."""

from pathlib import Path
import subprocess
import sys
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.database import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.services.expense_service import ensure_expenses_seeded
from app.services.invoice_service import ensure_invoices_seeded
from app.services.ledger_service import ensure_ledger_seeded
from app.services.payroll_run_service import ensure_payroll_runs_seeded
from app.services.tax_statutory_service import ensure_tax_config_seeded


TABLES_TO_EXPORT = [
    "departments",
    "employees",
    "salary_structures",
    "employee_assignments",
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


def export_all_tables_and_verify(export_dir_name: str = "my_export") -> str:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_ledger_seeded(db)
        ensure_invoices_seeded(db)
        ensure_expenses_seeded(db)
        ensure_payroll_runs_seeded(db)
        ensure_tax_config_seeded(db)
    finally:
        db.close()

    export_dir = ROOT_DIR / export_dir_name
    export_dir.mkdir(parents=True, exist_ok=True)

    exported_counts = {}
    for tbl in TABLES_TO_EXPORT:
        try:
            df = pd.read_sql_table(tbl, engine)
            df.to_csv(export_dir / f"{tbl}.csv", index=False)
            exported_counts[tbl] = len(df)
        except Exception:
            pass

    validator = ROOT_DIR / "04_Validation_Vault" / "verify_ledgerforge.py"
    if not validator.exists():
        validator = ROOT_DIR.parent / "04_Validation_Vault" / "verify_ledgerforge.py"

    proc = subprocess.run(
        [sys.executable, str(validator), "checks", "--data", str(export_dir)],
        capture_output=True,
        text=True,
    )
    output = (
        "==========================================================================================\n"
        "DAY 17 LIVE DATA EXPORT & OFFICIAL VALIDATOR CHECKS (verify_ledgerforge.py checks)\n"
        "==========================================================================================\n"
        f"Exported {len(exported_counts)} tables to '{export_dir_name}/' "
        f"(employees={exported_counts.get('employees', 0)}, payroll_items={exported_counts.get('payroll_items', 0)}, "
        f"journal_entries={exported_counts.get('journal_entries', 0)}, invoices={exported_counts.get('invoices', 0)}, "
        f"expenses={exported_counts.get('expenses', 0)})\n"
        "------------------------------------------------------------------------------------------\n"
        + proc.stdout
        + proc.stderr
        + "==========================================================================================\n"
    )
    print(output)
    docs_dir = ROOT_DIR / "docs"
    docs_dir.mkdir(exist_ok=True)
    (docs_dir / "day17_live_checks_output.txt").write_text(output, encoding="utf-8")
    return output


if __name__ == "__main__":
    export_all_tables_and_verify()
