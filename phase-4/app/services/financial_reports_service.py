"""Financial Reports Engine for LedgerForge OS.

Generates the core executive financial statements:
1. Trial Balance (leaf accounts only, debits = credits)
2. Profit & Loss Statement (Income vs Expenses, Net Profit)
3. Balance Sheet (Assets = Liabilities + Equity + Current Period Profit)
"""

import os
import csv
from typing import Any, Dict, List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import ChartOfAccount, JournalEntry, JournalLine
from app.services.cache_service import get_or_set_cache


def generate_trial_balance(
    db: Session,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    as_of_date: Optional[str] = None,
    use_cache: bool = True,
) -> Dict[str, Any]:
    """Generate Trial Balance report.
    
    Rules:
    - Only leaf accounts (is_group == 'N') are included to avoid double-counting parent group headers.
    - Only POSTED journal entries are included.
    - Computes debit_balance (max(0, debit - credit)) and credit_balance (max(0, credit - debit)).
    - Enforces Total Debits == Total Credits and Total Debit Balance == Total Credit Balance (difference = 0.00).
    """
    if use_cache:
        cache_key = f"tb:{start_date or ''}:{end_date or ''}:{as_of_date or 'ALL'}"
        val, hit = get_or_set_cache(
            cache_key,
            lambda: generate_trial_balance(db, start_date=start_date, end_date=end_date, as_of_date=as_of_date, use_cache=False),
        )
        return {**val, "cache_hit": hit}
    query = (
        db.query(
            ChartOfAccount.account_code,
            ChartOfAccount.account_name,
            ChartOfAccount.account_type,
            ChartOfAccount.normal_balance,
            func.coalesce(func.sum(JournalLine.debit), 0.0).label("total_debit"),
            func.coalesce(func.sum(JournalLine.credit), 0.0).label("total_credit"),
        )
        .join(JournalLine, ChartOfAccount.account_code == JournalLine.account_code)
        .join(JournalEntry, JournalLine.entry_id == JournalEntry.entry_id)
        .filter(ChartOfAccount.is_group == "N")
        .filter(JournalEntry.status == "POSTED")
    )

    if start_date and end_date:
        query = query.filter(JournalEntry.entry_date.between(start_date, end_date))
    elif as_of_date:
        query = query.filter(JournalEntry.entry_date <= as_of_date)

    query = query.group_by(
        ChartOfAccount.account_code,
        ChartOfAccount.account_name,
        ChartOfAccount.account_type,
        ChartOfAccount.normal_balance,
    ).order_by(ChartOfAccount.account_code)

    rows = query.all()

    accounts_data: List[Dict[str, Any]] = []
    total_raw_debit = 0.0
    total_raw_credit = 0.0
    total_debit_balance = 0.0
    total_credit_balance = 0.0

    for row in rows:
        code = row.account_code
        name = row.account_name
        acct_type = row.account_type
        normal_bal = getattr(row, "normal_balance", None) or getattr(row, "normal_side", "DEBIT")
        dr = round(float(row.total_debit or 0.0), 2)
        cr = round(float(row.total_credit or 0.0), 2)

        dr_bal = round(max(0.0, dr - cr), 2)
        cr_bal = round(max(0.0, cr - dr), 2)

        accounts_data.append({
            "account_code": code,
            "account_name": name,
            "account_type": acct_type,
            "normal_balance": normal_bal,
            "total_debit": dr,
            "total_credit": cr,
            "debit_balance": dr_bal,
            "credit_balance": cr_bal,
        })

        total_raw_debit += dr
        total_raw_credit += cr
        total_debit_balance += dr_bal
        total_credit_balance += cr_bal

    total_raw_debit = round(total_raw_debit, 2)
    total_raw_credit = round(total_raw_credit, 2)
    total_debit_balance = round(total_debit_balance, 2)
    total_credit_balance = round(total_credit_balance, 2)

    diff = round(abs(total_debit_balance - total_credit_balance), 2)
    is_balanced = (diff == 0.0)

    return {
        "start_date": start_date,
        "end_date": end_date,
        "as_of_date": as_of_date,
        "accounts_count": len(accounts_data),
        "accounts": accounts_data,
        "total_debit": total_raw_debit,
        "total_credit": total_raw_credit,
        "total_debit_balance": total_debit_balance,
        "total_credit_balance": total_credit_balance,
        "difference": diff,
        "is_balanced": is_balanced,
    }


