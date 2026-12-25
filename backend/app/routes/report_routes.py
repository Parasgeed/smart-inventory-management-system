import csv
from datetime import date
from decimal import Decimal
import io

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_org_id
from app.database.database import get_db
from app.models.category_model import Category
from app.models.inventory_log_model import InventoryLog
from app.models.invoice_model import Invoice
from app.models.product_model import Product
from app.models.purchase_item_model import PurchaseItem
from app.models.purchase_model import Purchase
from app.models.report_schema import (
    AuditTrailReportItem,
    InventoryReportItem,
    InvoiceReportItem,
    ProfitLossReportItem,
    PurchasesReportItem,
    SalesReportItem,
    StockValuationReportItem,
)
from app.models.sales_order_item_model import SalesOrderItem
from app.models.sales_order_model import SalesOrder

router = APIRouter(
    prefix="/reports",
    tags=["Reports"],
)


def _sanitize_csv_cell(value):
    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _to_csv(
    model_cls: type[BaseModel], items: list[BaseModel], filename: str
) -> StreamingResponse:
    buffer = io.StringIO()
    writer = csv.writer(buffer)

    header = list(model_cls.model_fields.keys())
    writer.writerow(header)

    for item in items:
        writer.writerow([_sanitize_csv_cell(v) for v in item.model_dump().values()])

    buffer.seek(0)

    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ---------- Sales ----------


def _get_sales_report_data(
    db: Session, org_id: int, start_date: date | None, end_date: date | None
) -> list[SalesReportItem]:
    query = (
        db.query(SalesOrderItem, SalesOrder, Product)
        .join(SalesOrder, SalesOrderItem.sales_order_id == SalesOrder.id)
        .join(Product, SalesOrderItem.product_id == Product.id)
        .filter(
            SalesOrder.organization_id == org_id,
            SalesOrderItem.organization_id == org_id,
            Product.organization_id == org_id,
        )
    )

    if start_date:
        query = query.filter(SalesOrder.sale_date >= start_date)
    if end_date:
        query = query.filter(SalesOrder.sale_date <= end_date)

    results = query.order_by(SalesOrder.sale_date.asc()).all()

    return [
        SalesReportItem(
            sale_id=sale.id,
            sale_date=sale.sale_date,
            customer_name=sale.customer.name
            if sale.customer
            else "Walk-in Customer",
            payment_method=sale.payment_method or "",
            product_id=product.id,
            product_name=product.name,
            quantity=item.quantity,
            unit_price=item.unit_price,
            subtotal=item.subtotal,
            sale_total_amount=sale.total_amount,
        )
        for item, sale, product in results
    ]


