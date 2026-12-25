from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthContext, get_current_membership, get_current_org_id
from app.auth.permissions import admin_required
from app.database.database import get_db
from app.models.purchase_model import Purchase
from app.schemas.purchase_schema import (
    PurchaseCreate,
    PurchaseReceiveRequest,
    PurchaseResponse,
    PurchaseStatusUpdate,
)
from app.services.purchase_service import PurchaseService

router = APIRouter(
    prefix="/purchases",
    tags=["Purchases"],
)


@router.post("/", response_model=PurchaseResponse)
def create_purchase(
    purchase_data: PurchaseCreate,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    admin_required(ctx)
    return PurchaseService.create_purchase(
        db, purchase_data, ctx.user.id, org_id=ctx.organization_id
    )


@router.get("/", response_model=list[PurchaseResponse])
def get_purchases(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return (
        db.query(Purchase)
        .filter(Purchase.organization_id == org_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/{purchase_id}", response_model=PurchaseResponse)
def get_purchase(
    purchase_id: int = Path(..., ge=1, description="Purchase ID must be a positive integer"),
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    purchase = (
        db.query(Purchase)
        .filter(
            Purchase.id == purchase_id,
            Purchase.organization_id == org_id,
        )
        .first()
    )
    if not purchase:
        raise HTTPException(status_code=404, detail="Purchase not found")
    return purchase


@router.get("/supplier/{supplier_id}", response_model=list[PurchaseResponse])
def get_supplier_purchases(
    supplier_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return (
        db.query(Purchase)
        .filter(
            Purchase.supplier_id == supplier_id,
            Purchase.organization_id == org_id,
        )
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.patch("/{purchase_id}/status", response_model=PurchaseResponse)
def update_purchase_status(
    purchase_id: int,
    status_update: PurchaseStatusUpdate,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    admin_required(ctx)
    return PurchaseService.update_purchase_status(
        db, purchase_id, status_update, org_id=ctx.organization_id
    )


@router.post("/{purchase_id}/receive", response_model=PurchaseResponse)
def receive_purchase_items(
    purchase_id: int,
    receive_data: PurchaseReceiveRequest,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    admin_required(ctx)
    return PurchaseService.receive_items(
        db, purchase_id, receive_data, ctx.user.id, org_id=ctx.organization_id
    )
