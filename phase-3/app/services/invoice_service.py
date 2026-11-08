"""Client Invoicing, GST, Payments, and Accounts Receivable Reconciliation Service."""

from datetime import date, datetime, timedelta
from decimal import Decimal
import uuid
from typing import Any, Dict, List, Optional, Union

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Client, Invoice, InvoiceItem, InvoicePayment, JournalEntry
from app.services.ledger_service import (
    account_balance,
    create_journal_entry,
    ensure_ledger_seeded,
    find_csv_dir,
    reverse_journal_entry,
)
from app.services.payroll_engine import round_currency, to_decimal


OPEN_INVOICE_STATUSES = ("SENT", "OVERDUE", "PARTIALLY_PAID")


def ensure_invoices_seeded(db: Session) -> None:
    """Ensure clients, invoices, line items, payments, and ledger tables are seeded."""
    ensure_ledger_seeded(db)
    if db.query(Client).count() > 0 and db.query(Invoice).count() > 0:
        return

    from scripts.seed_loader import (
        load_table_clients,
        load_table_invoice_items,
        load_table_invoice_payments,
        load_table_invoices,
    )

    csv_dir = find_csv_dir()
    if db.query(Client).count() == 0:
        load_table_clients(csv_dir)
    if db.query(Invoice).count() == 0:
        load_table_invoices(csv_dir)
        load_table_invoice_items(csv_dir)
        load_table_invoice_payments(csv_dir)


def create_invoice(
    db: Session,
    client_id: str,
    invoice_date: Union[date, str],
    items: List[Dict[str, Any]],
    due_date: Optional[Union[date, str]] = None,
    gst_rate_percent: Union[float, Decimal, str] = 18.0,
    service_line_account: int = 4001,
    status: str = "DRAFT",
    po_number: Optional[str] = None,
    created_by: str = "U-0001",
) -> Dict[str, Any]:
    """Create a new customer invoice.

    Draft and cancelled invoices never post to the general ledger.
    If created with status 'SENT', the journal entry is posted immediately.
    """
    ensure_invoices_seeded(db)

    client = db.query(Client).filter(Client.client_id == client_id).first()
    if not client:
        raise HTTPException(status_code=404, detail=f"Client '{client_id}' not found.")

    if not items:
        raise HTTPException(status_code=400, detail="Invoice must contain at least one line item.")

    if isinstance(invoice_date, str):
        invoice_date = date.fromisoformat(invoice_date.split(" ")[0])
    if isinstance(due_date, str) and due_date:
        due_date = date.fromisoformat(due_date.split(" ")[0])
    elif not due_date:
        terms = client.payment_terms_days or 30
        due_date = invoice_date + timedelta(days=terms)

    init_status = status.strip().upper()
    if init_status not in ("DRAFT", "SENT", "CANCELLED"):
        raise HTTPException(status_code=400, detail=f"Invalid initial invoice status: '{init_status}'.")

    subtotal = Decimal("0.00")
    normalized_items = []
    for idx, item in enumerate(items, start=1):
        qty = to_decimal(item.get("quantity", 1))
        price = to_decimal(item["unit_price"])
        line_amt = round_currency(qty * price)
        rev_acc = int(item.get("revenue_account") or service_line_account)
        subtotal += line_amt
        normalized_items.append(
            {
                "line_no": idx,
                "description": item.get("description") or f"Service line {idx}",
                "quantity": float(qty),
                "unit_price": float(round_currency(price)),
                "amount": float(line_amt),
                "revenue_account": rev_acc,
            }
        )

    gst_rate = to_decimal(gst_rate_percent)
    gst_amount = round_currency(subtotal * gst_rate / Decimal("100.00"))
    total_amount = round_currency(subtotal + gst_amount)

    cnt = db.query(Invoice).count()
    inv_id = f"INV-{cnt + 1:05d}_{uuid.uuid4().hex[:4].upper()}"
    inv_num = f"INV/2025-26/{cnt + 1:04d}-{uuid.uuid4().hex[:3].upper()}"

    balance_due = Decimal("0.00") if init_status == "CANCELLED" else total_amount

    inv = Invoice(
        invoice_id=inv_id,
        invoice_number=inv_num,
        client_id=client_id,
        invoice_date=invoice_date,
        due_date=due_date,
        service_line_account=service_line_account,
        currency="INR",
        subtotal=float(subtotal),
        gst_rate_percent=float(gst_rate),
        gst_amount=float(gst_amount),
        total_amount=float(total_amount),
        amount_paid=0.0,
        balance_due=float(balance_due),
        status="DRAFT" if init_status == "SENT" else init_status,
        last_payment_date=None,
        po_number=po_number,
        carried_in_from_prior_period="N",
        created_by=created_by,
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ledger_entry_id=None,
    )
    db.add(inv)

    item_base = db.query(InvoiceItem).count()
    for i, ni in enumerate(normalized_items, start=1):
        db.add(
            InvoiceItem(
                invoice_item_id=f"II-{item_base + i:06d}_{uuid.uuid4().hex[:4].upper()}",
                invoice_id=inv_id,
                line_no=ni["line_no"],
                description=ni["description"],
                quantity=ni["quantity"],
                unit_price=ni["unit_price"],
                amount=ni["amount"],
                revenue_account=ni["revenue_account"],
            )
        )

    db.commit()
    db.refresh(inv)

    if init_status == "SENT":
        return send_invoice(db=db, invoice_id=inv_id, created_by=created_by)

    return serialize_invoice(db, inv)


