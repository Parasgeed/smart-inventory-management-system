from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_org_id
from app.database.database import get_db
from app.models.inventory_log_model import InventoryLog
from app.models.product_model import Product
from app.schemas.inventory_log_schema import InventoryLogResponse

router = APIRouter(
    prefix="/inventory-logs",
    tags=["Inventory Logs"],
)

# Read-only by design — written exclusively by adjust_stock().


@router.get("/", response_model=list[InventoryLogResponse])
def get_inventory_logs(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return (
        db.query(InventoryLog)
        .filter(InventoryLog.organization_id == org_id)
        .order_by(InventoryLog.timestamp.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/product/{product_id}", response_model=list[InventoryLogResponse])
def get_product_inventory_logs(
    product_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    product = (
        db.query(Product)
        .filter(
            Product.id == product_id,
            Product.organization_id == org_id,
        )
        .first()
    )

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    return (
        db.query(InventoryLog)
        .filter(
            InventoryLog.product_id == product_id,
            InventoryLog.organization_id == org_id,
        )
        .order_by(InventoryLog.timestamp.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )
