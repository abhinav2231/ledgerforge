from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Union
from collections import defaultdict
from fastapi import HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models import PayrollRun, PayrollItem, JournalEntry, JournalLine
from app.services.ledger_service import (
    create_journal_entry,
    reverse_journal_entry,
    round_currency,
    find_csv_dir,
)


def ensure_payroll_seeded(db: Session) -> None:
    """Ensure payroll runs and items are loaded into the database."""
    count = db.query(PayrollRun).count()
    if count == 0:
        from scripts.seed_loader import load_table_payroll_runs, load_table_payroll_items
        csv_dir = find_csv_dir()
        load_table_payroll_runs(csv_dir)
        load_table_payroll_items(csv_dir)


ensure_payroll_runs_seeded = ensure_payroll_seeded


def get_all_payroll_runs(db: Session, status: Optional[str] = None) -> List[Dict[str, Any]]:
    ensure_payroll_seeded(db)
    query = db.query(PayrollRun)
    if status:
        query = query.filter(PayrollRun.status == status.upper())
    runs = query.order_by(PayrollRun.period_start).all()
    return [
        {
            "run_id": r.run_id,
            "period_start": str(r.period_start),
            "period_end": str(r.period_end),
            "pay_date": str(r.pay_date) if r.pay_date else None,
            "employees_paid": r.employees_paid,
            "total_gross": round(r.total_gross, 2),
            "total_deductions": round(r.total_deductions, 2),
            "total_net": round(r.total_net, 2),
            "total_employer_contributions": round(r.total_employer_contributions, 2),
            "total_employer_cost": round(r.total_employer_cost, 2),
            "status": r.status,
            "run_by": r.run_by,
            "approved_by": r.approved_by,
            "created_at": r.created_at,
            "approved_at": r.approved_at,
            "idempotency_key": r.idempotency_key,
            "journal_entry_id": r.journal_entry_id,
            "calculation_version": r.calculation_version,
        }
        for r in runs
    ]


def get_payroll_run_by_id(db: Session, run_id: str) -> Dict[str, Any]:
    ensure_payroll_seeded(db)
    r = db.query(PayrollRun).filter(PayrollRun.run_id == run_id).first()
    if not r:
        raise HTTPException(status_code=404, detail=f"Payroll run '{run_id}' not found.")
    
    item_count = db.query(PayrollItem).filter(PayrollItem.run_id == run_id).count()
    return {
        "run_id": r.run_id,
        "period_start": str(r.period_start),
        "period_end": str(r.period_end),
        "pay_date": str(r.pay_date) if r.pay_date else None,
        "employees_paid": r.employees_paid,
        "total_gross": round(r.total_gross, 2),
        "total_deductions": round(r.total_deductions, 2),
        "total_net": round(r.total_net, 2),
        "total_employer_contributions": round(r.total_employer_contributions, 2),
        "total_employer_cost": round(r.total_employer_cost, 2),
        "status": r.status,
        "run_by": r.run_by,
        "approved_by": r.approved_by,
        "created_at": r.created_at,
        "approved_at": r.approved_at,
        "idempotency_key": r.idempotency_key,
        "journal_entry_id": r.journal_entry_id,
        "calculation_version": r.calculation_version,
        "payroll_items_count": item_count,
    }


def get_payroll_run_items(
    db: Session, run_id: str, limit: int = 100, offset: int = 0
) -> Dict[str, Any]:
    ensure_payroll_seeded(db)
    r = db.query(PayrollRun).filter(PayrollRun.run_id == run_id).first()
    if not r:
        raise HTTPException(status_code=404, detail=f"Payroll run '{run_id}' not found.")

    total = db.query(PayrollItem).filter(PayrollItem.run_id == run_id).count()
    items = (
        db.query(PayrollItem)
        .filter(PayrollItem.run_id == run_id)
        .order_by(PayrollItem.payroll_item_id)
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {
        "run_id": run_id,
        "total_items": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "payroll_item_id": i.payroll_item_id,
                "employee_id": i.employee_id,
                "department_id": i.department_id,
                "role_id": i.role_id,
                "payable_days": i.payable_days,
                "earned_fixed_pay": round(i.earned_fixed_pay, 2),
                "overtime_pay": round(i.overtime_pay, 2),
                "variable_pay": round(i.variable_pay, 2),
                "gross_pay": round(i.gross_pay, 2),
                "total_deductions": round(i.total_deductions, 2),
                "net_pay": round(i.net_pay, 2),
                "pf_employer": round(i.pf_employer, 2),
                "esi_employer": round(i.esi_employer, 2),
                "employer_cost": round(i.employer_cost, 2),
            }
            for i in items
        ],
    }


