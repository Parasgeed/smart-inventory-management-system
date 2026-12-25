from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.product_model import Product
from app.models.sales_order_model import SalesOrder
from app.models.sales_return_model import SalesReturn, SalesReturnItem
from app.schemas.sales_return_schema import SalesReturnCreate
from app.services.inventory_service import ProductNotFoundError, adjust_stock


class SalesReturnService:
    @staticmethod
    def create_sales_return(
        db: Session,
        return_data: SalesReturnCreate,
        current_user,
        org_id: int,
    ) -> SalesReturn:
        sales_order = (
            db.query(SalesOrder)
            .filter(
                SalesOrder.id == return_data.sales_order_id,
                SalesOrder.organization_id == org_id,
            )
            .first()
        )
        if not sales_order:
            raise HTTPException(status_code=404, detail="Sales Order not found")

        for item_data in return_data.items:
            product = (
                db.query(Product.id)
                .filter(
                    Product.id == item_data.product_id,
                    Product.organization_id == org_id,
                )
                .first()
            )
            if not product:
                raise HTTPException(
                    status_code=404,
                    detail=f"Product {item_data.product_id} not found",
                )

        total_refund = sum(item.refund_amount for item in return_data.items)

        sales_return = SalesReturn(
            organization_id=org_id,
            sales_order_id=sales_order.id,
            notes=return_data.notes,
            created_by=current_user.id,
            total_refund_amount=total_refund,
            status="PROCESSED",
        )
        db.add(sales_return)
        db.flush()

        for item_data in return_data.items:
            return_item = SalesReturnItem(
                organization_id=org_id,
                sales_return_id=sales_return.id,
                product_id=item_data.product_id,
                quantity=item_data.quantity,
                refund_amount=item_data.refund_amount,
                reason=item_data.reason,
            )
            db.add(return_item)

            try:
                adjust_stock(
                    db=db,
                    product_id=item_data.product_id,
                    change_type="RETURN_IN",
                    quantity_changed=item_data.quantity,
                    reference_type="sales_return",
                    reference_id=sales_return.id,
                    organization_id=org_id,
                    performed_by=current_user.id,
                )
            except ProductNotFoundError as exc:
                db.rollback()
                raise HTTPException(status_code=404, detail=str(exc))

        db.commit()
        db.refresh(sales_return)
        return sales_return
