"""
2027 Crime Time-Series Forecasting Engine using Prophet and Scikit-learn.
Trains on monthly historical records from the active dataset, evaluates error metrics
(MAE, RMSE, MSE), generates Jan–Dec 2027 estimates with uncertainty intervals,
and computes area-level 2027 geographical estimates when location data suffices.
"""

from __future__ import annotations

import logging
import warnings
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error

# Silence verbose cmdstanpy/prophet logs
logging.getLogger("prophet").setLevel(logging.WARNING)
logging.getLogger("cmdstanpy").setLevel(logging.WARNING)

try:
    from prophet import Prophet

    PROPHET_AVAILABLE = True
except Exception:
    PROPHET_AVAILABLE = False

MONTH_NAMES_2027 = [
    "2027-01", "2027-02", "2027-03", "2027-04", "2027-05", "2027-06",
    "2027-07", "2027-08", "2027-09", "2027-10", "2027-11", "2027-12",
]
MONTH_LABELS_2027 = [
    "Jan 2027", "Feb 2027", "Mar 2027", "Apr 2027", "May 2027", "Jun 2027",
    "Jul 2027", "Aug 2027", "Sep 2027", "Oct 2027", "Nov 2027", "Dec 2027",
]


def _build_monthly_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate incident DataFrame into a continuous monthly ds/y series."""
    start = df["date"].min().to_period("M").to_timestamp()
    end = df["date"].max().to_period("M").to_timestamp()
    all_months = pd.date_range(start=start, end=end, freq="MS")

    counts = df.groupby(df["date"].dt.to_period("M").dt.to_timestamp())["record_id"].count()
    series = pd.DataFrame({"ds": all_months})
    series["y"] = series["ds"].map(counts).fillna(0).astype(float)
    return series


def _fit_sklearn_ridge_fourier(train_df: pd.DataFrame, future_dates: pd.DatetimeIndex) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Scikit-learn Ridge regression with trend + Fourier annual seasonality."""
    def _features(dates: pd.DatetimeIndex, t0: pd.Timestamp) -> np.ndarray:
        t = ((dates - t0).days / 30.4375).to_numpy(dtype=float)
        m = dates.month.to_numpy(dtype=float)
        return np.column_stack([
            t,
            np.sin(2 * np.pi * m / 12.0),
            np.cos(2 * np.pi * m / 12.0),
            np.sin(4 * np.pi * m / 12.0),
            np.cos(4 * np.pi * m / 12.0),
        ])

    t0 = train_df["ds"].min()
    X_train = _features(pd.DatetimeIndex(train_df["ds"]), t0)
    y_train = train_df["y"].to_numpy(dtype=float)

    model = Ridge(alpha=3.0)
    model.fit(X_train, y_train)

    resid_std = float(np.std(y_train - model.predict(X_train)))
    X_fut = _features(future_dates, t0)
    yhat = np.maximum(0.0, model.predict(X_fut))
    margin = 1.28 * max(resid_std, 1.5)  # ~80% prediction interval aligned with Prophet default
    lower = np.maximum(0.0, yhat - margin)
    upper = yhat + margin
    return yhat, lower, upper


def _fit_prophet_forecast(
    train_df: pd.DataFrame, future_dates: pd.DatetimeIndex
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, str]:
    """Train regularized Prophet on monthly counts and predict future_dates, with Scikit-learn fallback."""
    if PROPHET_AVAILABLE and len(train_df) >= 6:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                model = Prophet(
                    yearly_seasonality=False,
                    weekly_seasonality=False,
                    daily_seasonality=False,
                    seasonality_mode="additive",
                    changepoint_prior_scale=0.05,
                    seasonality_prior_scale=1.0,
                    interval_width=0.80,
                )
                # Low-order Fourier yearly seasonality avoids overfitting on 18-24 monthly points
                model.add_seasonality(name="yearly", period=365.25, fourier_order=2)
                model.fit(train_df[["ds", "y"]])
                fut = pd.DataFrame({"ds": future_dates})
                pred = model.predict(fut)
                yhat = np.maximum(0.0, pred["yhat"].to_numpy(dtype=float))
                lower = np.maximum(0.0, pred["yhat_lower"].to_numpy(dtype=float))
                upper = np.maximum(yhat, pred["yhat_upper"].to_numpy(dtype=float))
                return yhat, lower, upper, "Prophet (Regularized Yearly Seasonality)"
        except Exception:
            pass

    yhat, lower, upper = _fit_sklearn_ridge_fourier(train_df, future_dates)
    return yhat, lower, upper, "Scikit-learn Ridge Fourier Time-Series"


