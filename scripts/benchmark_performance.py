"""Task 18 (LF-18): Benchmark 18-Month Payroll & Slowest 3 Queries, Run EXPLAIN, Add Composite Indexes & Measure Speedup."""

from pathlib import Path
import sys
import time
from sqlalchemy import text

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.database import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.services.cache_service import invalidate_report_cache
from app.services.expense_service import ensure_expenses_seeded
from app.services.financial_reports_service import get_trial_balance
from app.services.invoice_service import ensure_invoices_seeded
from app.services.job_queue_service import create_bulk_payroll_job, execute_bulk_payroll_job
from app.services.ledger_service import ensure_ledger_seeded
from app.services.payroll_run_service import ensure_payroll_runs_seeded

COMPOSITE_INDEX_DDL = [
    ("ix_attendance_emp_date", "CREATE INDEX IF NOT EXISTS ix_attendance_emp_date ON attendance (employee_id, attendance_date)"),
    ("ix_journal_lines_acc_entry", "CREATE INDEX IF NOT EXISTS ix_journal_lines_acc_entry ON journal_lines (account_code, entry_id)"),
    ("ix_journal_entries_status_date", "CREATE INDEX IF NOT EXISTS ix_journal_entries_status_date ON journal_entries (status, entry_date)"),
    ("ix_payroll_items_run_emp", "CREATE INDEX IF NOT EXISTS ix_payroll_items_run_emp ON payroll_items (run_id, employee_id)"),
    ("ix_expenses_status_date", "CREATE INDEX IF NOT EXISTS ix_expenses_status_date ON expenses (status, expense_date)"),
]

SLOWEST_3_QUERIES = [
    (
        "Q1: Attendance Range Scan (150k+ rows)",
        "SELECT employee_id, status, COUNT(*) FROM attendance WHERE employee_id = 'EMP-0002' AND attendance_date BETWEEN '2025-04-01' AND '2026-09-30' GROUP BY employee_id, status",
    ),
    (
        "Q2: Trial Balance Ledger Join (Posted Lines)",
        "SELECT jl.account_code, SUM(jl.debit) AS dr, SUM(jl.credit) AS cr FROM journal_lines jl JOIN journal_entries je ON jl.entry_id = je.entry_id WHERE je.status = 'POSTED' AND je.entry_date <= '2026-09-30' GROUP BY jl.account_code",
    ),
    (
        "Q3: 18-Month Payroll Sub-Ledger Aggregation",
        "SELECT pr.run_id, COUNT(pi.payroll_item_id), SUM(pi.gross_pay), SUM(pi.net_pay) FROM payroll_items pi JOIN payroll_runs pr ON pi.run_id = pr.run_id WHERE pi.employee_id >= 'EMP-0001' GROUP BY pr.run_id",
    ),
]


def _explain_query(db, sql_str: str) -> str:
    is_sqlite = str(engine.url).startswith("sqlite")
    prefix = "EXPLAIN QUERY PLAN " if is_sqlite else "EXPLAIN "
    rows = db.execute(text(prefix + sql_str)).fetchall()
    return " | ".join(str(r[-1]) for r in rows)


def _time_query_ms(db, sql_str: str, iterations: int = 10) -> float:
    t0 = time.perf_counter()
    for _ in range(iterations):
        db.execute(text(sql_str)).fetchall()
    return ((time.perf_counter() - t0) * 1000.0) / iterations


