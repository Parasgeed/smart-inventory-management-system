import logging

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_org_id
from app.database.database import get_db
from app.schemas.forecast_schema import (
    BacktestRequest,
    BacktestResponse,
    CatalogReadinessAuditResponse,
    ForecastRequest,
    ForecastResponse,
    ReadinessDiagnosticResponse,
)
from app.services.forecast_eval_service import (
    assess_product_backtest_readiness,
    generate_catalog_readiness_audit,
    run_chronological_baseline_backtest,
)
from app.services.forecast_service import generate_forecast

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/forecast",
    tags=["Forecasting (Experimental)"],
)


@router.post("/demand", response_model=ForecastResponse)
def get_demand_forecast(
    request: ForecastRequest,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    """Generate a tenant-scoped experimental multi-day demand forecast."""
    try:
        result = generate_forecast(
            db=db,
            product_id=request.product_id,
            horizon_days=request.horizon_days,
            holiday_flag=request.holiday_flag,
            discount_pct=request.discount_pct,
            model_preference=request.model_preference or "BASELINE_SMA28",
            organization_id=org_id,
        )
        return ForecastResponse(**result)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except Exception as exc:
        logger.error("Forecasting engine error: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Forecasting engine encountered an internal error.",
        )


@router.get("/readiness", response_model=CatalogReadinessAuditResponse)
def get_catalog_readiness(
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    """Retrieve read-only dataset readiness audit scoped to caller's org."""
    try:
        return generate_catalog_readiness_audit(db=db, organization_id=org_id)
    except Exception as exc:
        logger.error("Readiness audit error: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Readiness audit encountered an internal error.",
        )


@router.get("/readiness/{product_id}", response_model=ReadinessDiagnosticResponse)
def get_product_readiness(
    product_id: int = Path(..., gt=0, description="Database Product ID"),
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    """Retrieve tenant-scoped forecasting readiness diagnostic for a product."""
    try:
        return assess_product_backtest_readiness(
            db=db, product_id=product_id, organization_id=org_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except Exception as exc:
        logger.error("Product readiness diagnostic error: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Product readiness diagnostic encountered an internal error.",
        )


@router.post("/backtest", response_model=BacktestResponse)
def execute_baseline_backtest(
    request: BacktestRequest,
    db: Session = Depends(get_db),
    org_id: int = Depends(get_current_org_id),
):
    """Execute tenant-scoped chronological baseline backtest."""
    try:
        return run_chronological_baseline_backtest(
            db=db,
            product_id=request.product_id,
            holdout_days=request.holdout_days,
            min_pre_holdout_history=request.min_pre_holdout_history,
            organization_id=org_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except Exception as exc:
        logger.error("Backtesting error: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Backtesting encountered an internal error.",
        )
