from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthContext, get_current_membership, get_current_org_id
from app.auth.permissions import admin_required
from app.database.database import get_db
from app.models.category_model import Category
from app.models.product_model import Product
from app.models.supplier_model import Supplier
from app.schemas.product_schema import (
    ProductAdjustStock,
    ProductCreate,
    ProductResponse,
    ProductUpdate,
)
from app.services.inventory_service import (
    InsufficientStockError,
    ProductNotFoundError,
    adjust_stock,
)

router = APIRouter(
    prefix="/products",
    tags=["Products"],
)


def _validate_product_refs(
    db: Session,
    org_id: int,
    category_id: int | None,
    supplier_id: int | None,
) -> None:
    if category_id is not None:
        cat = (
            db.query(Category.id)
            .filter(
                Category.id == category_id,
                Category.organization_id == org_id,
            )
            .first()
        )
        if not cat:
            raise HTTPException(status_code=404, detail="Category not found")
    if supplier_id is not None:
        sup = (
            db.query(Supplier.id)
            .filter(
                Supplier.id == supplier_id,
                Supplier.organization_id == org_id,
            )
            .first()
        )
        if not sup:
            raise HTTPException(status_code=404, detail="Supplier not found")


@router.post("/", response_model=ProductResponse)
def create_product(
    product: ProductCreate,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    admin_required(ctx)

    existing_product = (
        db.query(Product)
        .filter(
            Product.organization_id == ctx.organization_id,
            Product.sku == product.sku,
        )
        .first()
    )

    if existing_product:
        raise HTTPException(
            status_code=400,
            detail="Product with this SKU already exists",
        )

    _validate_product_refs(
        db=db,
        org_id=ctx.organization_id,
        category_id=getattr(product, "category_id", None),
        supplier_id=getattr(product, "supplier_id", None),
    )

    new_product = Product(
        **product.model_dump(),
        organization_id=ctx.organization_id,
    )

    db.add(new_product)
    db.commit()
    db.refresh(new_product)

    return new_product


@router.get("/", response_model=list[ProductResponse])
def get_products(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return (
        db.query(Product)
        .filter(Product.organization_id == org_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/{product_id}", response_model=ProductResponse)
def get_product(
    product_id: int,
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

    return product


@router.put("/{product_id}", response_model=ProductResponse)
def update_product(
    product_id: int,
    product_data: ProductUpdate,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    admin_required(ctx)

    product = (
        db.query(Product)
        .filter(
            Product.id == product_id,
            Product.organization_id == ctx.organization_id,
        )
        .first()
    )

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    update_data = product_data.model_dump(exclude_unset=True)

    # Enforce quantity rules: ignore direct stock modifications via general product update
    if "quantity" in update_data:
        del update_data["quantity"]

    if "sku" in update_data and update_data["sku"] is not None:
        dup_sku = (
            db.query(Product.id)
            .filter(
                Product.organization_id == ctx.organization_id,
                Product.sku == update_data["sku"],
                Product.id != product_id,
            )
            .first()
        )
        if dup_sku:
            raise HTTPException(
                status_code=400,
                detail="Product with this SKU already exists",
            )

    _validate_product_refs(
        db=db,
        org_id=ctx.organization_id,
        category_id=update_data.get("category_id"),
        supplier_id=update_data.get("supplier_id"),
    )

    for key, value in update_data.items():
        setattr(product, key, value)

    db.commit()
    db.refresh(product)

    return product


@router.post("/{product_id}/adjust", response_model=ProductResponse)
def adjust_product_stock(
    product_id: int,
    adjustment: ProductAdjustStock,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    admin_required(ctx)

    try:
        product = adjust_stock(
            db=db,
            product_id=product_id,
            quantity_changed=adjustment.quantity_changed,
            change_type=adjustment.change_type,
            reference_type="manual",
            reference_id=0,
            organization_id=ctx.organization_id,
            performed_by=ctx.user.id,
        )
        db.commit()
        db.refresh(product)
        return product
    except ProductNotFoundError as exc:
        db.rollback()
        raise HTTPException(status_code=404, detail=str(exc))
    except InsufficientStockError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/{product_id}")
def delete_product(
    product_id: int,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    admin_required(ctx)

    product = (
        db.query(Product)
        .filter(
            Product.id == product_id,
            Product.organization_id == ctx.organization_id,
        )
        .first()
    )

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    db.delete(product)
    db.commit()

    return {"message": "Product deleted successfully"}
