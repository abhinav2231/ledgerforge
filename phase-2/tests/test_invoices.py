"""Tests for clients, invoices, GST, payments, and accounts receivable reconciliation."""

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Invoice, InvoiceItem, InvoicePayment, JournalEntry, JournalLine
from app.services.invoice_service import (
    ensure_invoices_seeded,
    format_receivables_table,
    get_receivables_report,
)
from app.services.ledger_service import account_balance

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_and_seed_invoices_and_ledger():
    """Ensure clean official state before and after tests so exports match official reference data."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_invoices_seeded(db)
    finally:
        db.close()


def test_draft_and_cancelled_invoices_never_post():
    """Draft and cancelled invoices must never post to the general ledger."""
    db = SessionLocal()
    try:
        je_before = db.query(JournalEntry).count()
        ar_before = account_balance(db, 1100)["balance"]

        # 1. Create a DRAFT invoice via API
        res_draft = client.post(
            "/invoices",
            json={
                "client_id": "CL-001",
                "invoice_date": "2025-09-15",
                "status": "DRAFT",
                "gst_rate_percent": 18.0,
                "service_line_account": 4001,
                "items": [{"description": "Draft consulting work", "quantity": 1, "unit_price": 100000.0}],
            },
        )
        assert res_draft.status_code == 201
        draft_inv = res_draft.json()
        assert draft_inv["status"] == "DRAFT"
        assert draft_inv["ledger_entry_id"] is None
        assert db.query(JournalEntry).count() == je_before
        assert account_balance(db, 1100)["balance"] == ar_before

        # 2. Cancel the DRAFT invoice -> still zero ledger postings
        res_cancel = client.post(f"/invoices/{draft_inv['invoice_id']}/cancel")
        assert res_cancel.status_code == 200
        assert res_cancel.json()["status"] == "CANCELLED"
        assert res_cancel.json()["balance_due"] == 0.0
        assert db.query(JournalEntry).count() == je_before
        assert account_balance(db, 1100)["balance"] == ar_before

        # Clean up test invoice rows
        db.query(InvoiceItem).filter(InvoiceItem.invoice_id == draft_inv["invoice_id"]).delete()
        db.query(Invoice).filter(Invoice.invoice_id == draft_inv["invoice_id"]).delete()
        db.commit()
    finally:
        db.close()


def test_send_invoice_and_partial_and_full_payments_reconcile_with_ledger():
    """Verify sending invoices and recording payments reconciles Accounts Receivable with the ledger."""
    db = SessionLocal()
    try:
        ar_initial = account_balance(db, 1100)["balance"]

        # 1. Create DRAFT invoice for 1,00,000 + 18% GST = 1,18,000
        res_create = client.post(
            "/invoices",
            json={
                "client_id": "CL-002",
                "invoice_date": "2025-09-20",
                "status": "DRAFT",
                "gst_rate_percent": 18.0,
                "service_line_account": 4001,
                "items": [{"description": "Platform development", "quantity": 1, "unit_price": 100000.0}],
            },
        )
        inv_id = res_create.json()["invoice_id"]

        # 2. Send invoice -> posts +1,18,000 to Account 1100
        res_send = client.post(f"/invoices/{inv_id}/send")
        assert res_send.status_code == 200
        sent_data = res_send.json()
        assert sent_data["status"] == "SENT"
        assert sent_data["total_amount"] == 118000.0
        assert sent_data["balance_due"] == 118000.0
        assert sent_data["ledger_entry_id"] is not None
        assert round(account_balance(db, 1100)["balance"] - ar_initial, 2) == 118000.0

        # 3. Record partial payment of 50,000 -> reduces balance_due to 68,000 and status to PARTIALLY_PAID
        res_pay1 = client.post(
            f"/invoices/{inv_id}/payments",
            json={"amount": 50000.0, "payment_date": "2025-09-25", "payment_mode": "NEFT"},
        )
        assert res_pay1.status_code == 201
        p1 = res_pay1.json()
        assert p1["invoice_status"] == "PARTIALLY_PAID"
        assert p1["balance_due"] == 68000.0
        assert round(account_balance(db, 1100)["balance"] - ar_initial, 2) == 68000.0

        # Verify Accounts Receivable reconciliation still holds mid-flight
        rec_mid = get_receivables_report(db)
        assert rec_mid["reconciled"] is True

        # 4. Record remaining payment of 68,000 -> balance_due = 0.0, status = PAID
        res_pay2 = client.post(
            f"/invoices/{inv_id}/payments",
            json={"amount": 68000.0, "payment_date": "2025-09-28", "payment_mode": "RTGS"},
        )
        assert res_pay2.status_code == 201
        p2 = res_pay2.json()
        assert p2["invoice_status"] == "PAID"
        assert p2["balance_due"] == 0.0
        assert round(account_balance(db, 1100)["balance"], 2) == round(ar_initial, 2)

        # Clean up test records
        for je_id in [sent_data["ledger_entry_id"], p1["ledger_entry_id"], p2["ledger_entry_id"]]:
            db.query(JournalLine).filter(JournalLine.entry_id == je_id).delete()
            db.query(JournalEntry).filter(JournalEntry.entry_id == je_id).delete()
        db.query(InvoicePayment).filter(InvoicePayment.invoice_id == inv_id).delete()
        db.query(InvoiceItem).filter(InvoiceItem.invoice_id == inv_id).delete()
        db.query(Invoice).filter(Invoice.invoice_id == inv_id).delete()
        db.commit()
    finally:
        db.close()


def test_receivables_list_for_three_clients_and_check3_reconciliation():
    """Verify receivables report for clients and ensure reconciliation matches Account 1100."""
    res = client.get("/receivables")
    assert res.status_code == 200
    report = res.json()

    # Integrity Check: Ledger 1100 balance == Open invoices (SENT, OVERDUE, PARTIALLY_PAID)
    assert report["reconciled"] is True
    assert report["reconciliation_difference"] == 0.0
    assert report["open_invoices_count"] == 62
    assert report["total_open_receivables"] == 139394278.00
    assert report["ledger_account_1100_balance"] == 139394278.00

    # Verify 3 specific clients by hand from official reference data
    client_map = {c["client_id"]: c for c in report["clients"]}
    assert client_map["CL-001"]["open_invoices_count"] == 4
    assert client_map["CL-001"]["total_balance_due"] == 8447974.00

    assert client_map["CL-002"]["open_invoices_count"] == 6
    assert client_map["CL-002"]["total_balance_due"] == 17671562.00

    assert client_map["CL-003"]["open_invoices_count"] == 1
    assert client_map["CL-003"]["total_balance_due"] == 1260004.00

    # Save formatted receivables table for report documentation
    docs_dir = Path(__file__).resolve().parent.parent / "docs"
    docs_dir.mkdir(exist_ok=True)
    table_str = format_receivables_table(report)
    (docs_dir / "day10_receivables_list.txt").write_text(table_str, encoding="utf-8")
    (docs_dir / "receivables_list.txt").write_text(table_str, encoding="utf-8")