def send_invoice(
    db: Session,
    invoice_id: str,
    created_by: str = "U-0001",
) -> Dict[str, Any]:
    """Transition a DRAFT invoice to SENT and post the journal entry to the general ledger.

    Double-entry posting:
    - Debit 1100 (Accounts Receivable) = total_amount
    - Credit 4xxx (Service Revenue) = subtotal
    - Credit 2200 (GST Output Payable) = gst_amount
    """
    ensure_invoices_seeded(db)
    inv = db.query(Invoice).filter(Invoice.invoice_id == invoice_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail=f"Invoice '{invoice_id}' not found.")

    if inv.status != "DRAFT":
        raise HTTPException(
            status_code=400,
            detail=f"Only a DRAFT invoice can be sent. Current status is '{inv.status}'.",
        )

    lines = [
        {
            "account_code": 1100,
            "debit": inv.total_amount,
            "credit": 0.0,
            "line_description": f"Receivable {inv.invoice_number}",
        },
        {
            "account_code": int(inv.service_line_account or 4001),
            "debit": 0.0,
            "credit": inv.subtotal,
            "line_description": f"Service revenue {inv.invoice_number}",
        },
    ]
    if round_currency(inv.gst_amount) > Decimal("0.00"):
        lines.append(
            {
                "account_code": 2200,
                "debit": 0.0,
                "credit": inv.gst_amount,
                "line_description": f"GST output {inv.invoice_number}",
            }
        )

    je = create_journal_entry(
        db=db,
        entry_date=inv.invoice_date,
        description=f"Customer invoice {inv.invoice_number}",
        lines=lines,
        source_type="INVOICE",
        source_id=inv.invoice_id,
        created_by=created_by,
    )

    inv.status = "SENT"
    inv.ledger_entry_id = je["entry_id"]
    db.commit()
    db.refresh(inv)
    return serialize_invoice(db, inv)


