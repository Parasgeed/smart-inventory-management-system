from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.invoice_model import Invoice
from app.models.payment_model import Payment
from app.schemas.invoice_schema import InvoiceStatus
from app.schemas.payment_schema import PaymentCreate
from app.services.notification_service import create_notification_for_all_users


class PaymentService:
    @staticmethod
    def record_payment(
        db: Session,
        invoice_id: int,
        payment_data: PaymentCreate,
        org_id: int,
    ) -> Payment:
        invoice = (
            db.query(Invoice)
            .filter(
                Invoice.id == invoice_id,
                Invoice.organization_id == org_id,
            )
            .with_for_update()
            .first()
        )
        if not invoice:
            raise HTTPException(status_code=404, detail="Invoice not found")

        if invoice.status == InvoiceStatus.VOID.value:
            raise HTTPException(
                status_code=400, detail="Cannot record payments for a VOID invoice"
            )

        if invoice.status == InvoiceStatus.PAID.value:
            raise HTTPException(
                status_code=400, detail="Invoice is already fully paid"
            )

        if payment_data.amount <= 0:
            raise HTTPException(
                status_code=400,
                detail="Payment amount must be greater than zero",
            )

        if payment_data.amount > invoice.balance_due:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Payment amount ({payment_data.amount}) exceeds "
                    f"balance due ({invoice.balance_due})"
                ),
            )

        payment = Payment(
            organization_id=org_id,
            invoice_id=invoice.id,
            payment_reference=payment_data.payment_reference,
            payment_method=payment_data.payment_method.value,
            amount=payment_data.amount,
            notes=payment_data.notes,
        )
        db.add(payment)

        invoice.amount_paid += payment_data.amount
        invoice.balance_due -= payment_data.amount

        if invoice.balance_due == Decimal("0"):
            invoice.status = InvoiceStatus.PAID.value
            create_notification_for_all_users(
                db=db,
                organization_id=org_id,
                type="INVOICE_PAID",
                title="Invoice Paid",
                message=f"Invoice {invoice.invoice_number} has been fully paid.",
                reference_id=invoice.id,
            )
        else:
            invoice.status = InvoiceStatus.PARTIALLY_PAID.value

        db.commit()
        db.refresh(payment)
        return payment