def create_payroll_run_draft(
    db: Session,
    period_start: Union[date, str],
    period_end: Union[date, str],
    pay_date: Optional[Union[date, str]] = None,
    run_by: str = "U-0001",
) -> Dict[str, Any]:
    """Create a new DRAFT payroll run with a unique idempotency key."""
    ensure_payroll_seeded(db)

    if isinstance(period_start, str):
        period_start = date.fromisoformat(period_start.split(" ")[0])
    if isinstance(period_end, str):
        period_end = date.fromisoformat(period_end.split(" ")[0])
    if pay_date and isinstance(pay_date, str):
        pay_date = date.fromisoformat(pay_date.split(" ")[0])

    if period_start > period_end:
        raise HTTPException(
            status_code=400,
            detail=f"period_start ({period_start}) cannot be after period_end ({period_end}).",
        )

    period_str = period_start.strftime("%Y-%m")
    idempotency_key = f"payroll:{period_str}:ZNT"

    existing = db.query(PayrollRun).filter(PayrollRun.idempotency_key == idempotency_key).first()
    if existing:
        raise HTTPException(
            status_code=400,
            detail=f"Payroll run for period {period_str} already exists (run_id: {existing.run_id}, status: {existing.status}).",
        )

    run_id = f"PR-{period_str}"
    # If PR-YYYY-MM already exists, append a suffix
    suffix = 1
    while db.query(PayrollRun).filter(PayrollRun.run_id == run_id).first():
        run_id = f"PR-{period_str}-{suffix}"
        suffix += 1

    pr = PayrollRun(
        run_id=run_id,
        period_start=period_start,
        period_end=period_end,
        pay_date=pay_date,
        employees_paid=0,
        total_gross=0.0,
        total_deductions=0.0,
        total_net=0.0,
        total_employer_contributions=0.0,
        total_employer_cost=0.0,
        status="DRAFT",
        run_by=run_by,
        created_at=datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
        idempotency_key=idempotency_key,
        calculation_version="payroll-engine-1.0",
    )
    db.add(pr)
    db.commit()
    db.refresh(pr)

    return get_payroll_run_by_id(db, pr.run_id)


def process_payroll_run(db: Session, run_id: str) -> Dict[str, Any]:
    """Process calculations for a payroll run, aggregating items into run totals."""
    ensure_payroll_seeded(db)
    pr = db.query(PayrollRun).filter(PayrollRun.run_id == run_id).first()
    if not pr:
        raise HTTPException(status_code=404, detail=f"Payroll run '{run_id}' not found.")

    if pr.status in ["APPROVED", "POSTED - PAYMENT PENDING", "PAID"]:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot re-process an approved or paid payroll run (status: {pr.status}).",
        )

    items = db.query(PayrollItem).filter(PayrollItem.run_id == run_id).all()
    if not items:
        # Check if CSV has items for this run_id
        csv_dir = find_csv_dir()
        pi_path = csv_dir / "payroll_items.csv"
        if pi_path.exists():
            from scripts.seed_loader import load_table_payroll_items
            load_table_payroll_items(csv_dir)
            items = db.query(PayrollItem).filter(PayrollItem.run_id == run_id).all()

    if not items:
        # If still no items, set totals to 0
        pr.employees_paid = 0
        pr.total_gross = 0.0
        pr.total_deductions = 0.0
        pr.total_net = 0.0
        pr.total_employer_contributions = 0.0
        pr.total_employer_cost = 0.0
    else:
        pr.employees_paid = len(items)
        pr.total_gross = round(sum(i.gross_pay for i in items), 2)
        pr.total_deductions = round(sum(i.total_deductions for i in items), 2)
        pr.total_net = round(sum(i.net_pay for i in items), 2)
        pr.total_employer_contributions = round(sum(i.pf_employer + i.esi_employer for i in items), 2)
        pr.total_employer_cost = round(sum(i.employer_cost for i in items), 2)

    pr.status = "PROCESSED"
    db.commit()
    db.refresh(pr)
    return get_payroll_run_by_id(db, pr.run_id)


