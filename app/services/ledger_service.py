"""Double-Entry Accounting Ledger Service.

Enforces:
- Golden Rule: sum(debits) == sum(credits) on every journal entry
- Immutability: Posted entries are read-only; corrections require a reversing entry
- Point-in-time account balance calculation respecting normal_balance (DEBIT vs CREDIT)
- Payroll run to ledger posting across accounts 5001..5005 and 2100..2140, 1300
"""

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
import os
import uuid
from typing import Any, Dict, List, Optional, Union

import pandas as pd
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import ChartOfAccount, JournalEntry, JournalLine
from app.services.cache_service import invalidate_report_cache
from app.services.payroll_engine import calculate_employee_month, round_currency, to_decimal


def find_csv_dir() -> Path:
    """Locate data/csv or 03_Data/csv folder."""
    env_dir = os.getenv("CSV_DATA_DIR")
    if env_dir and Path(env_dir).exists():
        return Path(env_dir)

    base = Path(__file__).resolve().parent.parent.parent
    for candidate in [
        base / "data" / "csv",
        base / "data",
        base.parent / "data" / "csv",
        base.parent / "data",
        base / "03_Data" / "csv",
        base.parent / "03_Data" / "csv",
    ]:
        if candidate.exists():
            return candidate
    raise FileNotFoundError("Could not find 'data/csv' or '03_Data/csv'.")


def ensure_ledger_seeded(db: Session) -> None:
    """Auto-seed chart_of_accounts, journal_entries, and journal_lines if empty."""
    if db.query(ChartOfAccount).count() > 0 and db.query(JournalEntry).count() > 0:
        return

    from scripts.seed_loader import (
        load_table_chart_of_accounts,
        load_table_journal_entries,
        load_table_journal_lines,
    )

    csv_dir = find_csv_dir()
    if db.query(ChartOfAccount).count() == 0:
        load_table_chart_of_accounts(csv_dir)
    if db.query(JournalEntry).count() == 0:
        load_table_journal_entries(csv_dir)
        load_table_journal_lines(csv_dir)


