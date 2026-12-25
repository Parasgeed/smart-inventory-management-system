from decimal import Decimal
import logging
import os
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
import razorpay
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthContext, get_current_org_id
from app.auth.permissions import require_roles
from app.database.database import get_db
from app.models.invoice_model import Invoice
from app.models.payment_model import Payment
from app.schemas.invoice_schema import InvoiceStatus
from app.schemas.payment_schema import (
    PaymentCreate,
    PaymentMethod,
    PaymentResponse,
    RazorpayOrderRequest,
    RazorpayVerifyRequest,
)
from app.services.payment_service import PaymentService

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/payments",
    tags=["Payments"],
)

razorpay_client = razorpay.Client(
    auth=(os.getenv("RAZORPAY_KEY_ID", ""), os.getenv("RAZORPAY_KEY_SECRET", ""))
)


@router.post("/razorpay/create-order")
def create_razorpay_order(
    request: RazorpayOrderRequest,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_roles("owner", "admin", "manager")),
):
    org_id = ctx.organization_id
    invoice = (
        db.query(Invoice)
        .filter(
            Invoice.id == request.invoice_id,
            Invoice.organization_id == org_id,
        )
        .first()
    )
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    if invoice.status in (InvoiceStatus.VOID.value, InvoiceStatus.PAID.value):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot create payment order for invoice in '{invoice.status}' status.",
        )

    amount_dec = Decimal(str(request.amount))
    if amount_dec <= Decimal("0"):
        raise HTTPException(
            status_code=400, detail="Payment amount must be greater than zero."
        )
    if amount_dec > invoice.balance_due:
        raise HTTPException(
            status_code=400,
            detail=f"Payment amount ({amount_dec}) exceeds balance due ({invoice.balance_due}).",
        )

    try:
        amount_in_paise = int((amount_dec * Decimal("100")).quantize(Decimal("1")))
        order_data = {
            "amount": amount_in_paise,
            "currency": "INR",
            "receipt": f"inv_{invoice.id}",
            "payment_capture": 1,
        }
        order = razorpay_client.order.create(data=order_data)
        return {
            "order_id": order["id"],
            "amount": order["amount"],
            "currency": order["currency"],
            "key_id": os.getenv("RAZORPAY_KEY_ID"),
        }
    except Exception as exc:
        logger.error("Razorpay order creation failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=500, detail="Unable to create payment order."
        )


@router.post("/razorpay/verify")
def verify_razorpay_payment(
    request: RazorpayVerifyRequest,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_roles("owner", "admin", "manager")),
):
    org_id = ctx.organization_id
    invoice = (
        db.query(Invoice)
        .filter(
            Invoice.id == request.invoice_id,
            Invoice.organization_id == org_id,
        )
        .first()
    )
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    existing_payment = (
        db.query(Payment.id)
        .filter(
            Payment.organization_id == org_id,
            Payment.payment_reference == request.razorpay_payment_id,
        )
        .first()
    )
    if existing_payment:
        raise HTTPException(
            status_code=409, detail="Payment has already been recorded."
        )

    try:
        razorpay_client.utility.verify_payment_signature(
            {
                "razorpay_order_id": request.razorpay_order_id,
                "razorpay_payment_id": request.razorpay_payment_id,
                "razorpay_signature": request.razorpay_signature,
            }
        )

        order_details = razorpay_client.order.fetch(request.razorpay_order_id)
        if order_details.get("receipt") != f"inv_{invoice.id}":
            raise HTTPException(
                status_code=400, detail="Order does not match this invoice."
            )

        payment_details = razorpay_client.payment.fetch(
            request.razorpay_payment_id
        )
        if payment_details.get("order_id") != request.razorpay_order_id:
            raise HTTPException(
                status_code=400, detail="Payment does not match the specified order."
            )
        if payment_details.get("status") != "captured":
            raise HTTPException(
                status_code=400, detail="Payment has not been captured."
            )
        if payment_details.get("currency") != "INR":
            raise HTTPException(
                status_code=400, detail="Unsupported payment currency."
            )

        amount_paid = Decimal(str(payment_details["amount"])) / Decimal("100")

        rzp_method = payment_details.get("method", "").lower()
        method_map = {
            "upi": PaymentMethod.UPI,
            "card": PaymentMethod.CREDIT_CARD,
            "netbanking": PaymentMethod.BANK_TRANSFER,
            "wallet": PaymentMethod.WALLET,
        }
        internal_method = method_map.get(rzp_method, PaymentMethod.BANK_TRANSFER)

        payment_data = PaymentCreate(
            payment_method=internal_method,
            amount=amount_paid,
            payment_reference=request.razorpay_payment_id,
            notes=f"Razorpay Order: {request.razorpay_order_id}",
        )

        PaymentService.record_payment(
            db, invoice.id, payment_data, org_id=org_id
        )
        return {
            "status": "success",
            "message": "Payment verified and recorded successfully",
        }
    except razorpay.errors.SignatureVerificationError:
        raise HTTPException(status_code=400, detail="Invalid payment signature")
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Razorpay verification failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=500, detail="Unable to verify payment."
        )


@router.get("/", response_model=List[PaymentResponse])
def get_payments(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return (
        db.query(Payment)
        .filter(Payment.organization_id == org_id)
        .order_by(Payment.payment_date.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/{payment_id}", response_model=PaymentResponse)
def get_payment(
    payment_id: int,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    payment = (
        db.query(Payment)
        .filter(
            Payment.id == payment_id,
            Payment.organization_id == org_id,
        )
        .first()
    )
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    return payment