def build_journal_lines_for_run(db: Session, run: PayrollRun) -> List[Dict[str, Any]]:
    """Build balanced double-entry lines for a payroll run from its payroll items."""
    items = db.query(PayrollItem).filter(PayrollItem.run_id == run.run_id).all()
    if not items:
        # Fallback to build_payroll_run_journal_lines
        from app.services.ledger_service import build_payroll_run_journal_lines
        res = build_payroll_run_journal_lines(run.run_id)
        return res["lines"]

    dept_totals: Dict[str, Dict[int, Decimal]] = defaultdict(
        lambda: {
            5001: Decimal("0.00"),
            5002: Decimal("0.00"),
            5003: Decimal("0.00"),
            5004: Decimal("0.00"),
            5005: Decimal("0.00"),
        }
    )

    c2100 = Decimal("0.00")
    c2110 = Decimal("0.00")
    c2120 = Decimal("0.00")
    c2130 = Decimal("0.00")
    c2140 = Decimal("0.00")
    c1300 = Decimal("0.00")

    for item in items:
        dept = item.department_id or "D00"
        dept_totals[dept][5001] += Decimal(str(round(item.earned_fixed_pay, 2)))
        dept_totals[dept][5002] += Decimal(str(round(item.overtime_pay, 2)))
        dept_totals[dept][5003] += Decimal(str(round(item.variable_pay, 2)))
        dept_totals[dept][5004] += Decimal(str(round(item.pf_employer, 2)))
        dept_totals[dept][5005] += Decimal(str(round(item.esi_employer, 2)))

        c2100 += Decimal(str(round(item.net_pay, 2)))
        c2110 += Decimal(str(round(item.pf_employee, 2))) + Decimal(str(round(item.pf_employer, 2)))
        c2120 += Decimal(str(round(item.esi_employee, 2))) + Decimal(str(round(item.esi_employer, 2)))
        c2130 += Decimal(str(round(item.tds, 2)))
        c2140 += Decimal(str(round(item.professional_tax, 2)))
        c1300 += Decimal(str(round(item.other_deductions, 2)))

    account_labels = {
        5001: "Salaries & Wages",
        5002: "Overtime Expense",
        5003: "Incentives & Bonus",
        5004: "Employer PF Contribution",
        5005: "Employer ESI Contribution",
    }

    lines = []
    # Debit lines grouped by department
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

    # Credit lines
    credit_specs = [
        (2100, c2100, "Net salaries payable"),
        (2110, c2110, "PF payable (employee + employer)"),
        (2120, c2120, "ESI payable (employee + employer)"),
        (2130, c2130, "TDS on salary payable"),
        (2140, c2140, "Professional tax payable"),
        (1300, c1300, "Recovery of employee advances"),
    ]
    for acc_code, amt, desc in credit_specs:
        rounded_amt = round_currency(amt)
        if rounded_amt > Decimal("0.00"):
            lines.append(
                {
                    "account_code": acc_code,
                    "debit": 0.0,
                    "credit": float(rounded_amt),
                    "cost_center_department_id": None,
                    "line_description": desc,
                }
            )

    return lines


