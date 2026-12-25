from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import AuthContext, get_current_org_id
from app.auth.permissions import require_roles
from app.database.database import get_db
from app.models.sales_return_model import SalesReturn
from app.schemas.sales_return_schema import SalesReturnCreate, SalesReturnResponse
from app.services.sales_return_service import SalesReturnService

router = APIRouter(
    prefix="/sales-returns",
    tags=["Sales Returns"],
)


@router.post("/", response_model=SalesReturnResponse)
def create_sales_return(
    return_data: SalesReturnCreate,
    db: Session = Depends(get_db),
    ctx: AuthContext = Depends(require_roles("owner", "admin", "manager", "staff")),
):
    return SalesReturnService.create_sales_return(
        db, return_data, ctx.user, org_id=ctx.organization_id
    )


@router.get("/", response_model=List[SalesReturnResponse])
def get_sales_returns(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    return (
        db.query(SalesReturn)
        .filter(SalesReturn.organization_id == org_id)
        .order_by(SalesReturn.return_date.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/{return_id}", response_model=SalesReturnResponse)
def get_sales_return(
    return_id: int,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    sales_return = (
        db.query(SalesReturn)
        .filter(
            SalesReturn.id == return_id,
            SalesReturn.organization_id == org_id,
        )
        .first()
    )
    if not sales_return:
        raise HTTPException(status_code=404, detail="Sales Return not found")
    return sales_return
