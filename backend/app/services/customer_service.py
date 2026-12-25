from typing import Optional

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.customer_model import Customer
from app.models.sales_order_model import SalesOrder
from app.schemas.customer_schema import CustomerCreate, CustomerUpdate


class CustomerService:
    @staticmethod
    def _generate_customer_code(db: Session, org_id: int) -> str:
        count = (
            db.query(Customer)
            .filter(Customer.organization_id == org_id)
            .count()
        )
        candidate = f"CUST-{(count + 1):04d}"
        while (
            db.query(Customer.id)
            .filter(
                Customer.organization_id == org_id,
                Customer.customer_code == candidate,
            )
            .first()
            is not None
        ):
            count += 1
            candidate = f"CUST-{(count + 1):04d}"
        return candidate

    @staticmethod
    def create_customer(
        db: Session, customer_in: CustomerCreate, org_id: int
    ) -> Customer:
        customer_code = CustomerService._generate_customer_code(db, org_id)
        db_customer = Customer(
            **customer_in.model_dump(),
            organization_id=org_id,
            customer_code=customer_code,
        )
        db.add(db_customer)
        db.commit()
        db.refresh(db_customer)
        return db_customer

    @staticmethod
    def get_customers(
        db: Session,
        org_id: int,
        skip: int = 0,
        limit: int = 100,
        search: Optional[str] = None,
    ):
        query = db.query(Customer).filter(Customer.organization_id == org_id)

        if search:
            escaped = (
                search.replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )
            search_term = f"%{escaped}%"
            query = query.filter(
                or_(
                    Customer.name.ilike(search_term, escape="\\"),
                    Customer.company_name.ilike(search_term, escape="\\"),
                    Customer.email.ilike(search_term, escape="\\"),
                    Customer.phone.ilike(search_term, escape="\\"),
                )
            )

        total = query.count()
        items = query.offset(skip).limit(limit).all()

        return total, items

    @staticmethod
    def get_customer_by_id(
        db: Session, customer_id: int, org_id: int
    ) -> Customer:
        customer = (
            db.query(Customer)
            .filter(
                Customer.id == customer_id,
                Customer.organization_id == org_id,
            )
            .first()
        )
        if not customer:
            raise HTTPException(status_code=404, detail="Customer not found")
        return customer

    @staticmethod
    def update_customer(
        db: Session,
        customer_id: int,
        customer_in: CustomerUpdate,
        org_id: int,
    ) -> Customer:
        db_customer = CustomerService.get_customer_by_id(db, customer_id, org_id)

        update_data = customer_in.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_customer, field, value)

        db.commit()
        db.refresh(db_customer)
        return db_customer

    @staticmethod
    def soft_delete_customer(
        db: Session, customer_id: int, org_id: int
    ) -> Customer:
        db_customer = CustomerService.get_customer_by_id(db, customer_id, org_id)

        sales_count = (
            db.query(SalesOrder)
            .filter(
                SalesOrder.customer_id == customer_id,
                SalesOrder.organization_id == org_id,
            )
            .count()
        )
        if sales_count > 0:
            raise HTTPException(
                status_code=400,
                detail="Cannot delete customer with associated sales.",
            )

        db_customer.is_active = False
        db.commit()
        db.refresh(db_customer)
        return db_customer