def record_invoice_payment(
    db: Session,
    invoice_id: str,
    amount: Union[float, Decimal, str],
    payment_date: Optional[Union[date, str]] = None,
    payment_mode: str = "NEFT",
    reference_no: Optional[str] = None,
    received_by: str = "U-0001",
) -> Dict[str, Any]:
    """Record a customer payment against an open invoice and post to the ledger.

    Double-entry posting:
    - Debit 1001 (Bank - Operating Account) = payment_amount
    - Credit 1100 (Accounts Receivable) = payment_amount
    """
    ensure_invoices_seeded(db)
    inv = db.query(Invoice).filter(Invoice.invoice_id == invoice_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail=f"Invoice '{invoice_id}' not found.")

    if inv.status in ("DRAFT", "CANCELLED"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot record payment for a {inv.status} invoice. Invoice must be SENT first.",
        )

    pay_amt = round_currency(to_decimal(amount))
    bal_due = round_currency(to_decimal(inv.balance_due))

    if pay_amt <= Decimal("0.00"):
        raise HTTPException(status_code=400, detail="Payment amount must be greater than zero.")
    if pay_amt > bal_due:
        raise HTTPException(
            status_code=400,
            detail=f"Payment amount ({pay_amt:.2f}) exceeds invoice balance due ({bal_due:.2f}).",
        )

    if isinstance(payment_date, str) and payment_date:
        p_date = date.fromisoformat(payment_date.split(" ")[0])
    elif isinstance(payment_date, date):
        p_date = payment_date
    else:
        p_date = date.today()

    pay_cnt = db.query(InvoicePayment).count()
    pay_id = f"PAY-{pay_cnt + 1:05d}_{uuid.uuid4().hex[:4].upper()}"
    ref = reference_no or f"UTR{uuid.uuid4().hex[:10].upper()}"

    je = create_journal_entry(
        db=db,
        entry_date=p_date,
        description=f"Customer receipt {inv.invoice_number} ({pay_id})",
        lines=[
            {
                "account_code": 1001,
                "debit": float(pay_amt),
                "credit": 0.0,
                "line_description": f"Receipt {inv.invoice_number} via {payment_mode}",
            },
            {
                "account_code": 1100,
                "debit": 0.0,
                "credit": float(pay_amt),
                "line_description": f"Clear receivable {inv.invoice_number}",
            },
        ],
        source_type="INVOICE_PAYMENT",
        source_id=pay_id,
        created_by=received_by,
    )

    payment = InvoicePayment(
        payment_id=pay_id,
        invoice_id=inv.invoice_id,
        payment_date=p_date,
        amount=float(pay_amt),
        payment_mode=payment_mode,
        reference_no=ref,
        received_by=received_by,
        ledger_entry_id=je["entry_id"],
    )
    db.add(payment)

    new_paid = round_currency(to_decimal(inv.amount_paid) + pay_amt)
    new_balance = round_currency(bal_due - pay_amt)
    inv.amount_paid = float(new_paid)
    inv.balance_due = float(new_balance)
    inv.last_payment_date = p_date
    inv.status = "PAID" if new_balance == Decimal("0.00") else "PARTIALLY_PAID"

    db.commit()
    db.refresh(inv)
    return {
        "payment_id": pay_id,
        "invoice_id": inv.invoice_id,
        "amount_paid_now": float(pay_amt),
        "total_amount_paid": inv.amount_paid,
        "balance_due": inv.balance_due,
        "invoice_status": inv.status,
        "ledger_entry_id": je["entry_id"],
    }


def cancel_invoice(
    db: Session,
    invoice_id: str,
    reason: str = "Cancelled by finance",
    created_by: str = "U-0001",
) -> Dict[str, Any]:
    """Cancel an invoice safely while maintaining ledger reconciliation.

    - DRAFT: sets status='CANCELLED' and balance_due=0.0 with no ledger entry.
    - SENT/OVERDUE (no payments): posts a reversing journal entry to zero out
      1100 Accounts Receivable, 4xxx Revenue, and 2200 GST Output, then sets status='CANCELLED' and balance_due=0.0.
    - Invoices with recorded payments cannot be cancelled directly.
    """
    ensure_invoices_seeded(db)
    inv = db.query(Invoice).filter(Invoice.invoice_id == invoice_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail=f"Invoice '{invoice_id}' not found.")

    if inv.status == "CANCELLED":
        return serialize_invoice(db, inv)

    if round_currency(inv.amount_paid) > Decimal("0.00"):
        raise HTTPException(
            status_code=400,
            detail="Cannot cancel an invoice that already has payments recorded.",
        )

    reversal_entry_id = None
    if inv.ledger_entry_id:
        rev = reverse_journal_entry(
            db=db,
            entry_id=inv.ledger_entry_id,
            reversal_date=inv.invoice_date,
            reason=f"Invoice {inv.invoice_number} cancelled: {reason}",
            created_by=created_by,
        )
        reversal_entry_id = rev["entry_id"]

    inv.status = "CANCELLED"
    inv.balance_due = 0.0
    db.commit()
    db.refresh(inv)

    data = serialize_invoice(db, inv)
    data["reversal_ledger_entry_id"] = reversal_entry_id
    return data


def serialize_invoice(db: Session, inv: Invoice) -> Dict[str, Any]:
    """Serialize an invoice model with its line items."""
    items = (
        db.query(InvoiceItem)
        .filter(InvoiceItem.invoice_id == inv.invoice_id)
        .order_by(InvoiceItem.line_no)
        .all()
    )
    return {
        "invoice_id": inv.invoice_id,
        "invoice_number": inv.invoice_number,
        "client_id": inv.client_id,
        "invoice_date": str(inv.invoice_date),
        "due_date": str(inv.due_date),
        "service_line_account": inv.service_line_account,
        "currency": inv.currency,
        "subtotal": round(inv.subtotal, 2),
        "gst_rate_percent": inv.gst_rate_percent,
        "gst_amount": round(inv.gst_amount, 2),
        "total_amount": round(inv.total_amount, 2),
        "amount_paid": round(inv.amount_paid, 2),
        "balance_due": round(inv.balance_due, 2),
        "status": inv.status,
        "last_payment_date": str(inv.last_payment_date) if inv.last_payment_date else None,
        "ledger_entry_id": inv.ledger_entry_id,
        "items": [
            {
                "invoice_item_id": it.invoice_item_id,
                "line_no": it.line_no,
                "description": it.description,
                "quantity": it.quantity,
                "unit_price": it.unit_price,
                "amount": it.amount,
                "revenue_account": it.revenue_account,
            }
            for it in items
        ],
    }


