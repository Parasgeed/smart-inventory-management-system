from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthContext, get_current_membership, get_current_org_id
from app.auth.permissions import admin_required
from app.database.database import get_db
from app.models.category_model import Category
from app.schemas.category_schema import (
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
)

router = APIRouter(
    prefix="/categories",
    tags=["Categories"],
)


@router.post("/", response_model=CategoryResponse)
def create_category(
    category: CategoryCreate,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    admin_required(ctx)

    existing_category = (
        db.query(Category)
        .filter(
            Category.organization_id == ctx.organization_id,
            Category.name == category.name,
        )
        .first()
    )

    if existing_category:
        raise HTTPException(status_code=400, detail="Category already exists")

    new_category = Category(
        **category.model_dump(),
        organization_id=ctx.organization_id,
    )

    db.add(new_category)
    db.commit()
    db.refresh(new_category)

    return new_category


@router.get("/", response_model=list[CategoryResponse])
def get_categories(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return (
        db.query(Category)
        .filter(Category.organization_id == org_id)
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/{category_id}", response_model=CategoryResponse)
def get_category(
    category_id: int,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    category = (
        db.query(Category)
        .filter(
            Category.id == category_id,
            Category.organization_id == org_id,
        )
        .first()
    )

    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    return category


@router.put("/{category_id}", response_model=CategoryResponse)
def update_category(
    category_id: int,
    category_data: CategoryUpdate,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    admin_required(ctx)

    category = (
        db.query(Category)
        .filter(
            Category.id == category_id,
            Category.organization_id == ctx.organization_id,
        )
        .first()
    )

    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    if category_data.name:
        existing_category = (
            db.query(Category)
            .filter(
                Category.organization_id == ctx.organization_id,
                Category.name == category_data.name,
                Category.id != category_id,
            )
            .first()
        )

        if existing_category:
            raise HTTPException(
                status_code=400,
                detail="Category name already exists",
            )

    update_data = category_data.model_dump(exclude_unset=True)

    for key, value in update_data.items():
        setattr(category, key, value)

    db.commit()
    db.refresh(category)

    return category


@router.delete("/{category_id}")
def delete_category(
    category_id: int,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(get_current_membership),
):
    admin_required(ctx)

    category = (
        db.query(Category)
        .filter(
            Category.id == category_id,
            Category.organization_id == ctx.organization_id,
        )
        .first()
    )

    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    db.delete(category)
    db.commit()

    return {"message": "Category deleted successfully"}