@router.get("/sales", response_model=list[SalesReportItem])
def get_sales_report(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return _get_sales_report_data(db, org_id, start_date, end_date)


@router.get("/sales/export")
def export_sales_report(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    items = _get_sales_report_data(db, org_id, start_date, end_date)
    return _to_csv(SalesReportItem, items, "sales_report.csv")


# ---------- Purchases ----------


def _get_purchases_report_data(
    db: Session, org_id: int, start_date: date | None, end_date: date | None
) -> list[PurchasesReportItem]:
    query = (
        db.query(PurchaseItem, Purchase, Product)
        .join(Purchase, PurchaseItem.purchase_id == Purchase.id)
        .join(Product, PurchaseItem.product_id == Product.id)
        .filter(
            Purchase.organization_id == org_id,
            PurchaseItem.organization_id == org_id,
            Product.organization_id == org_id,
        )
    )

    if start_date:
        query = query.filter(Purchase.purchase_date >= start_date)
    if end_date:
        query = query.filter(Purchase.purchase_date <= end_date)

    results = query.order_by(Purchase.purchase_date.asc()).all()

    return [
        PurchasesReportItem(
            purchase_id=purchase.id,
            purchase_date=purchase.purchase_date,
            supplier_name=purchase.supplier.name
            if purchase.supplier
            else "Unknown Supplier",
            status=purchase.status,
            product_id=product.id,
            product_name=product.name,
            quantity=item.ordered_quantity,
            unit_price=item.unit_price,
            subtotal=item.subtotal,
            purchase_total_amount=purchase.total_amount,
        )
        for item, purchase, product in results
    ]


@router.get("/purchases", response_model=list[PurchasesReportItem])
def get_purchases_report(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return _get_purchases_report_data(db, org_id, start_date, end_date)


@router.get("/purchases/export")
def export_purchases_report(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    items = _get_purchases_report_data(db, org_id, start_date, end_date)
    return _to_csv(PurchasesReportItem, items, "purchases_report.csv")


# ---------- Inventory ----------


def _get_inventory_report_data(
    db: Session, org_id: int
) -> list[InventoryReportItem]:
    products = (
        db.query(Product).filter(Product.organization_id == org_id).all()
    )

    return [
        InventoryReportItem(
            product_id=p.id,
            name=p.name,
            sku=p.sku,
            category=p.category.name if p.category else "Uncategorized",
            supplier=p.supplier.name if p.supplier else "Unknown Supplier",
            quantity=p.quantity,
            reorder_level=p.reorder_level,
            cost_price=p.cost_price,
            selling_price=p.selling_price,
            inventory_value=p.quantity * p.cost_price,
        )
        for p in products
    ]


@router.get("/inventory", response_model=list[InventoryReportItem])
def get_inventory_report(
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return _get_inventory_report_data(db, org_id)


@router.get("/inventory/export")
def export_inventory_report(
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    items = _get_inventory_report_data(db, org_id)
    return _to_csv(InventoryReportItem, items, "inventory_report.csv")


# ---------- Profit & Loss ----------


def _get_profit_loss_report_data(
    db: Session, org_id: int, start_date: date | None, end_date: date | None
) -> list[ProfitLossReportItem]:
    query = (
        db.query(SalesOrderItem, SalesOrder, Product)
        .join(SalesOrder, SalesOrderItem.sales_order_id == SalesOrder.id)
        .join(Product, SalesOrderItem.product_id == Product.id)
        .filter(
            SalesOrder.organization_id == org_id,
            SalesOrderItem.organization_id == org_id,
            Product.organization_id == org_id,
        )
    )

    if start_date:
        query = query.filter(SalesOrder.sale_date >= start_date)
    if end_date:
        query = query.filter(SalesOrder.sale_date <= end_date)

    results = query.order_by(SalesOrder.sale_date.asc()).all()

    items = []
    for item, sale, product in results:
        revenue = item.subtotal
        cost_price = (
            item.cost_price_at_sale
            if item.cost_price_at_sale is not None
            else product.cost_price
        )
        cost = item.quantity * cost_price
        profit = revenue - cost
        margin_pct = (
            (profit / revenue * Decimal("100"))
            if revenue > 0
            else Decimal("0")
        )

        items.append(
            ProfitLossReportItem(
                sale_id=sale.id,
                sale_date=sale.sale_date,
                product_id=product.id,
                product_name=product.name,
                quantity=item.quantity,
                unit_price=item.unit_price,
                cost_price_at_sale=cost_price,
                revenue=revenue,
                cost=cost,
                profit=profit,
                margin_pct=round(margin_pct, 2),
            )
        )

    return items


@router.get("/profit-loss", response_model=list[ProfitLossReportItem])
def get_profit_loss_report(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return _get_profit_loss_report_data(db, org_id, start_date, end_date)


@router.get("/profit-loss/export")
def export_profit_loss_report(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    items = _get_profit_loss_report_data(db, org_id, start_date, end_date)
    return _to_csv(ProfitLossReportItem, items, "profit_loss_report.csv")


# ---------- Stock Valuation ----------


def _get_stock_valuation_report_data(
    db: Session, org_id: int
) -> list[StockValuationReportItem]:
    results = (
        db.query(
            Category.id,
            Category.name,
            func.count(Product.id).label("product_count"),
            func.coalesce(func.sum(Product.quantity), 0).label("total_quantity"),
            func.coalesce(
                func.sum(Product.quantity * Product.cost_price), Decimal("0")
            ).label("total_value"),
        )
        .outerjoin(
            Product,
            and_(
                Product.category_id == Category.id,
                Product.organization_id == org_id,
            ),
        )
        .filter(Category.organization_id == org_id)
        .group_by(Category.id, Category.name)
        .order_by(Category.name.asc())
        .all()
    )

    items = [
        StockValuationReportItem(
            category_id=r.id,
            category_name=r.name,
            product_count=r.product_count,
            total_quantity=r.total_quantity,
            total_value=r.total_value,
        )
        for r in results
    ]

    grand_total_value = sum((i.total_value for i in items), Decimal("0"))
    grand_total_qty = sum((i.total_quantity for i in items), 0)
    grand_total_products = sum(i.product_count for i in items)

    items.append(
        StockValuationReportItem(
            category_id=None,
            category_name="TOTAL",
            product_count=grand_total_products,
            total_quantity=grand_total_qty,
            total_value=grand_total_value,
        )
    )

    return items


@router.get("/stock-valuation", response_model=list[StockValuationReportItem])
def get_stock_valuation_report(
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return _get_stock_valuation_report_data(db, org_id)


@router.get("/stock-valuation/export")
def export_stock_valuation_report(
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    items = _get_stock_valuation_report_data(db, org_id)
    return _to_csv(StockValuationReportItem, items, "stock_valuation_report.csv")


# ---------- Audit Trail ----------


def _get_audit_trail_report_data(
    db: Session, org_id: int, start_date: date | None, end_date: date | None
) -> list[AuditTrailReportItem]:
    query = (
        db.query(InventoryLog, Product)
        .join(Product, InventoryLog.product_id == Product.id)
        .filter(
            InventoryLog.organization_id == org_id,
            Product.organization_id == org_id,
        )
    )

    if start_date:
        query = query.filter(InventoryLog.timestamp >= start_date)
    if end_date:
        query = query.filter(InventoryLog.timestamp <= end_date)

    results = query.order_by(InventoryLog.timestamp.asc()).all()

    return [
        AuditTrailReportItem(
            log_id=log.id,
            timestamp=log.timestamp,
            product_id=product.id,
            product_name=product.name,
            change_type=log.change_type,
            reference_type=log.reference_type,
            reference_id=log.reference_id,
            quantity_changed=log.quantity_changed,
            previous_quantity=log.previous_quantity,
            new_quantity=log.new_quantity,
        )
        for log, product in results
    ]


@router.get("/audit-trail", response_model=list[AuditTrailReportItem])
def get_audit_trail_report(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return _get_audit_trail_report_data(db, org_id, start_date, end_date)


@router.get("/audit-trail/export")
def export_audit_trail_report(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    items = _get_audit_trail_report_data(db, org_id, start_date, end_date)
    return _to_csv(AuditTrailReportItem, items, "audit_trail_report.csv")


# ---------- Invoices ----------


def _get_invoices_report_data(
    db: Session, org_id: int, start_date: date | None, end_date: date | None
) -> list[InvoiceReportItem]:
    query = db.query(Invoice).filter(Invoice.organization_id == org_id)

    if start_date:
        query = query.filter(Invoice.issue_date >= start_date)
    if end_date:
        query = query.filter(Invoice.issue_date <= end_date)

    results = query.order_by(Invoice.issue_date.asc()).all()

    return [
        InvoiceReportItem(
            invoice_id=inv.id,
            invoice_number=inv.invoice_number,
            issue_date=inv.issue_date,
            customer_id=inv.customer_id,
            status=inv.status,
            subtotal=inv.subtotal,
            tax_amount=inv.tax_amount,
            total_amount=inv.total_amount,
            amount_paid=inv.amount_paid,
            balance_due=inv.balance_due,
        )
        for inv in results
    ]


@router.get("/invoices", response_model=list[InvoiceReportItem])
def get_invoices_report(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return _get_invoices_report_data(db, org_id, start_date, end_date)


@router.get("/invoices/export")
def export_invoices_report(
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    items = _get_invoices_report_data(db, org_id, start_date, end_date)
    return _to_csv(InvoiceReportItem, items, "invoices_report.csv")
