import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthContext, get_current_membership
from app.auth.permissions import admin_required
from app.database.database import get_db
from app.models.category_model import Category
from app.models.inventory_log_model import InventoryLog
from app.models.invoice_model import Invoice, InvoiceItem
from app.models.notification_model import Notification
from app.models.package_model import Package
from app.models.payment_model import Payment
from app.models.product_model import Product
from app.models.sales_order_item_model import SalesOrderItem
from app.models.sales_order_model import SalesOrder
from app.models.shipment_model import Shipment
from app.models.supplier_model import Supplier

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/test-cleanup",
    tags=["Testing & Maintenance"],
)


class CleanupRequest(BaseModel):
    product_id: Optional[int] = None
    supplier_id: Optional[int] = None
    category_id: Optional[int] = None
    unique_id: Optional[str] = None


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.post("/teardown")
def teardown_test_entities(
    req: CleanupRequest,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    """Admin-only, strictly tenant-scoped teardown endpoint for E2E test artifacts."""
    admin_required(ctx)
    org_id = ctx.organization_id
    deleted_summary = {}

    try:
        # 1. Clean up product & related orders/shipments/invoices strictly within org_id
        if req.product_id is not None:
            product = (
                db.query(Product)
                .filter(
                    Product.id == req.product_id,
                    Product.organization_id == org_id,
                )
                .first()
            )
            if product:
                so_rows = (
                    db.query(SalesOrderItem.sales_order_id)
                    .filter(
                        SalesOrderItem.product_id == req.product_id,
                        SalesOrderItem.organization_id == org_id,
                    )
                    .distinct()
                    .all()
                )
                so_ids = [r[0] for r in so_rows]

                if so_ids:
                    pkg_rows = (
                        db.query(Package.id)
                        .filter(
                            Package.sales_order_id.in_(so_ids),
                            Package.organization_id == org_id,
                        )
                        .all()
                    )
                    pkg_ids = [p[0] for p in pkg_rows]

                    if pkg_ids:
                        db.query(Shipment).filter(
                            Shipment.package_id.in_(pkg_ids),
                            Shipment.organization_id == org_id,
                        ).delete(synchronize_session=False)
                        db.query(Package).filter(
                            Package.id.in_(pkg_ids),
                            Package.organization_id == org_id,
                        ).delete(synchronize_session=False)

                    inv_rows = (
                        db.query(Invoice.id)
                        .filter(
                            Invoice.sales_order_id.in_(so_ids),
                            Invoice.organization_id == org_id,
                        )
                        .all()
                    )
                    inv_ids = [i[0] for i in inv_rows]

                    if inv_ids:
                        db.query(Payment).filter(
                            Payment.invoice_id.in_(inv_ids),
                            Payment.organization_id == org_id,
                        ).delete(synchronize_session=False)
                        db.query(InvoiceItem).filter(
                            InvoiceItem.invoice_id.in_(inv_ids),
                            InvoiceItem.organization_id == org_id,
                        ).delete(synchronize_session=False)
                        db.query(Invoice).filter(
                            Invoice.id.in_(inv_ids),
                            Invoice.organization_id == org_id,
                        ).delete(synchronize_session=False)

                    db.query(SalesOrderItem).filter(
                        SalesOrderItem.sales_order_id.in_(so_ids),
                        SalesOrderItem.organization_id == org_id,
                    ).delete(synchronize_session=False)
                    db.query(SalesOrder).filter(
                        SalesOrder.id.in_(so_ids),
                        SalesOrder.organization_id == org_id,
                    ).delete(synchronize_session=False)

                db.query(InventoryLog).filter(
                    InventoryLog.product_id == req.product_id,
                    InventoryLog.organization_id == org_id,
                ).delete(synchronize_session=False)
                db.query(Notification).filter(
                    Notification.reference_id == req.product_id,
                    Notification.organization_id == org_id,
                ).delete(synchronize_session=False)
                db.delete(product)
                deleted_summary["product_id"] = req.product_id

        # 2. Clean up supplier within org_id
        if req.supplier_id is not None:
            deleted = (
                db.query(Supplier)
                .filter(
                    Supplier.id == req.supplier_id,
                    Supplier.organization_id == org_id,
                )
                .delete(synchronize_session=False)
            )
            if deleted:
                deleted_summary["supplier_id"] = req.supplier_id

        # 3. Clean up category within org_id
        if req.category_id is not None:
            deleted = (
                db.query(Category)
                .filter(
                    Category.id == req.category_id,
                    Category.organization_id == org_id,
                )
                .delete(synchronize_session=False)
            )
            if deleted:
                deleted_summary["category_id"] = req.category_id

        # 4. Clean up notifications matching unique_id (LIKE wildcards escaped) within org_id
        if req.unique_id:
            pattern = f"%{_escape_like(req.unique_id)}%"
            db.query(Notification).filter(
                Notification.organization_id == org_id,
                Notification.message.ilike(pattern, escape="\\")
                | Notification.title.ilike(pattern, escape="\\"),
            ).delete(synchronize_session=False)

        db.commit()
        return {"status": "success", "deleted": deleted_summary}

    except Exception as exc:
        db.rollback()
        logger.error("Test teardown failed: %s", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Test cleanup failed.")
