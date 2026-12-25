from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthContext, get_current_org_id
from app.auth.permissions import require_roles
from app.database.database import get_db
from app.models.purchase_return_model import PurchaseReturn
from app.schemas.purchase_return_schema import (
    PurchaseReturnCreate,
    PurchaseReturnResponse,
)
from app.services.purchase_return_service import PurchaseReturnService

router = APIRouter(
    prefix="/purchase-returns",
    tags=["Purchase Returns"],
)


@router.post("/", response_model=PurchaseReturnResponse)
def create_purchase_return(
    return_data: PurchaseReturnCreate,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_roles("owner", "admin", "manager", "staff")),
):
    return PurchaseReturnService.create_purchase_return(
        db, return_data, ctx.user, org_id=ctx.organization_id
    )


@router.get("/", response_model=List[PurchaseReturnResponse])
def get_purchase_returns(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return (
        db.query(PurchaseReturn)
        .filter(PurchaseReturn.organization_id == org_id)
        .order_by(PurchaseReturn.return_date.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/{return_id}", response_model=PurchaseReturnResponse)
def get_purchase_return(
    return_id: int,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    purchase_return = (
        db.query(PurchaseReturn)
        .filter(
            PurchaseReturn.id == return_id,
            PurchaseReturn.organization_id == org_id,
        )
        .first()
    )
    if not purchase_return:
        raise HTTPException(status_code=404, detail="Purchase Return not found")
    return purchase_return
