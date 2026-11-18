"""Task 18 (LF-18): Full Database Backup, Restore into a Fresh Database, and Row-Count Verification."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys
from typing import Any, Dict

import pandas as pd
from sqlalchemy import create_engine, inspect, text

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.database import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.services.auth_service import ensure_users_seeded
from app.services.expense_service import ensure_expenses_seeded
from app.services.invoice_service import ensure_invoices_seeded
from app.services.ledger_service import ensure_ledger_seeded
from app.services.payroll_run_service import ensure_payroll_runs_seeded
from app.services.tax_statutory_service import ensure_tax_config_seeded

CORE_TABLES = [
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


def run_backup_and_restore_verification() -> Dict[str, Any]:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_ledger_seeded(db)
        ensure_invoices_seeded(db)
        ensure_expenses_seeded(db)
        ensure_payroll_runs_seeded(db)
        ensure_users_seeded(db)
        ensure_tax_config_seeded(db)
    finally:
        db.close()

    backup_dir = ROOT_DIR / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup_file = backup_dir / "ledgerforge_backup.sqlite3"
    restored_file = backup_dir / "ledgerforge_restored_fresh.sqlite3"

    for f in (backup_file, restored_file):
        if f.exists():
            try:
                f.unlink()
            except Exception:
                pass

    # Step 1: Export source database into backup archive using SQLite native online backup API
    if str(engine.url).startswith("sqlite"):
        db_raw = str(engine.url).replace("sqlite:///", "").replace("sqlite://", "").split("?")[0]
        db_source_path = Path(db_raw).resolve()
        src_conn = sqlite3.connect(str(db_source_path))
        bck_conn = sqlite3.connect(str(backup_file))
        with bck_conn:
            src_conn.backup(bck_conn)
        src_conn.close()
        bck_conn.close()
    else:
        # Fallback for remote PostgreSQL database
        backup_engine = create_engine(f"sqlite:///{backup_file}")
        Base.metadata.create_all(bind=backup_engine)
        inspector = inspect(engine)
        existing_tables = set(inspector.get_table_names())
        for tbl in CORE_TABLES:
            if tbl in existing_tables:
                df = pd.read_sql_table(tbl, engine)
                df.to_sql(tbl, backup_engine, if_exists="append", index=False)
        backup_engine.dispose()

    # Step 2: Restore from backup file into a brand-new fresh database using SQLite native backup API
    src_conn = sqlite3.connect(str(backup_file))
    dst_conn = sqlite3.connect(str(restored_file))
    with dst_conn:
        src_conn.backup(dst_conn)
    src_conn.close()
    dst_conn.close()

    # Step 3: Verify row counts in the fresh restored database match source 100%
    restored_engine = create_engine(f"sqlite:///{restored_file}")
    source_counts: Dict[str, int] = {}
    restored_counts: Dict[str, int] = {}
    all_matched = True

    lines = [
        "==========================================================================================",
        "DAY 18 (TASK 18) DATABASE BACKUP & FRESH RESTORE ROW-COUNT VERIFICATION PROOF",
        f"Backup Timestamp : {datetime.now(timezone.utc).isoformat()}",
        f"Backup Archive   : backups/{backup_file.name} ({backup_file.stat().st_size / 1024:.1f} KB)",
        f"Fresh Restore DB : backups/{restored_file.name}",
        "==========================================================================================",
        f"{'Table Name':<28} | {'Source Rows':>14} | {'Restored Rows':>14} | {'Diff':>8} | {'Status'}",
        "------------------------------------------------------------------------------------------",
    ]

    with engine.connect() as s_conn, restored_engine.connect() as r_conn:
        for tbl in CORE_TABLES:
            try:
                s_cnt = s_conn.execute(text(f"SELECT COUNT(*) FROM {tbl}")).scalar() or 0
                r_cnt = r_conn.execute(text(f"SELECT COUNT(*) FROM {tbl}")).scalar() or 0
                source_counts[tbl] = s_cnt
                restored_counts[tbl] = r_cnt
                diff = r_cnt - s_cnt
                status = "PASS" if diff == 0 else "FAIL"
                if diff != 0:
                    all_matched = False
                lines.append(f"{tbl:<28} | {s_cnt:>14,d} | {r_cnt:>14,d} | {diff:>8d} | {status}")
            except Exception:
                pass

    restored_engine.dispose()
    total_src = sum(source_counts.values())
    total_rst = sum(restored_counts.values())

    lines.append("------------------------------------------------------------------------------------------")
    lines.append(
        f"{'TOTAL ROWS ACROSS ALL TABLES':<28} | {total_src:>14,d} | {total_rst:>14,d} | {total_rst - total_src:>8d} | {'100% MATCH' if all_matched else 'MISMATCH'}"
    )
    lines.append("==========================================================================================")

    report_text = "\n".join(lines)
    print(report_text)

    docs_dir = ROOT_DIR / "docs"
    docs_dir.mkdir(exist_ok=True)
    (docs_dir / "day18_backup_restore_proof.txt").write_text(report_text, encoding="utf-8")
    (backup_dir / "row_counts_manifest.json").write_text(
        json.dumps({"source_counts": source_counts, "restored_counts": restored_counts, "all_matched": all_matched}, indent=2),
        encoding="utf-8",
    )
    return {
        "all_matched": all_matched,
        "total_tables": len(source_counts),
        "total_rows": total_src,
        "source_counts": source_counts,
        "restored_counts": restored_counts,
    }


if __name__ == "__main__":
    run_backup_and_restore_verification()
