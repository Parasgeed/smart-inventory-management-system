from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthContext, get_current_org_id
from app.auth.permissions import require_roles
from app.database.database import get_db
from app.schemas.customer_schema import (
    CustomerCreate,
    CustomerPaginatedResponse,
    CustomerResponse,
    CustomerUpdate,
)
from app.services.customer_service import CustomerService

router = APIRouter(prefix="/customers", tags=["Customers"])


@router.post("/", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
def create_customer(
    customer_in: CustomerCreate,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_roles("owner", "admin", "manager", "staff")),
):
    return CustomerService.create_customer(db, customer_in, org_id=ctx.organization_id)


@router.get("/", response_model=CustomerPaginatedResponse)
def get_customers(
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=100),
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    total, items = CustomerService.get_customers(
        db, org_id=org_id, skip=skip, limit=limit, search=search
    )
    return {
        "total": total,
        "page": (skip // limit) + 1 if limit > 0 else 1,
        "size": limit,
        "items": items,
    }


@router.get("/{customer_id}", response_model=CustomerResponse)
def get_customer(
    customer_id: int,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return CustomerService.get_customer_by_id(db, customer_id, org_id=org_id)


@router.put("/{customer_id}", response_model=CustomerResponse)
def update_customer(
    customer_id: int,
    customer_in: CustomerUpdate,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_roles("owner", "admin", "manager", "staff")),
):
    return CustomerService.update_customer(
        db, customer_id, customer_in, org_id=ctx.organization_id
    )


@router.delete("/{customer_id}", response_model=CustomerResponse)
def soft_delete_customer(
    customer_id: int,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_roles("owner", "admin", "manager")),
):
    return CustomerService.soft_delete_customer(db, customer_id, org_id=ctx.organization_id)
