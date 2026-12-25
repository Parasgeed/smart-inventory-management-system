from typing import List

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.category_model import Category
from app.models.customer_model import Customer
from app.models.invoice_model import Invoice
from app.models.product_model import Product
from app.models.purchase_model import Purchase
from app.models.supplier_model import Supplier
from app.schemas.search_schema import SearchResultItem


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class SearchService:
    @staticmethod
    def global_search(
        db: Session, query: str, org_id: int
    ) -> List[SearchResultItem]:
        results: List[SearchResultItem] = []
        if not query or len(query) < 2:
            return results

        search_pattern = f"%{_escape_like(query)}%"

        # Search Products
        products = (
            db.query(Product)
            .filter(
                Product.organization_id == org_id,
                or_(
                    Product.name.ilike(search_pattern, escape="\\"),
                    Product.sku.ilike(search_pattern, escape="\\"),
                ),
            )
            .limit(5)
            .all()
        )
        for p in products:
            results.append(
                SearchResultItem(
                    id=p.id,
                    type="product",
                    title=p.name,
                    subtitle=f"SKU: {p.sku}",
                    link="/products",
                )
            )

        # Search Categories
        categories = (
            db.query(Category)
            .filter(
                Category.organization_id == org_id,
                Category.name.ilike(search_pattern, escape="\\"),
            )
            .limit(5)
            .all()
        )
        for c in categories:
            results.append(
                SearchResultItem(
                    id=c.id,
                    type="category",
                    title=c.name,
                    subtitle="Category",
                    link="/products",
                )
            )

        # Search Suppliers
        suppliers = (
            db.query(Supplier)
            .filter(
                Supplier.organization_id == org_id,
                or_(
                    Supplier.name.ilike(search_pattern, escape="\\"),
                    Supplier.email.ilike(search_pattern, escape="\\"),
                    Supplier.phone.ilike(search_pattern, escape="\\"),
                ),
            )
            .limit(5)
            .all()
        )
        for s in suppliers:
            results.append(
                SearchResultItem(
                    id=s.id,
                    type="supplier",
                    title=s.name,
                    subtitle=s.email or "Supplier",
                    link="/suppliers",
                )
            )

        # Search Customers
        customers = (
            db.query(Customer)
            .filter(
                Customer.organization_id == org_id,
                or_(
                    Customer.name.ilike(search_pattern, escape="\\"),
                    Customer.company_name.ilike(search_pattern, escape="\\"),
                    Customer.email.ilike(search_pattern, escape="\\"),
                ),
            )
            .limit(5)
            .all()
        )
        for c in customers:
            results.append(
                SearchResultItem(
                    id=c.id,
                    type="customer",
                    title=c.name or "Unknown Customer",
                    subtitle=c.email or "Customer",
                    link="/sales",
                )
            )

        # Search Invoices
        invoices = (
            db.query(Invoice)
            .filter(
                Invoice.organization_id == org_id,
                Invoice.invoice_number.ilike(search_pattern, escape="\\"),
            )
            .limit(5)
            .all()
        )
        for i in invoices:
            results.append(
                SearchResultItem(
                    id=i.id,
                    type="invoice",
                    title=i.invoice_number,
                    subtitle=f"Status: {i.status}",
                    link=f"/invoices/{i.id}",
                )
            )

        # Search Purchases (POs)
        purchases = (
            db.query(Purchase)
            .filter(
                Purchase.organization_id == org_id,
                Purchase.po_number.ilike(search_pattern, escape="\\"),
            )
            .limit(5)
            .all()
        )
        for pu in purchases:
            results.append(
                SearchResultItem(
                    id=pu.id,
                    type="purchase",
                    title=pu.po_number,
                    subtitle=f"Status: {pu.status}",
                    link="/purchases",
                )
            )

        return results
