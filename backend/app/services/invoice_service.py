from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.invoice_model import Invoice, InvoiceItem
from app.models.sales_order_model import SalesOrder
from app.schemas.invoice_schema import InvoiceGenerateRequest, InvoiceStatus
from app.schemas.sales_order_schema import SalesOrderStatus
from app.services.notification_service import create_notification_for_all_users


class InvoiceService:
    @staticmethod
    def _generate_invoice_number(db: Session, org_id: int) -> str:
        latest_count = (
            db.query(Invoice)
            .filter(Invoice.organization_id == org_id)
            .count()
        )
        next_num = latest_count + 1
        candidate = f"INV-{next_num:06d}"
        while (
            db.query(Invoice.id)
            .filter(
                Invoice.organization_id == org_id,
                Invoice.invoice_number == candidate,
            )
            .first()
            is not None
        ):
            next_num += 1
            candidate = f"INV-{next_num:06d}"
        return candidate

    @staticmethod
    def generate_invoice_from_so(
        db: Session,
        request: InvoiceGenerateRequest,
        current_user_id: int,
        org_id: int,
    ) -> Invoice:
        so = (
            db.query(SalesOrder)
            .filter(
                SalesOrder.id == request.sales_order_id,
                SalesOrder.organization_id == org_id,
            )
            .first()
        )
        if not so:
            raise HTTPException(status_code=404, detail="Sales Order not found")

        if so.status not in [
            SalesOrderStatus.SHIPPED.value,
            SalesOrderStatus.COMPLETED.value,
        ]:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Cannot generate invoice for Sales Order in '{so.status}' status. "
                    "Must be SHIPPED."
                ),
            )

        existing_invoice = (
            db.query(Invoice)
            .filter(
                Invoice.sales_order_id == so.id,
                Invoice.organization_id == org_id,
            )
            .first()
        )
        if existing_invoice and existing_invoice.status != InvoiceStatus.VOID.value:
            raise HTTPException(
                status_code=400,
                detail="An active invoice already exists for this Sales Order",
            )

        invoice_number = InvoiceService._generate_invoice_number(db, org_id)

        subtotal = sum(
            (item.subtotal for item in so.sales_order_items), Decimal("0")
        )
        total_amount = subtotal

        invoice = Invoice(
            organization_id=org_id,
            invoice_number=invoice_number,
            sales_order_id=so.id,
            customer_id=so.customer_id,
            subtotal=subtotal,
            tax_amount=Decimal("0"),
            discount_amount=Decimal("0"),
            shipping_charge=Decimal("0"),
            total_amount=total_amount,
            amount_paid=Decimal("0"),
            balance_due=total_amount,
            notes=request.notes,
            terms_and_conditions=request.terms_and_conditions,
            status=InvoiceStatus.DRAFT.value,
            created_by=current_user_id,
        )
        db.add(invoice)
        db.flush()

        for item in so.sales_order_items:
            inv_item = InvoiceItem(
                organization_id=org_id,
                invoice_id=invoice.id,
                product_id=item.product_id,
                quantity=item.quantity,
                unit_price=item.unit_price,
                discount=Decimal("0"),
                tax=Decimal("0"),
                subtotal=item.subtotal,
            )
            db.add(inv_item)

        db.flush()
        create_notification_for_all_users(
            db=db,
            organization_id=org_id,
            type="INVOICE_CREATED",
            title="Invoice Created",
            message=f"Invoice {invoice.invoice_number} has been created for Sales Order #{so.id}.",
            reference_id=invoice.id,
        )
        db.commit()
        db.refresh(invoice)
        return invoice

    @staticmethod
    def send_invoice(db: Session, invoice_id: int, org_id: int) -> Invoice:
        invoice = InvoiceService.get_invoice(db, invoice_id, org_id=org_id)

        if invoice.status != InvoiceStatus.DRAFT.value:
            raise HTTPException(
                status_code=400, detail="Only DRAFT invoices can be sent"
            )

        invoice.status = InvoiceStatus.SENT.value
        db.commit()
        db.refresh(invoice)
        return invoice

    @staticmethod
    def void_invoice(db: Session, invoice_id: int, org_id: int) -> Invoice:
        invoice = InvoiceService.get_invoice(db, invoice_id, org_id=org_id)

        if invoice.status == InvoiceStatus.PAID.value:
            raise HTTPException(
                status_code=400, detail="Cannot void a PAID invoice"
            )

        invoice.status = InvoiceStatus.VOID.value
        db.commit()
        db.refresh(invoice)
        return invoice

    @staticmethod
    def get_invoice(db: Session, invoice_id: int, org_id: int) -> Invoice:
        invoice = (
            db.query(Invoice)
            .filter(
                Invoice.id == invoice_id,
                Invoice.organization_id == org_id,
            )
            .first()
        )
        if not invoice:
            raise HTTPException(status_code=404, detail="Invoice not found")
        return invoice
