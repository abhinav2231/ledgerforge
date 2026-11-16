"""Vendor Expense Bills, Approval Controls, Duplicate Detection, and Spend Reconciliation Service."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional, Union
import uuid

import pandas as pd
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Expense, Vendor
from app.services.ledger_service import create_journal_entry, ensure_ledger_seeded, find_csv_dir
from app.services.payroll_engine import round_currency, to_decimal


def ensure_expenses_seeded(db: Session) -> None:
    """Ensure vendors, expenses, and ledger tables are populated."""
    ensure_ledger_seeded(db)
    if db.query(Vendor).count() > 0 and db.query(Expense).count() > 0:
        return

    from scripts.seed_loader import load_table_expenses, load_table_vendors

    csv_dir = find_csv_dir()
    if db.query(Vendor).count() == 0:
        load_table_vendors(csv_dir)
    if db.query(Expense).count() == 0:
        load_table_expenses(csv_dir)


def detect_duplicate_bill(
    db: Session,
    vendor_id: str,
    bill_reference: str,
    expense_date: date,
    total_amount: Decimal,
) -> Optional[Dict[str, Any]]:
    """Detect duplicate vendor bills based on reference or vendor/date/amount similarity.

    Flags a bill as a duplicate if a non-rejected bill for the same vendor has:
    1. The exact same bill_reference, OR
    2. The exact same total_amount on the same expense_date.
    """
    clean_ref = bill_reference.strip()
    existing_ref = (
        db.query(Expense)
        .filter(
            Expense.vendor_id == vendor_id,
            Expense.bill_reference == clean_ref,
            Expense.status != "REJECTED",
        )
        .first()
    )
    if existing_ref:
        return {
            "duplicate_type": "EXACT_BILL_REFERENCE",
            "existing_expense_id": existing_ref.expense_id,
            "vendor_id": vendor_id,
            "bill_reference": clean_ref,
            "message": f"Duplicate bill detected: Vendor '{vendor_id}' already has bill_reference '{clean_ref}' ({existing_ref.expense_id}).",
        }

    candidates = (
        db.query(Expense)
        .filter(
            Expense.vendor_id == vendor_id,
            Expense.expense_date == expense_date,
            Expense.status != "REJECTED",
        )
        .all()
    )
    for cand in candidates:
        if round_currency(cand.total_amount) == round_currency(total_amount):
            return {
                "duplicate_type": "SAME_VENDOR_DATE_AND_AMOUNT",
                "existing_expense_id": cand.expense_id,
                "vendor_id": vendor_id,
                "bill_reference": cand.bill_reference,
                "message": (
                    f"Likely duplicate bill detected: Vendor '{vendor_id}' already has a bill for "
                    f"INR {total_amount:.2f} on {expense_date} ({cand.expense_id}, ref '{cand.bill_reference}')."
                ),
            }

    return None


def submit_expense_bill(
    db: Session,
    vendor_id: str,
    bill_reference: str,
    expense_date: Union[date, str],
    amount_excl_gst: Union[float, Decimal, str],
    gst_rate_percent: Union[float, Decimal, str] = 18.0,
    category_account: Optional[int] = None,
    department_id: Optional[str] = "D09",
    description: Optional[str] = None,
    due_date: Optional[Union[date, str]] = None,
    submitted_by: str = "U-0001",
    allow_duplicate: bool = False,
) -> Dict[str, Any]:
    """Create a vendor bill in SUBMITTED status (does not post to the ledger until approved)."""
    ensure_expenses_seeded(db)

    vendor = db.query(Vendor).filter(Vendor.vendor_id == vendor_id).first()
    if not vendor:
        raise HTTPException(status_code=404, detail=f"Vendor '{vendor_id}' not found.")

    if isinstance(expense_date, str):
        expense_date = date.fromisoformat(expense_date.split(" ")[0])
    if isinstance(due_date, str) and due_date:
        due_date = date.fromisoformat(due_date.split(" ")[0])
    elif not due_date:
        due_date = expense_date + timedelta(days=int(vendor.payment_terms_days or 30))

    amt_excl = round_currency(to_decimal(amount_excl_gst))
    gst_rate = to_decimal(gst_rate_percent)
    gst_amt = round_currency(amt_excl * gst_rate / Decimal("100.00"))
    total_amt = round_currency(amt_excl + gst_amt)

    if amt_excl <= Decimal("0.00"):
        raise HTTPException(status_code=400, detail="Expense amount must be greater than zero.")

    if not allow_duplicate:
        dup = detect_duplicate_bill(db, vendor_id, bill_reference, expense_date, total_amt)
        if dup:
            raise HTTPException(status_code=409, detail=dup["message"])

    cat_acc = int(category_account or vendor.primary_expense_account or 5101)
    cnt = db.query(Expense).count()
    exp_id = f"EXP-{cnt + 1:05d}_{uuid.uuid4().hex[:4].upper()}"

    exp = Expense(
        expense_id=exp_id,
        expense_date=expense_date,
        category_account=cat_acc,
        vendor_id=vendor_id,
        bill_reference=bill_reference.strip(),
        description=description or f"Vendor bill {bill_reference}",
        department_id=department_id,
        amount_excl_gst=float(amt_excl),
        gst_rate_percent=float(gst_rate),
        gst_amount=float(gst_amt),
        total_amount=float(total_amt),
        due_date=due_date,
        paid_date=None,
        status="SUBMITTED",
        payment_mode=None,
        submitted_by=submitted_by.strip(),
        approved_by=None,
        ledger_entry_id=None,
        payment_ledger_entry_id=None,
    )
    db.add(exp)
    db.commit()
    db.refresh(exp)
    return serialize_expense(exp)


def approve_expense_bill(
    db: Session,
    expense_id: str,
    approved_by: str,
) -> Dict[str, Any]:
    """Approve a SUBMITTED bill, enforcing separation of duties, and post to the ledger.

    Double-entry posting:
    - Debit category_account (51xx) = amount_excl_gst (tagged with department_id)
    - Debit 1200 (GST Input Credit) = gst_amount (if > 0)
    - Credit 2001 (Accounts Payable) = total_amount
    """
    ensure_expenses_seeded(db)
    exp = db.query(Expense).filter(Expense.expense_id == expense_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail=f"Expense bill '{expense_id}' not found.")

    if exp.status != "SUBMITTED":
        raise HTTPException(
            status_code=400,
            detail=f"Only a SUBMITTED bill can be approved. Current status is '{exp.status}'.",
        )

    approver_clean = (approved_by or "").strip()
    if not approver_clean:
        raise HTTPException(status_code=400, detail="Approver user ID (approved_by) is required.")

    # Separation of duties check: Bill submitter cannot approve their own bill
    if approver_clean == (exp.submitted_by or "").strip():
        raise HTTPException(
            status_code=400,
            detail=(
                f"Separation of duties violation: Bill submitter '{exp.submitted_by}' "
                "cannot approve their own expense bill."
            ),
        )

    lines = [
        {
            "account_code": int(exp.category_account),
            "debit": round(exp.amount_excl_gst, 2),
            "credit": 0.0,
            "cost_center_department_id": exp.department_id,
            "line_description": exp.description or f"Expense bill {exp.bill_reference}",
        }
    ]
    if round_currency(exp.gst_amount) > Decimal("0.00"):
        lines.append(
            {
                "account_code": 1200,
                "debit": round(exp.gst_amount, 2),
                "credit": 0.0,
                "cost_center_department_id": None,
                "line_description": "GST input credit",
            }
        )
    lines.append(
        {
            "account_code": 2001,
            "debit": 0.0,
            "credit": round(exp.total_amount, 2),
            "cost_center_department_id": None,
            "line_description": f"Payable {exp.bill_reference}",
        }
    )

    je = create_journal_entry(
        db=db,
        entry_date=exp.expense_date,
        description=f"Expense bill {exp.bill_reference}",
        lines=lines,
        source_type="EXPENSE",
        source_id=exp.expense_id,
        created_by=approver_clean,
    )

    exp.status = "APPROVED"
    exp.approved_by = approver_clean
    exp.ledger_entry_id = je["entry_id"]
    db.commit()
    db.refresh(exp)
    return serialize_expense(exp)


def pay_expense_bill(
    db: Session,
    expense_id: str,
    paid_date: Optional[Union[date, str]] = None,
    payment_mode: str = "NEFT",
    paid_by: str = "U-0001",
) -> Dict[str, Any]:
    """Pay an APPROVED vendor bill and clear Accounts Payable (2001) without double-counting expense.

    Double-entry posting:
    - Debit 2001 (Accounts Payable) = total_amount
    - Credit 1001 (Bank - Operating Account) or 1002 (Petty Cash if CASH) = total_amount
    """
    ensure_expenses_seeded(db)
    exp = db.query(Expense).filter(Expense.expense_id == expense_id).first()
    if not exp:
        raise HTTPException(status_code=404, detail=f"Expense bill '{expense_id}' not found.")

    if exp.status == "SUBMITTED":
        raise HTTPException(
            status_code=400,
            detail="Payment refused: A vendor bill cannot be paid before approval (current status: SUBMITTED).",
        )
    if exp.status == "PAID":
        raise HTTPException(status_code=400, detail="Expense bill is already PAID.")
    if exp.status != "APPROVED":
        raise HTTPException(status_code=400, detail=f"Cannot pay bill in status '{exp.status}'.")

    if isinstance(paid_date, str) and paid_date:
        p_date = date.fromisoformat(paid_date.split(" ")[0])
    elif isinstance(paid_date, date):
        p_date = paid_date
    else:
        p_date = exp.due_date or exp.expense_date

    mode_clean = (payment_mode or "NEFT").strip().upper()
    bank_account = 1002 if mode_clean == "CASH" else 1001

    je = create_journal_entry(
        db=db,
        entry_date=p_date,
        description=f"Vendor payment {exp.bill_reference}",
        lines=[
            {
                "account_code": 2001,
                "debit": round(exp.total_amount, 2),
                "credit": 0.0,
                "cost_center_department_id": None,
                "line_description": f"Clear payable {exp.bill_reference}",
            },
            {
                "account_code": bank_account,
                "debit": 0.0,
                "credit": round(exp.total_amount, 2),
                "cost_center_department_id": None,
                "line_description": f"Payment {exp.bill_reference} via {mode_clean}",
            },
        ],
        source_type="EXPENSE_PAYMENT",
        source_id=exp.expense_id,
        created_by=paid_by,
    )

    exp.status = "PAID"
    exp.paid_date = p_date
    exp.payment_mode = mode_clean
    exp.payment_ledger_entry_id = je["entry_id"]
    db.commit()
    db.refresh(exp)
    return serialize_expense(exp)


def serialize_expense(exp: Expense) -> Dict[str, Any]:
    """Serialize an expense bill model."""
    return {
        "expense_id": exp.expense_id,
        "expense_date": str(exp.expense_date),
        "category_account": exp.category_account,
        "vendor_id": exp.vendor_id,
        "bill_reference": exp.bill_reference,
        "description": exp.description,
        "department_id": exp.department_id,
        "amount_excl_gst": round(exp.amount_excl_gst, 2),
        "gst_rate_percent": exp.gst_rate_percent,
        "gst_amount": round(exp.gst_amount, 2),
        "total_amount": round(exp.total_amount, 2),
        "due_date": str(exp.due_date) if exp.due_date else None,
        "paid_date": str(exp.paid_date) if exp.paid_date else None,
        "status": exp.status,
        "payment_mode": exp.payment_mode,
        "submitted_by": exp.submitted_by,
        "approved_by": exp.approved_by,
        "ledger_entry_id": exp.ledger_entry_id,
        "payment_ledger_entry_id": exp.payment_ledger_entry_id,
    }


def get_spend_report_and_reconciliation(db: Session) -> Dict[str, Any]:
    """Generate spend report by vendor and month, reconciled against official expenses.csv."""
    ensure_expenses_seeded(db)
    csv_dir = find_csv_dir()
    csv_df = pd.read_csv(csv_dir / "expenses.csv")
    csv_df["month"] = csv_df["expense_date"].astype(str).str.slice(0, 7)

    vendors = {v.vendor_id: v.vendor_name for v in db.query(Vendor).all()}
    db_expenses = db.query(Expense).all()

    db_by_month: Dict[str, Dict[str, Decimal]] = {}
    db_by_vendor: Dict[str, Dict[str, Any]] = {}

    for e in db_expenses:
        m_str = str(e.expense_date)[:7]
        m_entry = db_by_month.setdefault(
            m_str,
            {
                "count": Decimal("0"),
                "amount_excl_gst": Decimal("0.00"),
                "gst_amount": Decimal("0.00"),
                "total_amount": Decimal("0.00"),
            },
        )
        m_entry["count"] += 1
        m_entry["amount_excl_gst"] += round_currency(e.amount_excl_gst)
        m_entry["gst_amount"] += round_currency(e.gst_amount)
        m_entry["total_amount"] += round_currency(e.total_amount)

        v_entry = db_by_vendor.setdefault(
            e.vendor_id,
            {
                "vendor_id": e.vendor_id,
                "vendor_name": vendors.get(e.vendor_id, e.vendor_id),
                "bills_count": 0,
                "amount_excl_gst": Decimal("0.00"),
                "gst_amount": Decimal("0.00"),
                "total_amount": Decimal("0.00"),
            },
        )
        v_entry["bills_count"] += 1
        v_entry["amount_excl_gst"] += round_currency(e.amount_excl_gst)
        v_entry["gst_amount"] += round_currency(e.gst_amount)
        v_entry["total_amount"] += round_currency(e.total_amount)

    csv_monthly = (
        csv_df.groupby("month")[["amount_excl_gst", "gst_amount", "total_amount"]]
        .sum()
        .round(2)
    )
    csv_counts = csv_df.groupby("month")["expense_id"].count()

    monthly_comparison = []
    all_months = sorted(set(db_by_month.keys()) | set(csv_monthly.index))
    all_matched = True

    for m in all_months:
        db_m = db_by_month.get(
            m,
            {
                "count": Decimal("0"),
                "amount_excl_gst": Decimal("0.00"),
                "gst_amount": Decimal("0.00"),
                "total_amount": Decimal("0.00"),
            },
        )
        csv_tot = float(csv_monthly.loc[m, "total_amount"]) if m in csv_monthly.index else 0.0
        csv_excl = float(csv_monthly.loc[m, "amount_excl_gst"]) if m in csv_monthly.index else 0.0
        csv_gst = float(csv_monthly.loc[m, "gst_amount"]) if m in csv_monthly.index else 0.0
        csv_cnt = int(csv_counts.loc[m]) if m in csv_counts.index else 0

        db_tot = float(db_m["total_amount"])
        diff = round(abs(db_tot - csv_tot), 2)
        status = "MATCH" if diff < 0.01 and int(db_m["count"]) == csv_cnt else "MISMATCH"
        if status != "MATCH":
            all_matched = False

        monthly_comparison.append(
            {
                "month": m,
                "csv_bills": csv_cnt,
                "db_bills": int(db_m["count"]),
                "csv_amount_excl_gst": round(csv_excl, 2),
                "db_amount_excl_gst": float(db_m["amount_excl_gst"]),
                "csv_gst_amount": round(csv_gst, 2),
                "db_gst_amount": float(db_m["gst_amount"]),
                "csv_total_amount": round(csv_tot, 2),
                "db_total_amount": round(db_tot, 2),
                "difference": diff,
                "status": status,
            }
        )

    vendor_summary = [
        {
            "vendor_id": v["vendor_id"],
            "vendor_name": v["vendor_name"],
            "bills_count": v["bills_count"],
            "amount_excl_gst": float(v["amount_excl_gst"]),
            "gst_amount": float(v["gst_amount"]),
            "total_amount": float(v["total_amount"]),
        }
        for _, v in sorted(db_by_vendor.items())
    ]

    return {
        "total_bills": len(db_expenses),
        "all_months_match_csv": all_matched,
        "monthly_comparison": monthly_comparison,
        "by_vendor": vendor_summary,
    }


def format_monthly_expense_comparison_table(report: Dict[str, Any]) -> str:
    """Format the monthly spend comparison table."""
    lines = [
        "=" * 106,
        "MONTHLY VENDOR SPEND COMPARISON TABLE (DATABASE vs. OFFICIAL REFERENCE DATA)",
        "=" * 106,
        f"| {'Month':<8} | {'CSV Bills':>9} | {'DB Bills':>8} | {'CSV Excl GST':>15} | {'CSV GST':>13} | {'CSV Total (INR)':>16} | {'DB Total (INR)':>16} | {'Status':<8} |",
        "-" * 106,
    ]
    tot_csv = 0.0
    tot_db = 0.0
    tot_cnt = 0
    for row in report["monthly_comparison"]:
        tot_csv += row["csv_total_amount"]
        tot_db += row["db_total_amount"]
        tot_cnt += row["db_bills"]
        lines.append(
            f"| {row['month']:<8} | {row['csv_bills']:>9} | {row['db_bills']:>8} | "
            f"{row['csv_amount_excl_gst']:>15,.2f} | {row['csv_gst_amount']:>13,.2f} | "
            f"{row['csv_total_amount']:>16,.2f} | {row['db_total_amount']:>16,.2f} | {row['status']:<8} |"
        )
    lines.append("-" * 106)
    lines.append(
        f"| {'TOTAL':<8} | {tot_cnt:>9} | {tot_cnt:>8} | {'':>15} | {'':>13} | "
        f"{tot_csv:>16,.2f} | {tot_db:>16,.2f} | {'MATCH' if report['all_months_match_csv'] else 'MISMATCH':<8} |"
    )
    lines.append("=" * 106)
    return "\n".join(lines)

