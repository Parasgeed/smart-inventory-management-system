from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.product_model import Product
from app.models.purchase_model import Purchase
from app.models.purchase_return_model import PurchaseReturn, PurchaseReturnItem
from app.models.user_model import User
from app.schemas.purchase_return_schema import PurchaseReturnCreate
from app.services.inventory_service import (
    InsufficientStockError,
    ProductNotFoundError,
    adjust_stock,
)


class PurchaseReturnService:
    @staticmethod
    def create_purchase_return(
        db: Session,
        return_data: PurchaseReturnCreate,
        current_user: User,
        org_id: int,
    ) -> PurchaseReturn:
        purchase = (
            db.query(Purchase)
            .filter(
                Purchase.id == return_data.purchase_id,
                Purchase.organization_id == org_id,
            )
            .first()
        )
        if not purchase:
            raise HTTPException(status_code=404, detail="Purchase Order not found")

        for item in return_data.items:
            product = (
                db.query(Product.id)
                .filter(
                    Product.id == item.product_id,
                    Product.organization_id == org_id,
                )
                .first()
            )
            if not product:
                raise HTTPException(
                    status_code=404,
                    detail=f"Product {item.product_id} not found",
                )

        total_refund = sum(item.refund_amount for item in return_data.items)

        db_return = PurchaseReturn(
            organization_id=org_id,
            purchase_id=return_data.purchase_id,
            total_refund_amount=total_refund,
            notes=return_data.notes,
            created_by=current_user.id,
        )
        db.add(db_return)
        db.flush()

        for item in return_data.items:
            db_item = PurchaseReturnItem(
                organization_id=org_id,
                purchase_return_id=db_return.id,
                product_id=item.product_id,
                quantity=item.quantity,
                refund_amount=item.refund_amount,
                reason=item.reason,
            )
            db.add(db_item)

            try:
                adjust_stock(
                    db=db,
                    product_id=item.product_id,
                    change_type="RETURN_OUT",
                    quantity_changed=-item.quantity,
                    reference_type="purchase_return",
                    reference_id=db_return.id,
                    organization_id=org_id,
                    performed_by=current_user.id,
                )
            except ProductNotFoundError as exc:
                db.rollback()
                raise HTTPException(status_code=404, detail=str(exc))
            except InsufficientStockError as exc:
                db.rollback()
                raise HTTPException(status_code=400, detail=str(exc))

        db.commit()
        db.refresh(db_return)
        return db_return