def _evaluate_model(monthly_df: pd.DataFrame) -> Dict[str, Any]:
    """Perform temporal holdout validation on the trailing months to compute MAE, RMSE, MSE."""
    n = len(monthly_df)
    if n < 8:
        # Insufficient length for meaningful holdout; evaluate in-sample fit
        yhat, _, _, model_name = _fit_prophet_forecast(monthly_df, pd.DatetimeIndex(monthly_df["ds"]))
        y_true = monthly_df["y"].to_numpy(dtype=float)
        mae = float(mean_absolute_error(y_true, yhat))
        mse = float(mean_squared_error(y_true, yhat))
        rmse = float(np.sqrt(mse))
        return {
            "evaluation_type": "In-sample fit (fewer than 8 monthly intervals)",
            "holdout_months": 0,
            "mae": round(mae, 2),
            "rmse": round(rmse, 2),
            "mse": round(mse, 2),
            "mape_pct": round(float(np.mean(np.abs((y_true - yhat) / np.maximum(y_true, 1.0))) * 100.0), 2),
            "model_used": model_name,
        }

    holdout_size = min(6, max(3, n // 4))
    train = monthly_df.iloc[:-holdout_size].copy()
    test = monthly_df.iloc[-holdout_size:].copy()

    yhat_prophet, _, _, model_name = _fit_prophet_forecast(train, pd.DatetimeIndex(test["ds"]))
    yhat_ridge, _, _ = _fit_sklearn_ridge_fourier(train, pd.DatetimeIndex(test["ds"]))

    y_true = test["y"].to_numpy(dtype=float)
    mae_p = float(mean_absolute_error(y_true, yhat_prophet))
    mse_p = float(mean_squared_error(y_true, yhat_prophet))
    rmse_p = float(np.sqrt(mse_p))

    mae_r = float(mean_absolute_error(y_true, yhat_ridge))
    rmse_r = float(np.sqrt(mean_squared_error(y_true, yhat_ridge)))

    mape_p = float(np.mean(np.abs((y_true - yhat_prophet) / np.maximum(y_true, 1.0))) * 100.0)

    return {
        "evaluation_type": f"Temporal Holdout Validation (last {holdout_size} historical months)",
        "holdout_months": int(holdout_size),
        "mae": round(mae_p, 2),
        "rmse": round(rmse_p, 2),
        "mse": round(mse_p, 2),
        "mape_pct": round(mape_p, 2),
        "model_used": model_name,
        "baseline_comparison": {
            "model": "Scikit-learn Ridge Fourier",
            "mae": round(mae_r, 2),
            "rmse": round(rmse_r, 2),
        },
        "holdout_actual_vs_pred": [
            {
                "year_month": d.strftime("%Y-%m"),
                "actual": int(round(a)),
                "predicted": round(float(p), 1),
            }
            for d, a, p in zip(test["ds"], y_true, yhat_prophet)
        ],
    }


class CrimeForecastEngine:
    """Caches and serves 2027 crime forecasts for overall, category, and area levels."""

    def __init__(self) -> None:
        self._cache: Dict[str, Dict[str, Any]] = {}

    def clear_cache(self) -> None:
        self._cache.clear()

    def forecast_2027(self, df: pd.DataFrame, category: Optional[str] = None) -> Dict[str, Any]:
        """Generate 2027 Jan–Dec forecast estimates for all crimes or a selected category."""
        cat_key = (category or "All").strip()
        if cat_key in self._cache:
            return self._cache[cat_key]

        if cat_key.lower() != "all":
            sub_df = df[df["crime_type"].str.lower() == cat_key.lower()].copy()
        else:
            sub_df = df.copy()

        if sub_df.empty:
            return {
                "supported": False,
                "category": cat_key,
                "error": f"No historical records found for category '{cat_key}'.",
            }

        monthly_df = _build_monthly_frame(sub_df)
        if len(monthly_df) < 6 or len(sub_df) < 20:
            return {
                "supported": False,
                "category": cat_key,
                "error": (
                    f"Insufficient historical data for '{cat_key}' ({len(sub_df)} records across "
                    f"{len(monthly_df)} months). At least 20 records and 6 months are required."
                ),
            }

        metrics = _evaluate_model(monthly_df)

        # Build timeline from first historical month through Dec 2027 so bridge years (2025-2026) and 2027 are continuous
        target_2027_dates = pd.date_range("2027-01-01", "2027-12-01", freq="MS")
        last_hist_date = monthly_df["ds"].max()
        bridge_and_2027 = pd.date_range(
            start=last_hist_date + pd.offsets.MonthBegin(1),
            end=pd.Timestamp("2027-12-01"),
            freq="MS",
        )
        if len(bridge_and_2027) == 0:
            bridge_and_2027 = target_2027_dates

        yhat_fut, lower_fut, upper_fut, model_name = _fit_prophet_forecast(monthly_df, bridge_and_2027)

        future_map = {
            d.strftime("%Y-%m"): {
                "year_month": d.strftime("%Y-%m"),
                "label": d.strftime("%b %Y"),
                "estimated_count": round(float(y), 1),
                "lower_bound": round(float(lo), 1),
                "upper_bound": round(float(hi), 1),
            }
            for d, y, lo, hi in zip(bridge_and_2027, yhat_fut, lower_fut, upper_fut)
        }

        monthly_2027 = []
        for ym, lbl in zip(MONTH_NAMES_2027, MONTH_LABELS_2027):
            item = future_map.get(ym)
            if item:
                monthly_2027.append(item)

        total_2027_est = round(sum(m["estimated_count"] for m in monthly_2027), 1)
        avg_2027_est = round(total_2027_est / max(1, len(monthly_2027)), 1)
        peak_2027 = max(monthly_2027, key=lambda x: x["estimated_count"]) if monthly_2027 else None
        low_2027 = min(monthly_2027, key=lambda x: x["estimated_count"]) if monthly_2027 else None

        # Historical yearly totals vs 2027 annual estimate
        hist_yearly = (
            sub_df.groupby("year")["record_id"].count().sort_index().to_dict()
        )
        year_comparison = [
            {"year": str(int(y)), "total": int(c), "is_estimate": False}
            for y, c in hist_yearly.items()
        ]
        year_comparison.append(
            {"year": "2027 (Est.)", "total": round(total_2027_est), "is_estimate": True}
        )

        # Category list eligible for category-level forecasting
        cat_counts = df["crime_type"].value_counts()
        eligible_categories = ["All"] + [str(c) for c, cnt in cat_counts.items() if cnt >= 24]

        # Historical series + 2027 forecast timeline for charting
        historical_timeline = [
            {
                "year_month": d.strftime("%Y-%m"),
                "label": d.strftime("%b %Y"),
                "actual": int(round(y)),
            }
            for d, y in zip(monthly_df["ds"], monthly_df["y"])
        ]

        # Area-level 2027 geographical forecast (only if All categories or general support)
        area_forecast = self._compute_area_2027_forecasts(df) if cat_key.lower() == "all" else None

        result = {
            "supported": True,
            "category": cat_key,
            "model_name": model_name,
            "disclaimer": (
                "All 2027 figures are model-generated statistical estimates with 80% uncertainty intervals "
                "derived from historical patterns. They are NOT confirmed future crime counts."
            ),
            "summary": {
                "estimated_total_2027": round(total_2027_est),
                "estimated_monthly_avg_2027": avg_2027_est,
                "peak_month_2027": peak_2027,
                "lowest_month_2027": low_2027,
                "historical_months_used": int(len(monthly_df)),
                "historical_records_used": int(len(sub_df)),
            },
            "metrics": metrics,
            "historical_timeline": historical_timeline,
            "bridge_timeline": [v for k, v in sorted(future_map.items()) if k < "2027-01"],
            "monthly_2027": monthly_2027,
            "year_comparison": year_comparison,
            "eligible_categories": eligible_categories,
            "area_forecast": area_forecast,
        }
        self._cache[cat_key] = result
        return result

    def _compute_area_2027_forecasts(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Compute area-level 2027 monthly estimates using each area's verified centroid coordinates
        and area-specific historical time-series / seasonal allocation.
        Never invents coordinates for areas without valid geo points.
        """
        valid_geo = df[df["has_valid_geo"]].copy()
        if valid_geo.empty:
            return {
                "supported": False,
                "reason": "The active dataset does not contain sufficient validated latitude/longitude coordinates for geographical forecasting.",
                "areas": [],
            }

        area_groups = valid_geo.groupby("area")
        eligible_areas = [a for a, g in area_groups if len(g) >= 24]
        if len(eligible_areas) < 2:
            return {
                "supported": False,
                "reason": "Too few areas meet the minimum threshold (24+ geolocated historical records) for reliable area-level forecasting.",
                "areas": [],
            }

        area_rows = []
        for area_name in sorted(eligible_areas):
            adf = valid_geo[valid_geo["area"] == area_name]
            lat = round(float(adf["latitude"].mean()), 6)
            lon = round(float(adf["longitude"].mean()), 6)
            hist_total = int(len(adf))
            hist_monthly_avg = round(hist_total / max(1, adf["year_month"].nunique()), 2)

            monthly_df = _build_monthly_frame(adf)
            target_dates = pd.date_range("2027-01-01", "2027-12-01", freq="MS")
            yhat, lo, hi = _fit_sklearn_ridge_fourier(monthly_df, target_dates)

            monthly_est = {}
            for d, val, l_val, h_val in zip(target_dates, yhat, lo, hi):
                ym = d.strftime("%Y-%m")
                monthly_est[ym] = {
                    "estimated_count": round(float(val), 1),
                    "lower_bound": round(float(l_val), 1),
                    "upper_bound": round(float(h_val), 1),
                }

            est_2027_total = round(sum(v["estimated_count"] for v in monthly_est.values()), 1)
            est_2027_monthly_avg = round(est_2027_total / 12.0, 2)
            change_pct = (
                round(((est_2027_monthly_avg - hist_monthly_avg) / hist_monthly_avg) * 100.0, 1)
                if hist_monthly_avg > 0
                else 0.0
            )

            area_rows.append(
                {
                    "area": area_name,
                    "lat": lat,
                    "lon": lon,
                    "historical_total": hist_total,
                    "historical_monthly_avg": hist_monthly_avg,
                    "estimated_2027_total": round(est_2027_total),
                    "estimated_2027_monthly_avg": est_2027_monthly_avg,
                    "monthly_change_pct": change_pct,
                    "top_category": adf["crime_type"].value_counts().index[0],
                    "avg_severity": round(float(adf["crime_severity"].mean()), 2)
                    if adf["crime_severity"].notna().any()
                    else None,
                    "monthly_2027": monthly_est,
                }
            )

        area_rows.sort(key=lambda x: x["estimated_2027_total"], reverse=True)
        return {
            "supported": True,
            "model": "Area-Level Seasonal Ridge Time-Series on Verified Coordinates",
            "disclaimer": (
                "Area markers use empirical historical centroids from the active dataset and display "
                "2027 model estimates, not confirmed future counts or exact future incident addresses."
            ),
            "areas": area_rows,
        }
