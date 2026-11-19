"""FastAPI router for Streaming CSV/Excel & Incremental Delta Exports (LF-19)."""

from typing import Literal, Optional
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.export_service import (
    build_excel_bytes,
    get_employees_export_data,
    get_incremental_export_data,
    get_ledger_export_data,
    get_payroll_export_data,
    stream_csv_generator,
)

router = APIRouter(prefix="/exports", tags=["Data Exports & Streaming (LF-19)"])


def _make_export_response(filename_base: str, sheet_name: str, fmt: str, cols, rows) -> StreamingResponse:
    if fmt == "xlsx":
        stream = build_excel_bytes(sheet_name, cols, rows)
        return StreamingResponse(
            stream,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename_base}.xlsx"'},
        )
    return StreamingResponse(
        stream_csv_generator(cols, rows),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename_base}.csv"'},
    )


@router.get(
    "/employees",
    summary="Stream Employees Export (CSV / Excel)",
    responses={
        200: {
            "description": "Streaming CSV or Excel file of employee records filtered by joining date.",
            "content": {
                "text/csv": {
                    "example": "employee_id,first_name,last_name,department_id,employment_status\nEMP-0002,Aarav,Sharma,DEPT-ENG,ACTIVE\n"
                }
            },
        }
    },
)
def export_employees(
    format: Literal["csv", "xlsx"] = Query("csv", description="Export file format: csv or xlsx"),
    start_date: Optional[str] = Query(None, description="Filter joining date >= YYYY-MM-DD"),
    end_date: Optional[str] = Query(None, description="Filter joining date <= YYYY-MM-DD"),
    db: Session = Depends(get_db),
):
    cols, rows = get_employees_export_data(db, start_date=start_date, end_date=end_date)
    return _make_export_response("aura_employees_export", "Employees", format, cols, rows)


@router.get(
    "/payroll",
    summary="Stream Payroll Export (CSV / Excel)",
    responses={
        200: {
            "description": "Streaming CSV or Excel file of payroll items matching official 7,340 rows when unfiltered.",
            "content": {
                "text/csv": {
                    "example": "payroll_item_id,run_id,employee_id,gross_pay,total_deductions,net_pay\nPI-00001,PR-2025-04,EMP-0002,182000.00,23495.39,158504.61\n"
                }
            },
        }
    },
)
def export_payroll(
    format: Literal["csv", "xlsx"] = Query("csv", description="Export file format: csv or xlsx"),
    start_date: Optional[str] = Query(None, description="Filter payroll month >= YYYY-MM-DD"),
    end_date: Optional[str] = Query(None, description="Filter payroll month <= YYYY-MM-DD"),
    run_id: Optional[str] = Query(None, description="Filter a specific payroll run"),
    db: Session = Depends(get_db),
):
    cols, rows = get_payroll_export_data(db, start_date=start_date, end_date=end_date, run_id=run_id)
    return _make_export_response("aura_payroll_export", "Payroll", format, cols, rows)


@router.get(
    "/ledger",
    summary="Stream General Ledger Export (CSV / Excel)",
    responses={
        200: {
            "description": "Streaming CSV or Excel file of joined journal entries and lines filtered by entry date.",
            "content": {
                "text/csv": {
                    "example": "entry_id,entry_date,account_code,debit,credit,status\nJE-000105,2025-04-30,5001,18500000.00,0.00,POSTED\n"
                }
            },
        }
    },
)
def export_ledger(
    format: Literal["csv", "xlsx"] = Query("csv", description="Export file format: csv or xlsx"),
    start_date: Optional[str] = Query(None, description="Filter entry_date >= YYYY-MM-DD"),
    end_date: Optional[str] = Query(None, description="Filter entry_date <= YYYY-MM-DD"),
    status: Optional[str] = Query(None, description="Optional journal entry status (e.g., POSTED)"),
    db: Session = Depends(get_db),
):
    cols, rows = get_ledger_export_data(db, start_date=start_date, end_date=end_date, status=status)
    return _make_export_response("aura_ledger_export", "GeneralLedger", format, cols, rows)


@router.get(
    "/incremental",
    summary="Incremental Delta Export Since a Date",
    responses={
        200: {
            "description": "Returns only records dated/modified on or after `since` across all ERP modules.",
            "content": {
                "application/json": {
                    "example": {
                        "export_type": "incremental_delta",
                        "since": "2026-08-01",
                        "counts": {
                            "employees": 12,
                            "payroll_items": 840,
                            "ledger_lines": 620,
                            "invoices": 18,
                            "expenses": 54,
                            "total_records": 1544,
                        },
                    }
                }
            },
        }
    },
)
def export_incremental_changes(
    since: str = Query(..., description="Return only changes/records dated on or after YYYY-MM-DD"),
    format: Literal["json", "csv"] = Query("json", description="Output format: json bundle or unified csv summary"),
    db: Session = Depends(get_db),
):
    payload = get_incremental_export_data(db, since=since)
    if format == "csv":
        flat_rows = []
        for entity, items in payload["data"].items():
            for row in items:
                pk = next((row.get(k) for k in ("employee_id", "payroll_item_id", "item_id", "entry_id", "invoice_id", "expense_id") if row.get(k)), "")
                flat_rows.append({"entity": entity, "record_id": pk, "since_filter": payload["since"], "payload": str(row)})
        return _make_export_response(
            f"aura_incremental_{payload['since']}",
            "Incremental",
            "csv",
            ["entity", "record_id", "since_filter", "payload"],
            flat_rows,
        )
    return payload