def approve_and_post_payroll_run(
    db: Session, run_id: str, approved_by: str = "U-0001"
) -> Dict[str, Any]:
    """Approve a payroll run and atomically post it to the double-entry general ledger.

    Includes idempotency protection: double-clicking 'Approve' returns the existing
    journal entry without duplicating ledger rows.
    """
    ensure_payroll_seeded(db)
    pr = db.query(PayrollRun).filter(PayrollRun.run_id == run_id).first()
    if not pr:
        raise HTTPException(status_code=404, detail=f"Payroll run '{run_id}' not found.")

    # 1. Idempotency Check
    existing_je = None
    if pr.journal_entry_id:
        existing_je = db.query(JournalEntry).filter(JournalEntry.entry_id == pr.journal_entry_id).first()
    if not existing_je:
        existing_je = (
            db.query(JournalEntry)
            .filter(
                JournalEntry.source_type == "PAYROLL_RUN",
                JournalEntry.source_id == run_id,
                JournalEntry.status == "POSTED",
            )
            .first()
        )

    if existing_je and pr.status in ["APPROVED", "POSTED - PAYMENT PENDING", "PAID"]:
        return {
            "run_id": pr.run_id,
            "status": pr.status,
            "journal_entry_id": existing_je.entry_id,
            "idempotent_replay": True,
            "message": f"Payroll run '{run_id}' is already approved and posted to journal entry '{existing_je.entry_id}'.",
            "entry": {
                "entry_id": existing_je.entry_id,
                "entry_date": str(existing_je.entry_date),
                "total_debit": round(existing_je.total_debit, 2),
                "total_credit": round(existing_je.total_credit, 2),
                "status": existing_je.status,
            },
        }

    # 2. State Validation
    if pr.status == "REVERSED":
        raise HTTPException(
            status_code=400,
            detail=f"Cannot approve a reversed payroll run '{run_id}'.",
        )

    if pr.status not in ["PROCESSED", "DRAFT"]:
        raise HTTPException(
            status_code=400,
            detail=f"Payroll run '{run_id}' must be in PROCESSED state before approval (current: {pr.status}).",
        )

    # 3. Ensure totals are calculated
    if pr.status == "DRAFT" or pr.total_employer_cost <= 0:
        process_payroll_run(db, run_id)
        db.refresh(pr)

    lines = build_journal_lines_for_run(db, pr)
    if not lines:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot approve payroll run '{run_id}': no payroll items found to generate journal lines.",
        )

    # 4. Atomic Transaction: post journal entry & update payroll_runs
    try:
        je_res = create_journal_entry(
            db=db,
            entry_date=pr.period_end,
            description=f"Payroll posting {run_id}",
            lines=lines,
            source_type="PAYROLL_RUN",
            source_id=run_id,
            created_by=approved_by,
            commit=False,
        )

        pr.status = "APPROVED"
        pr.approved_by = approved_by
        pr.approved_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        pr.journal_entry_id = je_res["entry_id"]

        db.commit()
        db.refresh(pr)
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Failed to post payroll run to ledger: {str(exc)}",
        )

    return {
        "run_id": pr.run_id,
        "status": pr.status,
        "journal_entry_id": pr.journal_entry_id,
        "idempotent_replay": False,
        "message": f"Payroll run '{run_id}' approved and posted to journal entry '{pr.journal_entry_id}'.",
        "entry": je_res,
    }


def pay_payroll_run(
    db: Session, run_id: str, pay_date: Optional[Union[date, str]] = None
) -> Dict[str, Any]:
    """Mark an approved payroll run as paid."""
    ensure_payroll_seeded(db)
    pr = db.query(PayrollRun).filter(PayrollRun.run_id == run_id).first()
    if not pr:
        raise HTTPException(status_code=404, detail=f"Payroll run '{run_id}' not found.")

    if pr.status not in ["APPROVED", "POSTED - PAYMENT PENDING"]:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot pay a payroll run in '{pr.status}' status. Only APPROVED runs can be paid.",
        )

    if isinstance(pay_date, str):
        pay_date = date.fromisoformat(pay_date.split(" ")[0])

    pr.status = "PAID"
    pr.pay_date = pay_date or date.today()
    db.commit()
    db.refresh(pr)
    return get_payroll_run_by_id(db, pr.run_id)


def reverse_payroll_run(
    db: Session, run_id: str, reason: str = "Payroll adjustment / reversal", created_by: str = "U-0001"
) -> Dict[str, Any]:
    """Reverse a posted payroll run by creating an offsetting reversing journal entry."""
    ensure_payroll_seeded(db)
    pr = db.query(PayrollRun).filter(PayrollRun.run_id == run_id).first()
    if not pr:
        raise HTTPException(status_code=404, detail=f"Payroll run '{run_id}' not found.")

    if pr.status == "REVERSED":
        raise HTTPException(status_code=400, detail=f"Payroll run '{run_id}' is already reversed.")

    if not pr.journal_entry_id:
        raise HTTPException(
            status_code=400,
            detail=f"Payroll run '{run_id}' has no associated journal entry to reverse.",
        )

    # Create reversal entry
    rev_entry = reverse_journal_entry(
        db=db,
        entry_id=pr.journal_entry_id,
        reason=reason,
        created_by=created_by,
    )

    pr.status = "REVERSED"
    db.commit()
    db.refresh(pr)

    return {
        "run_id": pr.run_id,
        "status": pr.status,
        "reversed_journal_entry_id": pr.journal_entry_id,
        "reversal_journal_entry_id": rev_entry["entry_id"],
        "message": f"Payroll run '{run_id}' reversed with journal entry '{rev_entry['entry_id']}'.",
    }


