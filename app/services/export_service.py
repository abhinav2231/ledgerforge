"""Streaming CSV/Excel Export & Incremental Delta Export Service (LF-19)."""

import csv
from datetime import date, datetime
import io
from typing import Any, Dict, Generator, Iterable, List, Optional, Tuple

from fastapi import HTTPException
from openpyxl import Workbook
from sqlalchemy.orm import Session

from app.models import (
    Employee,
    Expense,
    Invoice,
    JournalEntry,
    JournalLine,
    PayrollItem,
    PayrollRun,
)
from app.services.expense_service import ensure_expenses_seeded
from app.services.invoice_service import ensure_invoices_seeded
from app.services.ledger_service import ensure_ledger_seeded
from app.services.payroll_run_service import ensure_payroll_runs_seeded


def _parse_iso_date(val: Optional[str], field_name: str) -> Optional[date]:
    if not val:
        return None
    try:
        return date.fromisoformat(str(val).strip()[:10])
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid {field_name} '{val}'. Expected YYYY-MM-DD.",
        ) from exc


def _extract_row_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = str(value).strip()
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def _run_id_to_month_date(run_id: str) -> Optional[date]:
    """Convert PR-2025-04 -> date(2025, 4, 1) for deterministic date filtering."""
    parts = str(run_id or "").split("-")
    if len(parts) == 3 and parts[1].isdigit() and parts[2].isdigit():
        return date(int(parts[1]), int(parts[2]), 1)
    return None


def _serialize_model_rows(rows: List[Any], model_cls: Any) -> Tuple[List[str], List[Dict[str, Any]]]:
    cols = [c.name for c in model_cls.__table__.columns]
    serialized = []
    for obj in rows:
        serialized.append({c: getattr(obj, c, None) for c in cols})
    return cols, serialized


def _first_attr(obj: Any, candidates: Tuple[str, ...]) -> Any:
    for attr in candidates:
        if hasattr(obj, attr):
            v = getattr(obj, attr)
            if v is not None:
                return v
    return None


def _in_date_range(d: Optional[date], start_d: Optional[date], end_d: Optional[date]) -> bool:
    if start_d is None and end_d is None:
        return True
    if d is None:
        return False
    if start_d and d < start_d:
        return False
    if end_d and d > end_d:
        return False
    return True