def get_receivables_report(db: Session) -> Dict[str, Any]:
    """Generate accounts receivable aging report grouped by client and reconciled against Account 1100."""
    ensure_invoices_seeded(db)
    clients = {c.client_id: c.client_name for c in db.query(Client).all()}
    open_invoices = (
        db.query(Invoice)
        .filter(Invoice.status.in_(OPEN_INVOICE_STATUSES))
        .order_by(Invoice.client_id, Invoice.invoice_date)
        .all()
    )

    by_client: Dict[str, Dict[str, Any]] = {}
    total_open = Decimal("0.00")

    for inv in open_invoices:
        bal = round_currency(to_decimal(inv.balance_due))
        total_open += bal
        cid = inv.client_id
        entry = by_client.setdefault(
            cid,
            {
                "client_id": cid,
                "client_name": clients.get(cid, cid),
                "open_invoices_count": 0,
                "total_invoiced": Decimal("0.00"),
                "total_paid": Decimal("0.00"),
                "total_balance_due": Decimal("0.00"),
                "invoices": [],
            },
        )
        entry["open_invoices_count"] += 1
        entry["total_invoiced"] += round_currency(to_decimal(inv.total_amount))
        entry["total_paid"] += round_currency(to_decimal(inv.amount_paid))
        entry["total_balance_due"] += bal
        entry["invoices"].append(
            {
                "invoice_id": inv.invoice_id,
                "invoice_number": inv.invoice_number,
                "invoice_date": str(inv.invoice_date),
                "due_date": str(inv.due_date),
                "status": inv.status,
                "total_amount": round(inv.total_amount, 2),
                "amount_paid": round(inv.amount_paid, 2),
                "balance_due": float(bal),
            }
        )

    client_list = []
    for cid in sorted(by_client.keys()):
        c = by_client[cid]
        client_list.append(
            {
                "client_id": c["client_id"],
                "client_name": c["client_name"],
                "open_invoices_count": c["open_invoices_count"],
                "total_invoiced": float(c["total_invoiced"]),
                "total_paid": float(c["total_paid"]),
                "total_balance_due": float(c["total_balance_due"]),
                "invoices": c["invoices"],
            }
        )

    ledger_1100 = account_balance(db, 1100)["balance"]
    diff = abs(float(total_open) - ledger_1100)

    return {
        "open_invoices_count": len(open_invoices),
        "clients_with_open_balance": len(client_list),
        "total_open_receivables": float(round_currency(total_open)),
        "ledger_account_1100_balance": round(ledger_1100, 2),
        "reconciliation_difference": round(diff, 2),
        "reconciled": diff < 0.01,
        "clients": client_list,
    }


def format_receivables_table(report: Dict[str, Any]) -> str:
    """Format the accounts receivable report as a formatted table."""
    lines = [
        "=" * 90,
        "ACCOUNTS RECEIVABLE RECONCILIATION & CLIENT OPEN BALANCES REPORT",
        "=" * 90,
        f"Ledger Account 1100 Balance : INR {report['ledger_account_1100_balance']:>15,.2f}",
        f"Open Invoices Total         : INR {report['total_open_receivables']:>15,.2f}  ({report['open_invoices_count']} open invoices)",
        f"Reconciliation Difference   : INR {report['reconciliation_difference']:>15,.2f}  [{'PASS - RECONCILED' if report['reconciled'] else 'MISMATCH'}]",
        "-" * 90,
        f"| {'Client ID':<10} | {'Client Name':<32} | {'Open Invs':>9} | {'Total Invoiced':>15} | {'Balance Due (INR)':>17} |",
        "-" * 90,
    ]
    for c in report["clients"]:
        lines.append(
            f"| {c['client_id']:<10} | {c['client_name'][:32]:<32} | {c['open_invoices_count']:>9} | {c['total_invoiced']:>15,.2f} | {c['total_balance_due']:>17,.2f} |"
        )
    lines.append("-" * 90)
    lines.append(
        f"| {'TOTAL':<10} | {'All Open Client Receivables':<32} | {report['open_invoices_count']:>9} | {'':>15} | {report['total_open_receivables']:>17,.2f} |"
    )
    lines.append("=" * 90)
    return "\n".join(lines)

