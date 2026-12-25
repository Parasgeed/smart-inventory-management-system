from typing import List

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthContext, get_current_org_id
from app.auth.permissions import require_roles
from app.database.database import get_db
from app.schemas.sales_order_schema import (
    PackageCreate,
    PackageResponse,
    SalesOrderCreate,
    SalesOrderResponse,
    SalesOrderStatusUpdate,
    ShipmentCreate,
    ShipmentResponse,
)
from app.services.sales_order_service import SalesOrderService

router = APIRouter(
    prefix="/sales-orders",
    tags=["Sales Orders"],
)


@router.post("/", response_model=SalesOrderResponse)
def create_sales_order(
    order_in: SalesOrderCreate,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_roles("owner", "admin", "manager", "staff")),
):
    """Create a new Sales Order in DRAFT status."""
    return SalesOrderService.create_sales_order(
        db=db,
        order_in=order_in,
        user_id=ctx.user.id,
        org_id=ctx.organization_id,
    )


@router.get("/", response_model=List[SalesOrderResponse])
def get_all_sales_orders(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    """List sales orders scoped to the caller's organization."""
    return SalesOrderService.get_all_sales_orders(
        db=db, org_id=org_id, skip=skip, limit=limit
    )


@router.get("/{order_id}", response_model=SalesOrderResponse)
def get_sales_order(
    order_id: int = Path(..., ge=1, description="Sales Order ID must be a positive integer"),
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    """Get a specific sales order within the caller's organization."""
    return SalesOrderService.get_sales_order(db=db, order_id=order_id, org_id=org_id)


@router.patch("/{order_id}/status", response_model=SalesOrderResponse)
def update_sales_order_status(
    order_id: int,
    status_update: SalesOrderStatusUpdate,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_roles("owner", "admin", "manager", "staff")),
):
    """Update sales order status within the caller's organization."""
    return SalesOrderService.update_status(
        db=db, order_id=order_id, status=status_update.status, org_id=ctx.organization_id
    )


@router.post("/{order_id}/pack", response_model=PackageResponse)
def pack_sales_order(
    order_id: int,
    package_in: PackageCreate,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_roles("owner", "admin", "manager", "staff")),
):
    """Create a package for a sales order within the caller's organization."""
    return SalesOrderService.pack_order(
        db=db, order_id=order_id, package_in=package_in, org_id=ctx.organization_id
    )


@router.post("/packages/{package_id}/ship", response_model=ShipmentResponse)
def ship_package(
    package_id: int,
    shipment_in: ShipmentCreate,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_roles("owner", "admin", "manager", "staff")),
):
    """Ship a package (deducts physical inventory within caller's organization)."""
    return SalesOrderService.ship_package(
        db=db,
        package_id=package_id,
        shipment_in=shipment_in,
        user_id=ctx.user.id,
        org_id=ctx.organization_id,
    )