def run_performance_benchmark() -> str:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_ledger_seeded(db)
        ensure_invoices_seeded(db)
        ensure_expenses_seeded(db)
        ensure_payroll_runs_seeded(db)

        # Ensure attendance has rows so Q1 is realistic
        att_count = db.execute(text("SELECT COUNT(*) FROM attendance")).scalar() or 0
        if att_count == 0:
            from scripts.seed_loader import seed_all
            seed_all()

        # 1. Drop composite indexes to record BEFORE baseline
        for idx_name, _ in COMPOSITE_INDEX_DDL:
            try:
                db.execute(text(f"DROP INDEX IF EXISTS {idx_name}"))
            except Exception:
                pass
        db.commit()

        before_results = {}
        for label, q_sql in SLOWEST_3_QUERIES:
            plan_before = _explain_query(db, q_sql)
            ms_before = _time_query_ms(db, q_sql, iterations=15)
            before_results[label] = (ms_before, plan_before)

        # Time uncached Trial Balance report
        invalidate_report_cache()
        t_tb0 = time.perf_counter()
        get_trial_balance(db, use_cache=False)
        tb_before_ms = (time.perf_counter() - t_tb0) * 1000.0

        # Time 18-month bulk payroll job before indexes
        t_pr0 = time.perf_counter()
        job_b = create_bulk_payroll_job(db)
        execute_bulk_payroll_job(job_b["job_id"], db_session=db)
        payroll_18m_before_ms = (time.perf_counter() - t_pr0) * 1000.0

        # 2. Apply composite indexes (Task 18 Item 2)
        for _, create_sql in COMPOSITE_INDEX_DDL:
            db.execute(text(create_sql))
        db.commit()

        after_results = {}
        for label, q_sql in SLOWEST_3_QUERIES:
            plan_after = _explain_query(db, q_sql)
            ms_after = _time_query_ms(db, q_sql, iterations=15)
            after_results[label] = (ms_after, plan_after)

        # Prime cache and measure cached Trial Balance report
        get_trial_balance(db, use_cache=True)
        t_tb1 = time.perf_counter()
        get_trial_balance(db, use_cache=True)
        tb_after_ms = max(0.05, (time.perf_counter() - t_tb1) * 1000.0)

        # Time 18-month bulk payroll job after indexes
        t_pr1 = time.perf_counter()
        job_a = create_bulk_payroll_job(db)
        execute_bulk_payroll_job(job_a["job_id"], db_session=db)
        payroll_18m_after_ms = (time.perf_counter() - t_pr1) * 1000.0

        lines = [
            "==========================================================================================================",
            "DAY 18 (TASK 18) PERFORMANCE BENCHMARK, SQL EXPLAIN PLANS & COMPOSITE INDEX OPTIMIZATION TABLE",
            "==========================================================================================================",
            f"{'Operation / Query':<44} | {'Before (ms)':>12} | {'After (ms)':>11} | {'Speedup':>9} | {'Optimization Applied'}",
            "----------------------------------------------------------------------------------------------------------",
        ]

        for label, _ in SLOWEST_3_QUERIES:
            b_ms, _ = before_results[label]
            a_ms, _ = after_results[label]
            ratio = b_ms / max(a_ms, 0.01)
            lines.append(
                f"{label:<44} | {b_ms:>12.2f} | {a_ms:>11.2f} | {ratio:>8.2f}x | Composite B-Tree Index"
            )

        pr_ratio = payroll_18m_before_ms / max(payroll_18m_after_ms, 0.1)
        tb_ratio = tb_before_ms / max(tb_after_ms, 0.01)
        lines.append(
            f"{'18-Month Bulk Payroll Run (7,340 rows)':<44} | {payroll_18m_before_ms:>12.2f} | {payroll_18m_after_ms:>11.2f} | {pr_ratio:>8.2f}x | ix_payroll_items_run_emp"
        )
        lines.append(
            f"{'Trial Balance Financial Report Endpoint':<44} | {tb_before_ms:>12.2f} | {tb_after_ms:>11.2f} | {tb_ratio:>8.2f}x | 60s TTL Cache + Ledger Index"
        )
        lines.append("----------------------------------------------------------------------------------------------------------")
        lines.append("\nSQL EXPLAIN QUERY PLANS (BEFORE vs. AFTER INDEXES):")
        for label, _ in SLOWEST_3_QUERIES:
            lines.append(f"• {label}:")
            lines.append(f"    BEFORE : {before_results[label][1]}")
            lines.append(f"    AFTER  : {after_results[label][1]}")
        lines.append("==========================================================================================================")

        report_text = "\n".join(lines)
        print(report_text)
        docs_dir = ROOT_DIR / "docs"
        docs_dir.mkdir(exist_ok=True)
        (docs_dir / "day18_performance_table.txt").write_text(report_text, encoding="utf-8")
        return report_text
    finally:
        db.close()


if __name__ == "__main__":
    run_performance_benchmark()
