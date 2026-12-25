from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_org_id
from app.database.database import get_db
from app.schemas.search_schema import SearchResponse
from app.services.search_service import SearchService

router = APIRouter(
    prefix="/search",
    tags=["Search"],
)


@router.get("", response_model=SearchResponse)
def global_search(
    q: str = Query(..., min_length=2, description="Search query"),
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    """Perform a tenant-scoped global search across domain entities."""
    results = SearchService.global_search(db=db, query=q, org_id=org_id)
    return SearchResponse(results=results)
