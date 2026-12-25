from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthContext, get_current_membership, get_current_org_id
from app.auth.permissions import admin_required
from app.database.database import get_db
from app.models.supplier_model import Supplier
from app.schemas.supplier_schema import (
    SupplierCreate,
    SupplierResponse,
    SupplierUpdate,
)

router = APIRouter(prefix="/suppliers", tags=["Suppliers"])


@router.post("/", response_model=SupplierResponse)
def create_supplier(
    supplier: SupplierCreate,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    admin_required(ctx)

    existing_supplier = (
        db.query(Supplier)
        .filter(
            Supplier.organization_id == ctx.organization_id,
            Supplier.phone == supplier.phone,
        )
        .first()
    )

    if existing_supplier:
        raise HTTPException(status_code=400, detail="Supplier already exists")

    if supplier.email:
        existing_email = (
            db.query(Supplier)
            .filter(
                Supplier.organization_id == ctx.organization_id,
                Supplier.email == supplier.email,
            )
            .first()
        )
        if existing_email:
            raise HTTPException(status_code=400, detail="Email already exists")

    if supplier.gst_number:
        existing_gst = (
            db.query(Supplier)
            .filter(
                Supplier.organization_id == ctx.organization_id,
                Supplier.gst_number == supplier.gst_number,
            )
            .first()
        )
        if existing_gst:
            raise HTTPException(status_code=400, detail="GST number already exists")

    new_supplier = Supplier(
        **supplier.model_dump(),
        organization_id=ctx.organization_id,
    )

    db.add(new_supplier)
    db.commit()
    db.refresh(new_supplier)

    return new_supplier


@router.get("/", response_model=list[SupplierResponse])
def get_suppliers(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return (
        db.query(Supplier)
        .filter(Supplier.organization_id == org_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/{supplier_id}", response_model=SupplierResponse)
def get_supplier(
    supplier_id: int,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    supplier = (
        db.query(Supplier)
        .filter(
            Supplier.id == supplier_id,
            Supplier.organization_id == org_id,
        )
        .first()
    )

    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")

    return supplier


@router.put("/{supplier_id}", response_model=SupplierResponse)
def update_supplier(
    supplier_id: int,
    supplier_data: SupplierUpdate,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    admin_required(ctx)

    supplier = (
        db.query(Supplier)
        .filter(
            Supplier.id == supplier_id,
            Supplier.organization_id == ctx.organization_id,
        )
        .first()
    )

    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")

    if supplier_data.email:
        existing_email = (
            db.query(Supplier)
            .filter(
                Supplier.organization_id == ctx.organization_id,
                Supplier.email == supplier_data.email,
                Supplier.id != supplier_id,
            )
            .first()
        )
        if existing_email:
            raise HTTPException(status_code=400, detail="Email already exists")

    if supplier_data.gst_number:
        existing_gst = (
            db.query(Supplier)
            .filter(
                Supplier.organization_id == ctx.organization_id,
                Supplier.gst_number == supplier_data.gst_number,
                Supplier.id != supplier_id,
            )
            .first()
        )
        if existing_gst:
            raise HTTPException(status_code=400, detail="GST number already exists")

    if supplier_data.phone:
        existing_phone = (
            db.query(Supplier)
            .filter(
                Supplier.organization_id == ctx.organization_id,
                Supplier.phone == supplier_data.phone,
                Supplier.id != supplier_id,
            )
            .first()
        )
        if existing_phone:
            raise HTTPException(status_code=400, detail="Phone number already exists")

    update_data = supplier_data.model_dump(exclude_unset=True)

    for key, value in update_data.items():
        setattr(supplier, key, value)

    db.commit()
    db.refresh(supplier)

    return supplier


@router.delete("/{supplier_id}")
def delete_supplier(
    supplier_id: int,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    admin_required(ctx)

    supplier = (
        db.query(Supplier)
        .filter(
            Supplier.id == supplier_id,
            Supplier.organization_id == ctx.organization_id,
        )
        .first()
    )

    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")

    db.delete(supplier)
    db.commit()

    return {"message": "Supplier deleted successfully"}
