from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthContext, get_current_membership, get_current_org_id
from app.auth.permissions import admin_required, require_roles
from app.database.database import get_db
from app.models.invoice_model import Invoice
from app.schemas.invoice_schema import InvoiceGenerateRequest, InvoiceResponse
from app.schemas.payment_schema import PaymentCreate, PaymentResponse
from app.services.invoice_service import InvoiceService
from app.services.payment_service import PaymentService

router = APIRouter(
    prefix="/invoices",
    tags=["Invoices"],
)


@router.post("/", response_model=InvoiceResponse)
def create_invoice(
    request: InvoiceGenerateRequest,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_roles("owner", "admin", "manager", "staff")),
):
    return InvoiceService.generate_invoice_from_so(
        db, request, ctx.user.id, org_id=ctx.organization_id
    )


@router.get("/", response_model=List[InvoiceResponse])
def get_invoices(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return (
        db.query(Invoice)
        .filter(Invoice.organization_id == org_id)
        .order_by(Invoice.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/{invoice_id}", response_model=InvoiceResponse)
def get_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return InvoiceService.get_invoice(db, invoice_id, org_id=org_id)


@router.put("/{invoice_id}", response_model=InvoiceResponse)
def update_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    admin_required(ctx)
    raise HTTPException(status_code=501, detail="Not implemented")


@router.delete("/{invoice_id}")
def delete_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    admin_required(ctx)
    invoice = InvoiceService.get_invoice(db, invoice_id, org_id=ctx.organization_id)
    db.delete(invoice)
    db.commit()
    return {"message": "Invoice deleted"}


@router.post("/{invoice_id}/send", response_model=InvoiceResponse)
def send_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_roles("owner", "admin", "manager", "staff")),
):
    return InvoiceService.send_invoice(db, invoice_id, org_id=ctx.organization_id)


@router.post("/{invoice_id}/record-payment", response_model=PaymentResponse)
def record_payment(
    invoice_id: int,
    payment_data: PaymentCreate,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_roles("owner", "admin", "manager")),
):
    return PaymentService.record_payment(
        db, invoice_id, payment_data, org_id=ctx.organization_id
    )


@router.post("/{invoice_id}/void", response_model=InvoiceResponse)
def void_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    admin_required(ctx)
    return InvoiceService.void_invoice(db, invoice_id, org_id=ctx.organization_id)


@router.get("/{invoice_id}/pdf")
def get_invoice_pdf(
    invoice_id: int,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    invoice = InvoiceService.get_invoice(db, invoice_id, org_id=org_id)
    return {"message": f"PDF generated for {invoice.invoice_number}"}
