from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.customer_model import Customer
from app.models.package_model import Package
from app.models.product_model import Product
from app.models.sales_order_item_model import SalesOrderItem
from app.models.sales_order_model import SalesOrder
from app.models.shipment_model import Shipment
from app.schemas.sales_order_schema import (
    PackageCreate,
    PackageStatus,
    SalesOrderCreate,
    SalesOrderStatus,
    ShipmentCreate,
)
from app.services.inventory_service import (
    InsufficientStockError,
    ProductNotFoundError,
    adjust_stock,
)
from app.services.notification_service import create_notification_for_all_users


class SalesOrderService:
    @staticmethod
    def create_sales_order(
        db: Session,
        order_in: SalesOrderCreate,
        user_id: int,
        org_id: int,
    ) -> SalesOrder:
        if order_in.customer_id is not None:
            customer = (
                db.query(Customer.id)
                .filter(
                    Customer.id == order_in.customer_id,
                    Customer.organization_id == org_id,
                )
                .first()
            )
            if not customer:
                raise HTTPException(status_code=404, detail="Customer not found")

        # Validate every product belongs to this organization before creating the order
        resolved_products: dict[int, Product] = {}
        for item_in in order_in.items:
            if item_in.product_id not in resolved_products:
                product = (
                    db.query(Product)
                    .filter(
                        Product.id == item_in.product_id,
                        Product.organization_id == org_id,
                    )
                    .first()
                )
                if not product:
                    raise HTTPException(
                        status_code=404,
                        detail=f"Product with ID {item_in.product_id} not found.",
                    )
                resolved_products[item_in.product_id] = product

        total_amount = sum(
            item.quantity * item.unit_price for item in order_in.items
        )

        db_order = SalesOrder(
            organization_id=org_id,
            user_id=user_id,
            customer_id=order_in.customer_id,
            payment_method=order_in.payment_method,
            total_amount=total_amount,
            status=SalesOrderStatus.DRAFT.value,
        )
        db.add(db_order)
        db.flush()

        for item_in in order_in.items:
            product = resolved_products[item_in.product_id]
            subtotal = item_in.quantity * item_in.unit_price

            db_item = SalesOrderItem(
                organization_id=org_id,
                sales_order_id=db_order.id,
                product_id=item_in.product_id,
                quantity=item_in.quantity,
                unit_price=item_in.unit_price,
                subtotal=subtotal,
                cost_price_at_sale=product.cost_price,
            )
            db.add(db_item)

        db.commit()
        db.refresh(db_order)
        return db_order

    @staticmethod
    def get_sales_order(
        db: Session, order_id: int, org_id: int
    ) -> SalesOrder:
        order = (
            db.query(SalesOrder)
            .filter(
                SalesOrder.id == order_id,
                SalesOrder.organization_id == org_id,
            )
            .first()
        )
        if not order:
            raise HTTPException(status_code=404, detail="Sales Order not found")
        return order

    @staticmethod
    def get_all_sales_orders(
        db: Session, org_id: int, skip: int = 0, limit: int = 100
    ):
        return (
            db.query(SalesOrder)
            .filter(SalesOrder.organization_id == org_id)
            .order_by(SalesOrder.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    @staticmethod
    def update_status(
        db: Session,
        order_id: int,
        status: SalesOrderStatus,
        org_id: int,
    ) -> SalesOrder:
        order = SalesOrderService.get_sales_order(db, order_id, org_id=org_id)

        if (
            order.status == SalesOrderStatus.SHIPPED.value
            and status != SalesOrderStatus.DELIVERED.value
            and status != SalesOrderStatus.COMPLETED.value
        ):
            raise HTTPException(
                status_code=400,
                detail="Cannot change status back from SHIPPED without a return process.",
            )

        order.status = status.value

        if order.status == SalesOrderStatus.SHIPPED.value:
            create_notification_for_all_users(
                db=db,
                organization_id=org_id,
                type="SALES_SHIPPED",
                title="Sales Order Shipped",
                message=f"Sales order #{order.id} has been shipped.",
                reference_id=order.id,
            )

        db.commit()
        db.refresh(order)
        return order

    @staticmethod
    def pack_order(
        db: Session,
        order_id: int,
        package_in: PackageCreate,
        org_id: int,
    ) -> Package:
        order = SalesOrderService.get_sales_order(db, order_id, org_id=org_id)
        if order.status not in [
            SalesOrderStatus.DRAFT.value,
            SalesOrderStatus.CONFIRMED.value,
        ]:
            raise HTTPException(
                status_code=400,
                detail="Can only pack orders that are DRAFT or CONFIRMED.",
            )

        try:
            package = Package(
                organization_id=org_id,
                sales_order_id=order_id,
                package_number=package_in.package_number,
                status=PackageStatus.PACKED.value,
            )
            db.add(package)

            order.status = SalesOrderStatus.PACKED.value

            db.commit()
            db.refresh(package)
            return package
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=400, detail="Package number already exists."
            )

    @staticmethod
    def ship_package(
        db: Session,
        package_id: int,
        shipment_in: ShipmentCreate,
        user_id: int,
        org_id: int,
    ) -> Shipment:
        package = (
            db.query(Package)
            .filter(
                Package.id == package_id,
                Package.organization_id == org_id,
            )
            .first()
        )
        if not package:
            raise HTTPException(status_code=404, detail="Package not found")

        if package.status == PackageStatus.SHIPPED.value:
            raise HTTPException(
                status_code=400, detail="Package is already shipped."
            )

        order = package.sales_order
        if not order or order.organization_id != org_id:
            raise HTTPException(status_code=404, detail="Sales Order not found")

        for item in order.sales_order_items:
            try:
                adjust_stock(
                    db=db,
                    product_id=item.product_id,
                    quantity_changed=-item.quantity,
                    change_type="SALE",
                    reference_type="SALES_ORDER",
                    reference_id=order.id,
                    organization_id=org_id,
                    performed_by=user_id,
                )
            except ProductNotFoundError as exc:
                db.rollback()
                raise HTTPException(status_code=404, detail=str(exc))
            except InsufficientStockError as exc:
                db.rollback()
                raise HTTPException(status_code=400, detail=str(exc))

        shipment = Shipment(
            organization_id=org_id,
            package_id=package.id,
            tracking_number=shipment_in.tracking_number,
            courier=shipment_in.courier,
        )
        db.add(shipment)

        package.status = PackageStatus.SHIPPED.value
        order.status = SalesOrderStatus.SHIPPED.value

        create_notification_for_all_users(
            db=db,
            organization_id=org_id,
            type="SALES_SHIPPED",
            title="Sales Order Shipped",
            message=f"Sales order #{order.id} (Package: {package.package_number}) has been shipped.",
            reference_id=order.id,
        )

        db.commit()
        db.refresh(shipment)
        return shipment
