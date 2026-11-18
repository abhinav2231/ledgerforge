"""FastAPI router for clients, customer invoices, payments, and receivables."""

from datetime import date
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Client, Invoice
from app.services.invoice_service import (
    cancel_invoice,
    create_invoice,
    ensure_invoices_seeded,
    get_receivables_report,
    record_invoice_payment,
    send_invoice,
    serialize_invoice,
)

router = APIRouter(tags=["Invoices & Receivables"])


class InvoiceLineInput(BaseModel):
    description: str
    quantity: float = 1.0
    unit_price: float
    revenue_account: int = 4001


class InvoiceCreatePayload(BaseModel):
    client_id: str
    invoice_date: date
    due_date: Optional[date] = None
    gst_rate_percent: float = 18.0
    service_line_account: int = 4001
    status: str = "DRAFT"
    po_number: Optional[str] = None
    items: List[InvoiceLineInput]


class PaymentCreatePayload(BaseModel):
    amount: float
    payment_date: Optional[date] = None
    payment_mode: str = "NEFT"
    reference_no: Optional[str] = None


@router.get("/clients")
def list_clients(db: Session = Depends(get_db)):
    ensure_invoices_seeded(db)
    clients = db.query(Client).order_by(Client.client_id).all()
    return [
        {
            "client_id": c.client_id,
            "client_name": c.client_name,
            "industry": c.industry,
            "city": c.city,
            "payment_terms_days": c.payment_terms_days,
            "primary_service_line": c.primary_service_line,
            "is_active": c.is_active,
        }
        for c in clients
    ]


@router.get("/invoices")
def list_invoices(
    status: Optional[str] = Query(None),
    client_id: Optional[str] = Query(None),
    skip: int = Query(0, ge=0, description="Pagination offset"),
    limit: int = Query(100, ge=1, le=1000, description="Pagination page size"),
    db: Session = Depends(get_db),
):
    ensure_invoices_seeded(db)
    q = db.query(Invoice)
    if status:
        q = q.filter(Invoice.status == status.strip().upper())
    if client_id:
        q = q.filter(Invoice.client_id == client_id.strip())
    invs = q.order_by(Invoice.invoice_id).offset(skip).limit(limit).all()
    return [serialize_invoice(db, i) for i in invs]


@router.post("/invoices", status_code=201)
def create_new_invoice(payload: InvoiceCreatePayload, db: Session = Depends(get_db)):
    return create_invoice(
        db=db,
        client_id=payload.client_id,
        invoice_date=payload.invoice_date,
        due_date=payload.due_date,
        items=[it.model_dump() for it in payload.items],
        gst_rate_percent=payload.gst_rate_percent,
        service_line_account=payload.service_line_account,
        status=payload.status,
        po_number=payload.po_number,
    )


@router.post("/invoices/{invoice_id}/send")
def mark_invoice_sent(invoice_id: str, db: Session = Depends(get_db)):
    return send_invoice(db=db, invoice_id=invoice_id)


@router.post("/invoices/{invoice_id}/payments", status_code=201)
def pay_invoice(invoice_id: str, payload: PaymentCreatePayload, db: Session = Depends(get_db)):
    return record_invoice_payment(
        db=db,
        invoice_id=invoice_id,
        amount=payload.amount,
        payment_date=payload.payment_date,
        payment_mode=payload.payment_mode,
        reference_no=payload.reference_no,
    )


@router.post("/invoices/{invoice_id}/cancel")
def cancel_existing_invoice(
    invoice_id: str,
    reason: str = Query("Cancelled by finance"),
    db: Session = Depends(get_db),
):
    return cancel_invoice(db=db, invoice_id=invoice_id, reason=reason)


@router.get("/receivables")
def get_open_receivables(db: Session = Depends(get_db)):
    return get_receivables_report(db=db)

