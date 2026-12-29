# Machine Learning & Demand Forecasting Methodology

## Overview

The demand forecasting pipeline resides under `ml/` and is imported directly by FastAPI (`backend/app/services/forecast_service.py`) rather than deployed as a separate microservice.

- **Dataset:** `ml/data/retail_store_inventory.csv` (synthetic daily retail inventory & sales dataset)
- **Active clean model:** `ml/models/catboost_demand_model_v3_clean.cbm` + `ml/models/catboost_v3_metadata.pkl` (32 causal features)
- **Production default:** `SMA-28` (`BASELINE_SMA28`) — used by default while CatBoost V3 remains selectable as `CATBOOST_V3_EXPERIMENTAL`
- **Notebooks:** `ml/notebooks/01_EDA_demand_forecasting.ipynb` through `10_Leakage_Free_Validation.ipynb`

## Data Leakage Remediation (V2 → V3)

An earlier experimental model (**V2**) included `Demand_Change_1 = Units Sold.diff(1)`, which leaked the current target value into the feature set and produced unrealistically optimistic validation error. That model is **not** used as the reported performance benchmark.

**V3** (`ml/src/feature_pipeline.py` & `ml/src/execute_validation_v3.py`) removes every leaky feature and enforces strictly causal preprocessing:
- **Calendar features:** year, month, day, day of week, week of year, quarter, weekend flag, season
- **Lag features:** `Lag_1`, `Lag_2`, `Lag_3`, `Lag_7`, `Lag_14`, `Lag_21`, `Lag_28` (strictly preceding `target_date`)
- **Rolling statistics:** 7/14/28-day means, 7/28-day standard deviations, 7-day min/max, momentum ratio, trend difference, and coefficient of variation — all computed over past observations only
- **Pricing & promotion features:** price, discount, holiday/promotion flag, effective price, competitor pricing ratios

## Leakage-Free 5-Fold Walk-Forward Evaluation (`ml/models/walk_forward_v3_metrics.csv`)

| Model | MAE | RMSE | WAPE (%) | R² |
| --- | ---: | ---: | ---: | ---: |
| Naive-1 | 120.28 | 154.20 | 87.94% | -1.05 |
| Seasonal Naive-7 | 118.31 | 151.72 | 86.50% | -0.98 |
| SMA-7 | 93.53 | 115.01 | 68.38% | -0.14 |
| SMA-28 *(Default Baseline)* | 89.84 | 109.68 | 65.68% | -0.04 |
| **CatBoost V3 (Causal)** | **89.32** | **108.22** | **65.30%** | **-0.01** |

### Honest Interpretation
- CatBoost V3 achieves a **marginal improvement** over `SMA-28` (`-0.52` MAE, `-1.47` RMSE, `-0.38 pp` WAPE).
- Near-zero negative R² values indicate the synthetic dataset has limited learnable signal beyond recent moving-average levels and weak weekly seasonality. R² is **not** an accuracy percentage.
- Forecasting is explicitly labeled **experimental** in both the API (`tags=["Forecasting (Experimental)"]`) and the UI (`ForecastNotice.jsx`).

## Cold-Start Handling & Runtime Integration

- `forecast_service.py` enforces a minimum continuous history window (at least 28 daily observations ending the day before `target_date`) for rolling/lag features.
- Products lacking sufficient history fall back cleanly or report readiness diagnostics via `GET /api/v1/forecast/readiness` and `GET /api/v1/forecast/readiness/{product_id}`.
- In the **NovaMart Retail** demo workspace, fast-moving SKUs include **120+ days** of continuous daily sales with weekly seasonality so recruiters can run live `CATBOOST_V3_EXPERIMENTAL` inference as well as `SMA-28` comparisons directly in the UI.