def export_trial_balance_csv(
    db: Session,
    filepath: str = "my_trial_balance.csv",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    as_of_date: Optional[str] = None,
) -> str:
    """Export leaf account debit/credit totals to CSV for Validation Vault verification."""
    tb = generate_trial_balance(db=db, start_date=start_date, end_date=end_date, as_of_date=as_of_date)
    
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["account_code", "debit", "credit"])
        for item in tb["accounts"]:
            writer.writerow([item["account_code"], f"{item['total_debit']:.2f}", f"{item['total_credit']:.2f}"])
            
    return os.path.abspath(filepath)


def generate_profit_and_loss(
    db: Session,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    financial_year: Optional[str] = None,
) -> Dict[str, Any]:
    """Generate Profit & Loss (Income Statement) report.
    
    Rules:
    - Only leaf accounts (is_group == 'N') are included.
    - Only POSTED journal entries are included.
    - Revenue (INCOME): Normal credit balance -> net = sum(credit - debit).
    - Expenses (EXPENSE): Normal debit balance -> net = sum(debit - credit).
    - Net Profit = Net Revenue - Total Expenses.
    """
    query = (
        db.query(
            ChartOfAccount.account_code,
            ChartOfAccount.account_name,
            ChartOfAccount.account_type,
            func.coalesce(func.sum(JournalLine.debit), 0.0).label("total_debit"),
            func.coalesce(func.sum(JournalLine.credit), 0.0).label("total_credit"),
        )
        .join(JournalLine, ChartOfAccount.account_code == JournalLine.account_code)
        .join(JournalEntry, JournalLine.entry_id == JournalEntry.entry_id)
        .filter(ChartOfAccount.is_group == "N")
        .filter(ChartOfAccount.account_type.in_(["INCOME", "EXPENSE"]))
        .filter(JournalEntry.status == "POSTED")
    )

    if start_date and end_date:
        query = query.filter(JournalEntry.entry_date.between(start_date, end_date))
    if financial_year:
        query = query.filter(JournalEntry.financial_year == financial_year)

    query = query.group_by(
        ChartOfAccount.account_code,
        ChartOfAccount.account_name,
        ChartOfAccount.account_type,
    ).order_by(ChartOfAccount.account_code)

    rows = query.all()

    income_accounts: List[Dict[str, Any]] = []
    expense_accounts: List[Dict[str, Any]] = []
    total_revenue = 0.0
    total_expenses = 0.0

    for row in rows:
        dr = round(float(row.total_debit or 0.0), 2)
        cr = round(float(row.total_credit or 0.0), 2)

        if row.account_type == "INCOME":
            net = round(cr - dr, 2)
            income_accounts.append({
                "account_code": row.account_code,
                "account_name": row.account_name,
                "total_debit": dr,
                "total_credit": cr,
                "net_amount": net,
            })
            total_revenue += net
        elif row.account_type == "EXPENSE":
            net = round(dr - cr, 2)
            expense_accounts.append({
                "account_code": row.account_code,
                "account_name": row.account_name,
                "total_debit": dr,
                "total_credit": cr,
                "net_amount": net,
            })
            total_expenses += net

    total_revenue = round(total_revenue, 2)
    total_expenses = round(total_expenses, 2)
    net_profit = round(total_revenue - total_expenses, 2)

    return {
        "start_date": start_date,
        "end_date": end_date,
        "financial_year": financial_year,
        "total_revenue": total_revenue,
        "total_expenses": total_expenses,
        "net_profit": net_profit,
        "is_profitable": (net_profit > 0.0),
        "income_accounts": income_accounts,
        "expense_accounts": expense_accounts,
    }


