from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.inventory_log_model import InventoryLog
from app.models.product_model import Product
from app.services.notification_service import create_notification_for_all_users


class InsufficientStockError(Exception):
    """Raised when a stock decrease would take a product's quantity below zero."""

    def __init__(self, product_id: int, available: int, requested: int):
        self.product_id = product_id
        self.available = available
        self.requested = requested
        super().__init__(
            f"Insufficient stock for product {product_id}: "
            f"requested {requested}, available {available}"
        )


class ProductNotFoundError(Exception):
    def __init__(self, product_id: int):
        self.product_id = product_id
        super().__init__(f"Product {product_id} not found")


def adjust_stock(
    db: Session,
    product_id: int,
    quantity_changed: int,
    change_type: str,
    reference_type: str,
    reference_id: int,
    organization_id: int,
    performed_by: int | None = None,
) -> Product:
    """Centralized, tenant-scoped entry point for every stock mutation.

    Does NOT commit; the caller owns the transaction boundary.
    """
    product = (
        db.query(Product)
        .filter(
            Product.id == product_id,
            Product.organization_id == organization_id,
        )
        .with_for_update()
        .first()
    )

    if not product:
        raise ProductNotFoundError(product_id)

    previous_quantity = product.quantity
    new_quantity = previous_quantity + quantity_changed

    if new_quantity < 0:
        raise InsufficientStockError(
            product_id=product_id,
            available=previous_quantity,
            requested=abs(quantity_changed),
        )

    product.quantity = new_quantity

    # Tenant-scoped stock notifications
    if new_quantity == 0 and previous_quantity > 0:
        create_notification_for_all_users(
            db=db,
            organization_id=organization_id,
            type="OUT_OF_STOCK",
            title="Product Out of Stock",
            message=f"Product '{product.name}' (SKU: {product.sku}) is completely out of stock.",
            reference_id=product.id,
        )
    reorder_lvl = getattr(product, "reorder_level", None)
    if (
        isinstance(reorder_lvl, (int, float))
        and new_quantity <= reorder_lvl
        and previous_quantity > reorder_lvl
    ):
        create_notification_for_all_users(
            db=db,
            organization_id=organization_id,
            type="LOW_STOCK",
            title="Low Stock Alert",
            message=(
                f"Product '{product.name}' (SKU: {product.sku}) has reached its "
                f"reorder level. Current quantity: {new_quantity}."
            ),
            reference_id=product.id,
        )

    log_entry = InventoryLog(
        organization_id=organization_id,
        product_id=product_id,
        performed_by=performed_by,
        change_type=change_type,
        reference_type=reference_type,
        reference_id=reference_id,
        quantity_changed=quantity_changed,
        previous_quantity=previous_quantity,
        new_quantity=new_quantity,
        timestamp=datetime.now(timezone.utc),
    )
    db.add(log_entry)

    return product