def get_check2_reconciliation(db: Session) -> Dict[str, Any]:
    """Execute Check 2 reconciliation: compare payroll runs vs ledger debits across accounts 5001..5005."""
    ensure_payroll_seeded(db)
    runs = db.query(PayrollRun).order_by(PayrollRun.period_start).all()

    rows = []
    max_diff = Decimal("0.00")
    mismatch_count = 0

    for r in runs:
        # Sum debits on accounts 5001..5005 for source_type='PAYROLL_RUN' and source_id=r.run_id
        # or journal_entry_id=r.journal_entry_id
        entry_ids = []
        if r.journal_entry_id:
            entry_ids.append(r.journal_entry_id)
        
        posted_jes = (
            db.query(JournalEntry.entry_id)
            .filter(
                JournalEntry.source_type == "PAYROLL_RUN",
                JournalEntry.source_id == r.run_id,
                JournalEntry.status == "POSTED",
            )
            .all()
        )
        for je_tuple in posted_jes:
            if je_tuple[0] not in entry_ids:
                entry_ids.append(je_tuple[0])

        ledger_debit = Decimal("0.00")
        if entry_ids:
            sum_res = (
                db.query(func.sum(JournalLine.debit))
                .filter(
                    JournalLine.entry_id.in_(entry_ids),
                    JournalLine.account_code.between(5001, 5005),
                )
                .scalar()
            )
            if sum_res is not None:
                ledger_debit = Decimal(str(round(float(sum_res), 2)))

        payroll_cost = Decimal(str(round(r.total_employer_cost, 2)))
        diff = abs(payroll_cost - ledger_debit)
        if diff > max_diff:
            max_diff = diff

        status = "MATCH" if diff < Decimal("0.01") else "MISMATCH"
        if status == "MISMATCH":
            mismatch_count += 1

        rows.append(
            {
                "run_id": r.run_id,
                "period_start": str(r.period_start),
                "period_end": str(r.period_end),
                "status": r.status,
                "journal_entry_id": r.journal_entry_id,
                "payroll_employer_cost": float(payroll_cost),
                "ledger_500x_debits": float(ledger_debit),
                "difference": float(diff),
                "reconciliation_status": status,
            }
        )

    all_matched = (mismatch_count == 0) and (len(rows) > 0)
    return {
        "status": "PASSED" if all_matched else "FAILED",
        "check_name": "Check 2: Payroll runs equal ledger (accounts 5001-5005)",
        "total_runs_audited": len(rows),
        "matched_runs": len(rows) - mismatch_count,
        "mismatched_runs": mismatch_count,
        "max_discrepancy": float(round_currency(max_diff)),
        "is_reconciled": all_matched,
        "runs": rows,
    }


def format_check2_reconciliation_table(report: Dict[str, Any]) -> str:
    """Format the Check 2 monthly reconciliation report into an ASCII table."""
    lines = [
        "=" * 98,
        f"{'RUN ID':<12} | {'PERIOD':<23} | {'PAYROLL COST':>14} | {'LEDGER DEBITS':>14} | {'DIFF':>8} | {'STATUS':<8}",
        "-" * 98,
    ]
    for r in report.get("runs", []):
        period = f"{r['period_start']} to {r['period_end']}"
        lines.append(
            f"{r['run_id']:<12} | {period:<23} | {r['payroll_employer_cost']:>14,.2f} | {r['ledger_500x_debits']:>14,.2f} | {r['difference']:>8,.2f} | {r['reconciliation_status']:<8}"
        )
    lines.append("=" * 98)
    lines.append(
        f"AUDIT SUMMARY: {report['matched_runs']}/{report['total_runs_audited']} months matched with max discrepancy of {report['max_discrepancy']:.4f} INR. Result: {report['status']}."
    )
    return "\n".join(lines)