def stream_csv_generator(columns: List[str], rows: Iterable[Dict[str, Any]]) -> Generator[str, None, None]:
    """Yield CSV text chunk-by-chunk using an in-memory buffer for low memory overhead."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    yield buf.getvalue()
    buf.seek(0)
    buf.truncate(0)

    batch_size = 250
    count = 0
    for row in rows:
        writer.writerow(row)
        count += 1
        if count % batch_size == 0:
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate(0)

    leftover = buf.getvalue()
    if leftover:
        yield leftover


def build_excel_bytes(sheet_name: str, columns: List[str], rows: List[Dict[str, Any]]) -> io.BytesIO:
    """Build an .xlsx workbook in write-only streaming mode and return a BytesIO stream."""
    wb = Workbook(write_only=True)
    ws = wb.create_sheet(title=sheet_name[:31])
    ws.append(columns)
    for row in rows:
        ws.append([row.get(c) for c in columns])
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return out


def get_employees_export_data(
    db: Session,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Tuple[List[str], List[Dict[str, Any]]]:
    start_d = _parse_iso_date(start_date, "start_date")
    end_d = _parse_iso_date(end_date, "end_date")
    all_emps = db.query(Employee).order_by(Employee.employee_id).all()
    filtered = []
    for emp in all_emps:
        raw_d = _first_attr(emp, ("hire_date", "date_of_joining", "joining_date", "created_at"))
        emp_d = _extract_row_date(raw_d)
        if _in_date_range(emp_d, start_d, end_d):
            filtered.append(emp)
    return _serialize_model_rows(filtered, Employee)


def get_payroll_export_data(
    db: Session,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    run_id: Optional[str] = None,
) -> Tuple[List[str], List[Dict[str, Any]]]:
    ensure_payroll_runs_seeded(db)
    start_d = _parse_iso_date(start_date, "start_date")
    end_d = _parse_iso_date(end_date, "end_date")

    runs = db.query(PayrollRun).all()
    run_date_map: Dict[str, Optional[date]] = {}
    for r in runs:
        raw_d = _first_attr(r, ("pay_date", "period_end", "pay_period_end", "period_start", "processed_at"))
        run_date_map[r.run_id] = _extract_row_date(raw_d) or _run_id_to_month_date(r.run_id)

    q = db.query(PayrollItem)
    if run_id:
        q = q.filter(PayrollItem.run_id == run_id)
    items = q.order_by(PayrollItem.run_id, PayrollItem.employee_id).all()

    filtered = []
    for item in items:
        r_date = run_date_map.get(item.run_id) or _run_id_to_month_date(item.run_id)
        if _in_date_range(r_date, start_d, end_d):
            filtered.append(item)
    return _serialize_model_rows(filtered, PayrollItem)


def get_ledger_export_data(
    db: Session,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    status: Optional[str] = None,
) -> Tuple[List[str], List[Dict[str, Any]]]:
    ensure_ledger_seeded(db)
    start_d = _parse_iso_date(start_date, "start_date")
    end_d = _parse_iso_date(end_date, "end_date")

    entries = db.query(JournalEntry).order_by(JournalEntry.entry_date, JournalEntry.entry_id).all()
    entry_map: Dict[str, JournalEntry] = {}
    for e in entries:
        if status and str(e.status).upper() != status.upper():
            continue
        e_date = _extract_row_date(e.entry_date)
        if _in_date_range(e_date, start_d, end_d):
            entry_map[e.entry_id] = e

    cols = [
        "entry_id",
        "entry_date",
        "source_type",
        "source_id",
        "status",
        "description",
        "line_no",
        "account_code",
        "debit",
        "credit",
        "cost_center_department_id",
        "line_description",
    ]
    if not entry_map:
        return cols, []

    lines = (
        db.query(JournalLine)
        .filter(JournalLine.entry_id.in_(list(entry_map.keys())))
        .order_by(JournalLine.entry_id, JournalLine.line_no)
        .all()
    )

    rows: List[Dict[str, Any]] = []
    for ln in lines:
        je = entry_map[ln.entry_id]
        rows.append(
            {
                "entry_id": je.entry_id,
                "entry_date": str(je.entry_date),
                "source_type": je.source_type,
                "source_id": je.source_id,
                "status": je.status,
                "description": je.description,
                "line_no": ln.line_no,
                "account_code": ln.account_code,
                "debit": ln.debit,
                "credit": ln.credit,
                "cost_center_department_id": getattr(ln, "cost_center_department_id", None),
                "line_description": getattr(ln, "line_description", None),
            }
        )
    return cols, rows


def get_incremental_export_data(db: Session, since: str) -> Dict[str, Any]:
    """Task 19 Item 2: Return only records changed/dated on or after `since` (YYYY-MM-DD)."""
    ensure_ledger_seeded(db)
    ensure_invoices_seeded(db)
    ensure_expenses_seeded(db)
    ensure_payroll_runs_seeded(db)

    since_d = _parse_iso_date(since, "since")
    assert since_d is not None

    _, emp_rows = get_employees_export_data(db, start_date=since)
    _, pay_rows = get_payroll_export_data(db, start_date=since)
    _, led_rows = get_ledger_export_data(db, start_date=since)

    all_invoices = db.query(Invoice).all()
    inv_filtered = [
        inv
        for inv in all_invoices
        if _in_date_range(
            _extract_row_date(_first_attr(inv, ("invoice_date", "issue_date", "due_date"))),
            since_d,
            None,
        )
    ]
    _, inv_rows = _serialize_model_rows(inv_filtered, Invoice)

    all_expenses = db.query(Expense).all()
    exp_filtered = [
        exp
        for exp in all_expenses
        if _in_date_range(
            _extract_row_date(_first_attr(exp, ("expense_date", "bill_date", "created_at"))),
            since_d,
            None,
        )
    ]
    _, exp_rows = _serialize_model_rows(exp_filtered, Expense)

    return {
        "export_type": "incremental_delta",
        "since": since_d.isoformat(),
        "counts": {
            "employees": len(emp_rows),
            "payroll_items": len(pay_rows),
            "ledger_lines": len(led_rows),
            "invoices": len(inv_rows),
            "expenses": len(exp_rows),
            "total_records": len(emp_rows) + len(pay_rows) + len(led_rows) + len(inv_rows) + len(exp_rows),
        },
        "data": {
            "employees": emp_rows,
            "payroll_items": pay_rows,
            "ledger_lines": led_rows,
            "invoices": inv_rows,
            "expenses": exp_rows,
        },
    }