def create_journal_entry(
    db: Session,
    entry_date: Union[date, str],
    description: str,
    lines: List[Dict[str, Any]],
    source_type: str = "MANUAL",
    source_id: Optional[str] = None,
    entry_id: Optional[str] = None,
    reversal_of_source_id: Optional[str] = None,
    created_by: str = "U-0001",
    commit: bool = True,
) -> Dict[str, Any]:
    """Create and post a balanced double-entry journal entry.

    Refuses any entry where:
    - Lines list is empty or has fewer than 2 lines
    - Total Debits != Total Credits
    - Total Debits <= 0
    - Any line has negative amounts or both debit and credit > 0
    """
    ensure_ledger_seeded(db)

    if not lines or len(lines) < 2:
        raise ValueError("Unbalanced or incomplete journal entry refused: At least 2 journal lines are required.")

    if isinstance(entry_date, str):
        entry_date = date.fromisoformat(entry_date.split(" ")[0])

    total_debit = Decimal("0.00")
    total_credit = Decimal("0.00")
    validated_lines = []

    for idx, line in enumerate(lines, start=1):
        d = round_currency(to_decimal(line.get("debit", 0)))
        c = round_currency(to_decimal(line.get("credit", 0)))
        acc_code = int(line["account_code"])

        if d < Decimal("0.00") or c < Decimal("0.00"):
            raise ValueError(f"Line {idx} refused: Debit and credit amounts cannot be negative.")
        if d > Decimal("0.00") and c > Decimal("0.00"):
            raise ValueError(f"Line {idx} refused: A single journal line cannot have both debit and credit > 0.")
        if d == Decimal("0.00") and c == Decimal("0.00"):
            raise ValueError(f"Line {idx} refused: Journal line must have a non-zero debit or credit.")

        acc = db.query(ChartOfAccount).filter(ChartOfAccount.account_code == acc_code).first()
        if not acc:
            raise ValueError(f"Line {idx} refused: Unknown account_code {acc_code}.")
        if (acc.is_group or "").upper() == "Y":
            raise ValueError(f"Line {idx} refused: Cannot post directly to group account {acc_code} ({acc.account_name}).")

        total_debit += d
        total_credit += c
        validated_lines.append(
            {
                "line_no": idx,
                "account_code": acc_code,
                "debit": float(d),
                "credit": float(c),
                "cost_center_department_id": line.get("cost_center_department_id"),
                "line_description": line.get("line_description") or description,
            }
        )

    if total_debit != total_credit:
        diff = abs(total_debit - total_credit)
        raise ValueError(
            f"Unbalanced journal entry refused: Total Debits ({total_debit:.2f}) != Total Credits ({total_credit:.2f}), difference = {diff:.2f}"
        )

    if total_debit <= Decimal("0.00"):
        raise ValueError("Unbalanced journal entry refused: Total debit/credit must be greater than zero.")

    if not entry_id:
        count = db.query(JournalEntry).count()
        entry_id = f"JE-{count + 1:06d}"
        while db.query(JournalEntry).filter(JournalEntry.entry_id == entry_id).first():
            count += 1
            entry_id = f"JE-{count + 1:06d}"

    posting_period = f"{entry_date.year:04d}-{entry_date.month:02d}"
    fy_start = entry_date.year if entry_date.month >= 4 else entry_date.year - 1
    financial_year = f"{fy_start}-{(fy_start + 1) % 100:02d}"

    je = JournalEntry(
        entry_id=entry_id,
        entry_date=entry_date,
        posting_period=posting_period,
        financial_year=financial_year,
        description=description,
        source_type=source_type,
        source_id=source_id,
        status="POSTED",
        total_debit=float(total_debit),
        total_credit=float(total_credit),
        reversal_of_source_id=reversal_of_source_id,
        created_by=created_by,
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    db.add(je)

    base_line_cnt = db.query(JournalLine).count()
    db_lines = []
    for i, vl in enumerate(validated_lines, start=1):
        line_id = f"JL-{base_line_cnt + i:06d}_{uuid.uuid4().hex[:4].upper()}"
        jl = JournalLine(
            line_id=line_id,
            entry_id=entry_id,
            line_no=vl["line_no"],
            account_code=vl["account_code"],
            debit=vl["debit"],
            credit=vl["credit"],
            cost_center_department_id=vl["cost_center_department_id"],
            line_description=vl["line_description"],
        )
        db.add(jl)
        db_lines.append(vl)

    if commit:
        db.commit()
        db.refresh(je)
        invalidate_report_cache()
    else:
        db.flush()

    return {
        "entry_id": je.entry_id,
        "entry_date": str(je.entry_date),
        "posting_period": je.posting_period,
        "financial_year": je.financial_year,
        "description": je.description,
        "source_type": je.source_type,
        "source_id": je.source_id,
        "status": je.status,
        "total_debit": round(je.total_debit, 2),
        "total_credit": round(je.total_credit, 2),
        "reversal_of_source_id": je.reversal_of_source_id,
        "lines": db_lines,
    }


def update_journal_entry(db: Session, entry_id: str, **updates: Any) -> None:
    """Posted journal entries are strictly read-only. Refuse any modification."""
    ensure_ledger_seeded(db)
    entry = db.query(JournalEntry).filter(JournalEntry.entry_id == entry_id).first()
    if not entry:
        raise HTTPException(status_code=404, detail=f"Journal entry '{entry_id}' not found.")

    raise HTTPException(
        status_code=400,
        detail=(
            f"Posted journal entry '{entry_id}' is read-only and cannot be edited or deleted. "
            "Post a reversing journal entry via POST /ledger/entries/{entry_id}/reverse instead."
        ),
    )


def reverse_journal_entry(
    db: Session,
    entry_id: str,
    reversal_date: Optional[Union[date, str]] = None,
    reason: str = "Correction / Reversal",
    created_by: str = "U-0001",
) -> Dict[str, Any]:
    """Create a reversing entry that swaps debits and credits of a posted entry."""
    ensure_ledger_seeded(db)
    orig = db.query(JournalEntry).filter(JournalEntry.entry_id == entry_id).first()
    if not orig:
        raise HTTPException(status_code=404, detail=f"Journal entry '{entry_id}' not found.")

    orig_lines = (
        db.query(JournalLine)
        .filter(JournalLine.entry_id == entry_id)
        .order_by(JournalLine.line_no)
        .all()
    )

    rev_lines = [
        {
            "account_code": line.account_code,
            "debit": line.credit,
            "credit": line.debit,
            "cost_center_department_id": line.cost_center_department_id,
            "line_description": f"Reversal of {entry_id}: {line.line_description or ''}".strip(),
        }
        for line in orig_lines
    ]

    r_date = reversal_date or orig.entry_date
    return create_journal_entry(
        db=db,
        entry_date=r_date,
        description=f"Reversal of {entry_id} ({reason})",
        lines=rev_lines,
        source_type=f"{orig.source_type}_REVERSAL",
        source_id=orig.source_id,
        reversal_of_source_id=orig.source_id or orig.entry_id,
        created_by=created_by,
    )


def account_balance(
    db: Session,
    account_code: int,
    as_of_date: Optional[Union[date, str]] = None,
) -> Dict[str, Any]:
    """Calculate the balance of an account on or before a given date."""
    ensure_ledger_seeded(db)
    acc = db.query(ChartOfAccount).filter(ChartOfAccount.account_code == int(account_code)).first()
    if not acc:
        raise HTTPException(status_code=404, detail=f"Account {account_code} not found.")

    if isinstance(as_of_date, str) and as_of_date:
        as_of_date = date.fromisoformat(as_of_date.split(" ")[0])

    q = (
        db.query(JournalLine, JournalEntry)
        .join(JournalEntry, JournalLine.entry_id == JournalEntry.entry_id)
        .filter(JournalLine.account_code == int(account_code))
    )
    if as_of_date:
        q = q.filter(JournalEntry.entry_date <= as_of_date)

    total_debit = Decimal("0.00")
    total_credit = Decimal("0.00")
    for jl, _ in q.all():
        total_debit += round_currency(to_decimal(jl.debit))
        total_credit += round_currency(to_decimal(jl.credit))

    normal = (acc.normal_balance or "DEBIT").upper()
    if normal == "DEBIT":
        net_balance = total_debit - total_credit
    else:
        net_balance = total_credit - total_debit

    return {
        "account_code": acc.account_code,
        "account_name": acc.account_name,
        "account_type": acc.account_type,
        "normal_balance": normal,
        "as_of_date": str(as_of_date) if as_of_date else "ALL",
        "total_debit": float(round_currency(total_debit)),
        "total_credit": float(round_currency(total_credit)),
        "balance": float(round_currency(net_balance)),
    }


def build_payroll_run_journal_lines(run_id: str) -> Dict[str, Any]:
    """Generate balanced double-entry payroll accrual journal lines from calculated payroll run totals.

    Matches the exact official structure for employer-cost accounts (5001 to 5005) by department
    and liability/asset accounts (2100, 2110, 2120, 2130, 2140, 1300).
    """
    csv_dir = find_csv_dir()
    pi_df = pd.read_csv(csv_dir / "payroll_items.csv")
    emp_df = pd.read_csv(csv_dir / "employees.csv")
    roles_df = pd.read_csv(csv_dir / "roles.csv")
    ss_df = pd.read_csv(csv_dir / "salary_structures.csv")

    run_pi = pi_df[pi_df["run_id"] == run_id].copy()
    if run_pi.empty:
        raise ValueError(f"No payroll items found for run_id '{run_id}'.")

    run_pi = run_pi.merge(
        emp_df[["employee_id", "employment_type", "pf_applicable", "esi_applicable"]],
        on="employee_id",
        how="left",
    ).merge(roles_df[["role_id", "overtime_eligible"]], on="role_id", how="left")

    ss_by_emp: Dict[str, list] = {}
    for r in ss_df.to_dict("records"):
        ss_by_emp.setdefault(str(r["employee_id"]).strip(), []).append(r)

    dept_totals: Dict[str, Dict[int, Decimal]] = {}
    net_payable_2100 = Decimal("0.00")
    pf_payable_2110 = Decimal("0.00")
    esi_payable_2120 = Decimal("0.00")
    tds_payable_2130 = Decimal("0.00")
    pt_payable_2140 = Decimal("0.00")
    loan_recovery_1300 = Decimal("0.00")

    period_end = str(run_pi.iloc[0]["period_end"])

    for _, row in run_pi.iterrows():
        emp_id = str(row["employee_id"])
        dept_id = str(row["department_id"])
        p_start = str(row["period_start"])
        p_end = str(row["period_end"])

        active_structures = [
            s
            for s in ss_by_emp.get(emp_id, [])
            if str(s["effective_from"]) <= p_end
            and (pd.isna(s["effective_to"]) or str(s["effective_to"]) >= p_start)
        ]
        monthly_components = {
            s["component_id"]: Decimal(str(s["monthly_amount"])) for s in active_structures
        }

        calc = calculate_employee_month(
            monthly_components=monthly_components,
            calendar_days=row["calendar_days"],
            days_employed=row["days_employed"],
            lop_days=row["lop_days"],
            monthly_fixed_gross=row["monthly_fixed_gross"],
            overtime_hours=row["overtime_hours_paid"],
            overtime_eligible=row["overtime_eligible"],
            variable_pay=row["variable_pay"],
            variable_pay_type=row["variable_pay_type"] if pd.notna(row["variable_pay_type"]) else None,
            pf_applicable=row["pf_applicable"],
            esi_applicable=row["esi_applicable"],
            employment_type=row["employment_type"],
            other_deductions=row["other_deductions"],
        )

        d_acc = dept_totals.setdefault(
            dept_id,
            {
                5001: Decimal("0.00"),
                5002: Decimal("0.00"),
                5003: Decimal("0.00"),
                5004: Decimal("0.00"),
                5005: Decimal("0.00"),
            },
        )
        d_acc[5001] += round_currency(calc["earned_fixed_pay"])
        d_acc[5002] += round_currency(calc["overtime_pay"])
        d_acc[5003] += round_currency(calc["variable_pay"])
        d_acc[5004] += round_currency(calc["pf_employer"])
        d_acc[5005] += round_currency(calc["esi_employer"])

        net_payable_2100 += round_currency(calc["net_pay"])
        pf_payable_2110 += round_currency(calc["pf_employee"]) + round_currency(calc["pf_employer"])
        esi_payable_2120 += round_currency(calc["esi_employee"]) + round_currency(calc["esi_employer"])
        tds_payable_2130 += round_currency(calc["tds"])
        pt_payable_2140 += round_currency(calc["professional_tax"])
        loan_recovery_1300 += round_currency(calc["other_deductions"])

    account_labels = {
        5001: "Salaries & Wages",
        5002: "Overtime Expense",
        5003: "Incentives & Bonus",
        5004: "Employer PF Contribution",
        5005: "Employer ESI Contribution",
    }

    lines = []
    for dept_id in sorted(dept_totals.keys()):
        for acc_code in (5001, 5002, 5003, 5004, 5005):
            amt = round_currency(dept_totals[dept_id][acc_code])
            if amt > Decimal("0.00"):
                lines.append(
                    {
                        "account_code": acc_code,
                        "debit": float(amt),
                        "credit": 0.0,
                        "cost_center_department_id": dept_id,
                        "line_description": f"{account_labels[acc_code]} - {dept_id}",
                    }
                )

    credit_specs = [
        (2100, net_payable_2100, "Net salaries payable"),
        (2110, pf_payable_2110, "PF payable (employee + employer)"),
        (2120, esi_payable_2120, "ESI payable (employee + employer)"),
        (2130, tds_payable_2130, "TDS on salary payable"),
        (2140, pt_payable_2140, "Professional tax payable"),
        (1300, loan_recovery_1300, "Recovery of employee advances"),
    ]
    for acc_code, amt, desc in credit_specs:
        if amt > Decimal("0.00"):
            lines.append(
                {
                    "account_code": acc_code,
                    "debit": 0.0,
                    "credit": float(round_currency(amt)),
                    "cost_center_department_id": None,
                    "line_description": desc,
                }
            )

    total_debit = sum(Decimal(str(l["debit"])) for l in lines)
    total_credit = sum(Decimal(str(l["credit"])) for l in lines)

    return {
        "run_id": run_id,
        "entry_date": period_end,
        "description": f"Payroll posting {run_id}",
        "source_type": "PAYROLL_RUN",
        "source_id": run_id,
        "total_debit": float(round_currency(total_debit)),
        "total_credit": float(round_currency(total_credit)),
        "lines": lines,
    }


def format_journal_entry_table(entry: Dict[str, Any]) -> str:
    """Format a journal entry as a clean ASCII table for report evidence."""
    header = (
        f"Journal Entry : {entry['entry_id']}  |  Date: {entry['entry_date']}  |  "
        f"Source: {entry['source_type']} ({entry.get('source_id')})  |  Status: {entry['status']}\n"
        f"Description   : {entry['description']}\n"
    )
    sep = "-" * 96
    cols = f"| {'Line':>4} | {'Acct':>6} | {'Cost Ctr':<8} | {'Description':<38} | {'Debit (INR)':>14} | {'Credit (INR)':>14} |"
    rows = [header, "=" * 96, cols, sep]
    for idx, line in enumerate(entry["lines"], start=1):
        lno = line.get("line_no", idx)
        cc = line.get("cost_center_department_id") or "-"
        desc = (line.get("line_description") or "")[:38]
        d = float(line.get("debit", 0.0))
        c = float(line.get("credit", 0.0))
        rows.append(f"| {lno:>4} | {line['account_code']:>6} | {cc:<8} | {desc:<38} | {d:>14,.2f} | {c:>14,.2f} |")
    rows.append(sep)
    rows.append(
        f"| {'':>4} | {'':>6} | {'':<8} | {'TOTAL':<38} | {entry['total_debit']:>14,.2f} | {entry['total_credit']:>14,.2f} |"
    )
    rows.append("=" * 96)
    return "\n".join(rows)