def generate_balance_sheet(
    db: Session,
    as_of_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Generate Balance Sheet report.
    
    Rules:
    - Only leaf accounts (is_group == 'N') are included.
    - Only POSTED journal entries are included.
    - Assets (ASSET): Normal debit balance -> net = sum(debit - credit).
    - Liabilities (LIABILITY): Normal credit balance -> net = sum(credit - debit).
    - Equity (EQUITY): Normal credit balance -> net = sum(credit - debit).
    - Current Period Profit: Net Profit from P&L as of the same date.
    - Total Liabilities & Equity = Total Liabilities + Total Equity + Current Period Profit.
    - Accounting Equation: Assets == Liabilities + Equity + Current Period Profit (difference = 0.00).
    """
    query = (
        db.query(
            ChartOfAccount.account_code,
            ChartOfAccount.account_name,
            ChartOfAccount.account_type,
            func.coalesce(func.sum(JournalLine.debit), 0.0).label("total_debit"),
            func.coalesce(func.sum(JournalLine.credit), 0.0).label("total_credit"),
        )
        .join(JournalLine, ChartOfAccount.account_code == JournalLine.account_code)
        .join(JournalEntry, JournalLine.entry_id == JournalEntry.entry_id)
        .filter(ChartOfAccount.is_group == "N")
        .filter(ChartOfAccount.account_type.in_(["ASSET", "LIABILITY", "EQUITY"]))
        .filter(JournalEntry.status == "POSTED")
    )

    if as_of_date:
        query = query.filter(JournalEntry.entry_date <= as_of_date)

    query = query.group_by(
        ChartOfAccount.account_code,
        ChartOfAccount.account_name,
        ChartOfAccount.account_type,
    ).order_by(ChartOfAccount.account_code)

    rows = query.all()

    asset_accounts: List[Dict[str, Any]] = []
    liability_accounts: List[Dict[str, Any]] = []
    equity_accounts: List[Dict[str, Any]] = []

    total_assets = 0.0
    total_liabilities = 0.0
    total_equity = 0.0

    for row in rows:
        dr = round(float(row.total_debit or 0.0), 2)
        cr = round(float(row.total_credit or 0.0), 2)

        if row.account_type == "ASSET":
            net = round(dr - cr, 2)
            asset_accounts.append({
                "account_code": row.account_code,
                "account_name": row.account_name,
                "total_debit": dr,
                "total_credit": cr,
                "net_amount": net,
            })
            total_assets += net
        elif row.account_type == "LIABILITY":
            net = round(cr - dr, 2)
            liability_accounts.append({
                "account_code": row.account_code,
                "account_name": row.account_name,
                "total_debit": dr,
                "total_credit": cr,
                "net_amount": net,
            })
            total_liabilities += net
        elif row.account_type == "EQUITY":
            net = round(cr - dr, 2)
            equity_accounts.append({
                "account_code": row.account_code,
                "account_name": row.account_name,
                "total_debit": dr,
                "total_credit": cr,
                "net_amount": net,
            })
            total_equity += net

    pnl = generate_profit_and_loss(db=db, end_date=as_of_date)
    current_period_profit = pnl["net_profit"]

    total_assets = round(total_assets, 2)
    total_liabilities = round(total_liabilities, 2)
    total_equity = round(total_equity, 2)
    current_period_profit = round(current_period_profit, 2)

    total_liabilities_and_equity = round(total_liabilities + total_equity + current_period_profit, 2)
    diff = round(abs(total_assets - total_liabilities_and_equity), 2)
    is_balanced = (diff == 0.0)

    return {
        "as_of_date": as_of_date,
        "total_assets": total_assets,
        "total_liabilities": total_liabilities,
        "total_equity": total_equity,
        "current_period_profit": current_period_profit,
        "total_liabilities_and_equity": total_liabilities_and_equity,
        "difference": diff,
        "is_balanced": is_balanced,
        "asset_accounts": asset_accounts,
        "liability_accounts": liability_accounts,
        "equity_accounts": equity_accounts,
    }


def format_day15_financial_statements_evidence(db: Session) -> str:
    """Format complete Day 15 Financial Story text report."""
    tb = generate_trial_balance(db=db)
    pnl = generate_profit_and_loss(db=db)
    bs = generate_balance_sheet(db=db)

    lines = [
        "=" * 90,
        "AURA WORKFORCE OS (LEDGERFORGE OS) — CORE FINANCIAL STATEMENTS (PHASES 2 & 3 RECONCILIATION)",
        "=" * 90,
        "",
        "1. TRIAL BALANCE SUMMARY",
        "-" * 90,
        f"Active Leaf Accounts Analyzed : {tb['accounts_count']}",
        f"Total Ledger Debits          : Rs. {tb['total_debit']:,.2f}",
        f"Total Ledger Credits         : Rs. {tb['total_credit']:,.2f}",
        f"Total Net Debit Balances     : Rs. {tb['total_debit_balance']:,.2f}",
        f"Total Net Credit Balances    : Rs. {tb['total_credit_balance']:,.2f}",
        f"Trial Balance Discrepancy    : Rs. {tb['difference']:.2f}",
        f"Trial Balance In Balance     : {'YES (Balanced)' if tb['is_balanced'] else 'NO (Unbalanced)'}",
        "",
        "2. PROFIT & LOSS STATEMENT (INCOME STATEMENT)",
        "-" * 90,
        f"Gross Operating Revenue      : Rs. {pnl['total_revenue']:,.2f}",
        f"Total Operating Expenses     : Rs. {pnl['total_expenses']:,.2f}",
        f"Net Operating Profit         : Rs. {pnl['net_profit']:,.2f}",
        f"Company Profitable           : {'YES' if pnl['is_profitable'] else 'NO'}",
        "",
        "Revenue Breakdown by Account:",
    ]
    for r in pnl["income_accounts"]:
        lines.append(f"  [{r['account_code']}] {r['account_name']:<40} : Rs. {r['net_amount']:>15,.2f}")

    lines.append("")
    lines.append("Top Expense Accounts:")
    for e in sorted(pnl["expense_accounts"], key=lambda x: x["net_amount"], reverse=True)[:6]:
        lines.append(f"  [{e['account_code']}] {e['account_name']:<40} : Rs. {e['net_amount']:>15,.2f}")

    lines.extend([
        "",
        "3. BALANCE SHEET",
        "-" * 90,
        f"Total Assets                 : Rs. {bs['total_assets']:,.2f}",
        f"Total Liabilities            : Rs. {bs['total_liabilities']:,.2f}",
        f"Total Shareholder Equity     : Rs. {bs['total_equity']:,.2f}",
        f"Current Period Profit (P&L)  : Rs. {bs['current_period_profit']:,.2f}",
        f"Total Liabilities + Equity   : Rs. {bs['total_liabilities_and_equity']:,.2f}",
        f"Balance Sheet Difference     : Rs. {bs['difference']:.2f}",
        f"Fundamental Equation Holds   : {'YES (Balanced to 0.00)' if bs['is_balanced'] else 'NO'}",
        "",
        "Asset Accounts:",
    ])
    for a in bs["asset_accounts"]:
        lines.append(f"  [{a['account_code']}] {a['account_name']:<40} : Rs. {a['net_amount']:>15,.2f}")

    lines.append("")
    lines.append("Liability Accounts:")
    for l in bs["liability_accounts"]:
        lines.append(f"  [{l['account_code']}] {l['account_name']:<40} : Rs. {l['net_amount']:>15,.2f}")

    lines.append("")
    lines.append("Equity Accounts:")
    for eq in bs["equity_accounts"]:
        lines.append(f"  [{eq['account_code']}] {eq['account_name']:<40} : Rs. {eq['net_amount']:>15,.2f}")

    lines.extend([
        "",
        "=" * 90,
        "DEPARTMENTAL PROFITABILITY ANALYSIS WITHOUT CODE (MANAGEMENT ACCOUNTING NOTE)",
        "=" * 90,
        "Question: Can we compute true departmental net profit using the existing ledger lines?",
        "",
        "Answer & Architectural Analysis:",
        "1. Expense Visibility: Direct staff salaries (5001-5005) and vendor bills (5101-5301)",
        "   record 'cost_center_department_id' on every journal line, providing granular",
        "   cost attribution by engineering, sales, and operations departments.",
        "",
        "2. Revenue Gap: Operating revenue (4001-4003) is recorded at the client/invoice level",
        "   without attributing which specific service or delivery department generated the income.",
        "",
        "3. Shared Corporate Overhead: Central departments like D00 (Executive Management),",
        "   D09 (IT Infrastructure), and HR provide shared support across the organization.",
        "   To determine departmental net profit without distorting unit economics, an allocation key",
        "   (e.g., headcount percentage, square footage, or billable hour ratio) is required.",
        "",
        "Recommendation for Phase 4: Tag customer invoices with the originating delivery department",
        "and implement activity-based costing (ABC) apportionment for shared overheads.",
        "=" * 90,
    ])

    return "\n".join(lines)


def get_trial_balance(db: Session, as_of: Optional[str] = None, use_cache: bool = True) -> Dict[str, Any]:
    """Convenience alias for benchmark and API callers."""
    return generate_trial_balance(db=db, as_of_date=as_of, use_cache=use_cache)


def get_profit_and_loss(db: Session, start_date: Optional[str] = None, end_date: Optional[str] = None, financial_year: Optional[str] = None, use_cache: bool = True) -> Dict[str, Any]:
    """Convenience alias for benchmark and API callers."""
    return generate_profit_and_loss(db=db, start_date=start_date, end_date=end_date, financial_year=financial_year)


def get_balance_sheet(db: Session, as_of_date: Optional[str] = None, use_cache: bool = True) -> Dict[str, Any]:
    """Convenience alias for benchmark and API callers."""
    return generate_balance_sheet(db=db, as_of_date=as_of_date)

