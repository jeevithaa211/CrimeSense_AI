"""
Core statistical analytics, anomaly detection, smart comparison, calendar aggregation,
and geospatial payload builders for CrimeSense AI.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd


def _safe_float(val: Any, digits: int = 2) -> Optional[float]:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    try:
        return round(float(val), digits)
    except (TypeError, ValueError):
        return None


def compute_dashboard_summary(df: pd.DataFrame) -> Dict[str, Any]:
    """Compute all dashboard KPIs and chart series from the active DataFrame."""
    if df.empty:
        return {"total_incidents": 0, "empty": True}

    total_incidents = int(len(df))

    # Monthly series sorted chronologically
    monthly = (
        df.groupby("year_month", as_index=False)
        .agg(
            count=("record_id", "count"),
            avg_severity=("crime_severity", "mean"),
        )
        .sort_values("year_month")
    )
    monthly_series = [
        {
            "year_month": row["year_month"],
            "count": int(row["count"]),
            "avg_severity": _safe_float(row["avg_severity"]),
        }
        for _, row in monthly.iterrows()
    ]

    avg_monthly = round(float(monthly["count"].mean()), 1) if not monthly.empty else 0.0
    peak_month_row = monthly.loc[monthly["count"].idxmax()] if not monthly.empty else None
    low_month_row = monthly.loc[monthly["count"].idxmin()] if not monthly.empty else None

    # Yearly comparison
    yearly = (
        df.groupby("year", as_index=False)
        .agg(count=("record_id", "count"), avg_severity=("crime_severity", "mean"))
        .sort_values("year")
    )
    yearly_series = [
        {
            "year": int(row["year"]),
            "count": int(row["count"]),
            "avg_severity": _safe_float(row["avg_severity"]),
        }
        for _, row in yearly.iterrows()
    ]

    yoy_change_pct = None
    if len(yearly_series) >= 2:
        prev_c = yearly_series[-2]["count"]
        curr_c = yearly_series[-1]["count"]
        if prev_c > 0:
            yoy_change_pct = round(((curr_c - prev_c) / prev_c) * 100.0, 2)

    # Category distribution
    cat_df = (
        df.groupby("crime_type", as_index=False)
        .agg(count=("record_id", "count"), avg_severity=("crime_severity", "mean"))
        .sort_values("count", ascending=False)
    )
    category_distribution = [
        {
            "crime_type": row["crime_type"],
            "count": int(row["count"]),
            "share_pct": round((int(row["count"]) / total_incidents) * 100.0, 2),
            "avg_severity": _safe_float(row["avg_severity"]),
        }
        for _, row in cat_df.iterrows()
    ]

    # Area-wise statistics
    area_df = (
        df.groupby("area", as_index=False)
        .agg(
            count=("record_id", "count"),
            avg_severity=("crime_severity", "mean"),
            lat=("latitude", "mean"),
            lon=("longitude", "mean"),
            valid_geo=("has_valid_geo", "sum"),
        )
        .sort_values("count", ascending=False)
    )
    area_distribution = [
        {
            "area": row["area"],
            "count": int(row["count"]),
            "share_pct": round((int(row["count"]) / total_incidents) * 100.0, 2),
            "avg_severity": _safe_float(row["avg_severity"]),
            "lat": _safe_float(row["lat"], 6),
            "lon": _safe_float(row["lon"], 6),
            "valid_geo_count": int(row["valid_geo"]),
        }
        for _, row in area_df.iterrows()
    ]

    # Multi-year monthly seasonal profile (Jan..Dec by year)
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    yearly_monthly = {}
    for yr in sorted(df["year"].unique()):
        sub = df[df["year"] == yr].groupby("month")["record_id"].count().to_dict()
        yearly_monthly[str(int(yr))] = [int(sub.get(m, 0)) for m in range(1, 13)]

    return {
        "empty": False,
        "total_incidents": total_incidents,
        "unique_categories": int(df["crime_type"].nunique()),
        "unique_areas": int(df["area"].nunique()),
        "months_covered": int(len(monthly_series)),
        "avg_monthly_incidents": avg_monthly,
        "avg_severity": _safe_float(df["crime_severity"].mean()),
        "peak_month": {
            "year_month": str(peak_month_row["year_month"]),
            "count": int(peak_month_row["count"]),
        }
        if peak_month_row is not None
        else None,
        "lowest_month": {
            "year_month": str(low_month_row["year_month"]),
            "count": int(low_month_row["count"]),
        }
        if low_month_row is not None
        else None,
        "top_category": category_distribution[0] if category_distribution else None,
        "top_area": area_distribution[0] if area_distribution else None,
        "yoy_change_pct": yoy_change_pct,
        "monthly_series": monthly_series,
        "yearly_series": yearly_series,
        "yearly_monthly_comparison": {
            "labels": month_names,
            "by_year": yearly_monthly,
        },
        "category_distribution": category_distribution,
        "area_distribution": area_distribution,
    }


def compute_deep_analysis(df: pd.DataFrame) -> Dict[str, Any]:
    """Compute deeper temporal, environmental, and anomaly analytics."""
    if df.empty:
        return {"empty": True}

    # Hourly profile
    hourly_counts = [0] * 24
    if df["hour"].notna().any():
        grp = df.dropna(subset=["hour"]).groupby(df["hour"].dropna().astype(int))["record_id"].count()
        for h, cnt in grp.items():
            if 0 <= int(h) <= 23:
                hourly_counts[int(h)] = int(cnt)

    # Day of week profile
    dow_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    dow_grp = df.groupby("day_of_week")["record_id"].count().to_dict()
    weekday_series = [{"day": d, "count": int(dow_grp.get(d, 0))} for d in dow_order]

    # Day vs Night
    day_night = None
    if df["is_night"].notna().any():
        night_count = int((df["is_night"] == 1).sum())
        day_count = int((df["is_night"] == 0).sum())
        day_night = {
            "day": day_count,
            "night": night_count,
            "night_pct": round((night_count / max(1, day_count + night_count)) * 100.0, 2),
        }

    # Category vs Area top matrix
    top_areas = df["area"].value_counts().head(8).index.tolist()
    top_cats = df["crime_type"].value_counts().head(6).index.tolist()
    pivot = (
        df[df["area"].isin(top_areas) & df["crime_type"].isin(top_cats)]
        .pivot_table(index="area", columns="crime_type", values="record_id", aggfunc="count", fill_value=0)
    )
    matrix = {
        "areas": pivot.index.tolist(),
        "categories": pivot.columns.tolist(),
        "rows": [
            {"area": area, "counts": [int(pivot.loc[area, cat]) for cat in pivot.columns]}
            for area in pivot.index
        ],
    }

    # Environmental correlations with severity (when columns exist)
    env_summary = []
    env_cols = [
        ("lighting_score", "Lighting Score"),
        ("cctv_score", "CCTV Coverage Score"),
        ("crowd_density", "Crowd Density"),
        ("police_proximity", "Police Proximity Score"),
    ]
    for col, label in env_cols:
        if df[col].notna().any():
            corr = None
            if df["crime_severity"].notna().any():
                corr_val = df[[col, "crime_severity"]].dropna().corr().iloc[0, 1]
                corr = _safe_float(corr_val, 3)
            env_summary.append(
                {
                    "metric": label,
                    "field": col,
                    "mean": _safe_float(df[col].mean(), 3),
                    "min": _safe_float(df[col].min(), 3),
                    "max": _safe_float(df[col].max(), 3),
                    "severity_corr": corr,
                }
            )

    anomalies = detect_monthly_anomalies(df)

    return {
        "empty": False,
        "hourly_labels": [f"{h:02d}:00" for h in range(24)],
        "hourly_counts": hourly_counts,
        "weekday_series": weekday_series,
        "day_night": day_night,
        "category_area_matrix": matrix,
        "environmental_summary": env_summary,
        "anomalies": anomalies,
    }


def detect_monthly_anomalies(df: pd.DataFrame, z_threshold: float = 1.45) -> Dict[str, Any]:
    """
    Detect statistically unusual monthly spikes or drops using Z-score and IQR fences.
    Clearly labels findings as historical statistical anomalies, not future predictions.
    """
    if df.empty:
        return {"points": [], "anomalies": [], "stats": {}}

    monthly = (
        df.groupby("year_month", as_index=False)["record_id"]
        .count()
        .rename(columns={"record_id": "count"})
        .sort_values("year_month")
        .reset_index(drop=True)
    )

    counts = monthly["count"].astype(float)
    mean_val = float(counts.mean())
    std_val = float(counts.std(ddof=0)) if len(counts) > 1 else 0.0
    q1, q3 = float(counts.quantile(0.25)), float(counts.quantile(0.75))
    iqr = q3 - q1
    upper_iqr = q3 + 1.5 * iqr
    lower_iqr = max(0.0, q1 - 1.5 * iqr)

    # 3-month rolling baseline for local deviation context
    monthly["rolling_mean"] = counts.rolling(window=3, min_periods=1, center=True).mean()

    points = []
    flagged = []
    for _, row in monthly.iterrows():
        cnt = int(row["count"])
        z = (cnt - mean_val) / std_val if std_val > 0 else 0.0
        pct_vs_mean = ((cnt - mean_val) / mean_val * 100.0) if mean_val > 0 else 0.0
        is_iqr_outlier = cnt > upper_iqr or cnt < lower_iqr
        is_z_anomaly = abs(z) >= z_threshold
        is_anomaly = bool(is_z_anomaly or is_iqr_outlier)

        direction = "normal"
        explanation = "Within expected historical monthly variation."
        if is_anomaly:
            if cnt >= mean_val:
                direction = "spike"
                explanation = (
                    f"Recorded count ({cnt}) is {abs(pct_vs_mean):.1f}% above the historical monthly average "
                    f"({mean_val:.1f}, Z-score = {z:+.2f})."
                )
            else:
                direction = "drop"
                explanation = (
                    f"Recorded count ({cnt}) is {abs(pct_vs_mean):.1f}% below the historical monthly average "
                    f"({mean_val:.1f}, Z-score = {z:+.2f})."
                )

        # Find top driver category/area for that month
        sub = df[df["year_month"] == row["year_month"]]
        top_cat = sub["crime_type"].value_counts().index[0] if not sub.empty else "N/A"
        top_area = sub["area"].value_counts().index[0] if not sub.empty else "N/A"

        item = {
            "year_month": row["year_month"],
            "count": cnt,
            "mean": round(mean_val, 2),
            "rolling_mean": round(float(row["rolling_mean"]), 2),
            "z_score": round(z, 2),
            "pct_vs_mean": round(pct_vs_mean, 1),
            "is_anomaly": is_anomaly,
            "direction": direction,
            "top_category": top_cat,
            "top_area": top_area,
            "explanation": explanation,
        }
        points.append(item)
        if is_anomaly:
            flagged.append(item)

    return {
        "note": (
            "Statistical anomaly detection flags historical months that deviate markedly from the "
            "dataset baseline. Anomalies reflect past recorded fluctuations, not future predictions."
        ),
        "stats": {
            "mean": round(mean_val, 2),
            "std": round(std_val, 2),
            "z_threshold": z_threshold,
            "upper_band": round(mean_val + z_threshold * std_val, 2),
            "lower_band": round(max(0.0, mean_val - z_threshold * std_val), 2),
            "anomaly_count": len(flagged),
        },
        "points": points,
        "anomalies": flagged,
    }


def build_map_records(df: pd.DataFrame, max_points: int = 2500) -> Dict[str, Any]:
    """Return validated geospatial markers and area summaries for Leaflet maps."""
    valid_geo = df[df["has_valid_geo"]].copy()
    total_filtered = int(len(df))
    mapped_count = int(len(valid_geo))

    if mapped_count > max_points:
        valid_geo = valid_geo.sample(n=max_points, random_state=42)

    markers = []
    for _, r in valid_geo.iterrows():
        markers.append(
            {
                "id": int(r["record_id"]),
                "lat": round(float(r["latitude"]), 6),
                "lon": round(float(r["longitude"]), 6),
                "crime_type": r["crime_type"],
                "area": r["area"],
                "date": r["date_str"],
                "time": r["time"] or (f"{int(r['hour']):02d}:00" if pd.notna(r["hour"]) else "N/A"),
                "year": int(r["year"]),
                "month": int(r["month"]),
                "severity": _safe_float(r["crime_severity"], 1),
                "lighting_score": _safe_float(r["lighting_score"], 2),
                "cctv_score": _safe_float(r["cctv_score"], 2),
                "crowd_density": _safe_float(r["crowd_density"], 2),
                "police_proximity": _safe_float(r["police_proximity"], 2),
                "is_night": int(r["is_night"]) if pd.notna(r["is_night"]) else None,
            }
        )

    area_stats = (
        df.groupby("area", as_index=False)
        .agg(
            count=("record_id", "count"),
            avg_severity=("crime_severity", "mean"),
            lat=("latitude", "mean"),
            lon=("longitude", "mean"),
        )
        .sort_values("count", ascending=False)
    )
    areas_payload = [
        {
            "area": row["area"],
            "count": int(row["count"]),
            "avg_severity": _safe_float(row["avg_severity"], 2),
            "lat": _safe_float(row["lat"], 6),
            "lon": _safe_float(row["lon"], 6),
        }
        for _, row in area_stats.iterrows()
    ]

    return {
        "total_filtered": total_filtered,
        "mapped_count": mapped_count,
        "has_geo": mapped_count > 0,
        "markers": markers,
        "area_summary": areas_payload,
        "disclaimer": (
            "Map and heatmap layers depict historical recorded incident counts and spatial concentration "
            "from the active dataset. They do not guarantee future safety or absolute risk."
        ),
    }


def compute_smart_comparison(
    df: pd.DataFrame,
    forecast_result: Dict[str, Any],
    mode: str,
    left_value: str,
    right_value: str,
) -> Dict[str, Any]:
    """Compare two months, two years, two crime categories, or historical vs 2027 forecast."""
    mode = (mode or "years").lower()

    if mode == "months":
        left_df = df[df["year_month"] == left_value]
        right_df = df[df["year_month"] == right_value]
        left_label, right_label = left_value, right_value
        return _format_two_slice_comparison(mode, left_label, left_df, right_label, right_df)

    if mode == "years":
        try:
            y1, y2 = int(left_value), int(right_value)
        except (TypeError, ValueError):
            years = sorted(df["year"].unique().tolist())
            y1 = int(years[0]) if years else 2023
            y2 = int(years[-1]) if years else 2024
        left_df = df[df["year"] == y1]
        right_df = df[df["year"] == y2]
        return _format_two_slice_comparison(mode, str(y1), left_df, str(y2), right_df)

    if mode == "categories":
        left_df = df[df["crime_type"] == left_value]
        right_df = df[df["crime_type"] == right_value]
        return _format_two_slice_comparison(mode, left_value, left_df, right_value, right_df)

    if mode == "historical_vs_2027":
        # Compare a selected historical year (or All Historical Avg) vs 2027 model estimates
        years = sorted(df["year"].unique().tolist())
        hist_year = int(left_value) if left_value and left_value.isdigit() else (int(years[-1]) if years else 2024)
        hist_df = df[df["year"] == hist_year]
        month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        hist_by_m = hist_df.groupby("month")["record_id"].count().to_dict()
        hist_monthly = [int(hist_by_m.get(m, 0)) for m in range(1, 13)]

        fc_monthly_rows = forecast_result.get("monthly_2027", [])
        fc_monthly = [round(float(r["estimated_count"]), 1) for r in fc_monthly_rows] if len(fc_monthly_rows) == 12 else [0.0] * 12

        hist_total = sum(hist_monthly)
        fc_total = round(sum(fc_monthly), 1)
        pct_diff = round(((fc_total - hist_total) / hist_total) * 100.0, 2) if hist_total > 0 else None

        return {
            "mode": "historical_vs_2027",
            "left_label": f"Historical {hist_year} (Actual)",
            "right_label": "2027 Forecast (Model Estimate)",
            "left_total": hist_total,
            "right_total": fc_total,
            "delta": round(fc_total - hist_total, 1),
            "pct_change": pct_diff,
            "labels": month_names,
            "left_series": hist_monthly,
            "right_series": fc_monthly,
            "is_forecast_comparison": True,
            "note": "2027 values are statistical time-series estimates, not confirmed future crime counts.",
        }

    return {"error": f"Unsupported comparison mode: {mode}"}


def _format_two_slice_comparison(
    mode: str,
    left_label: str,
    left_df: pd.DataFrame,
    right_label: str,
    right_df: pd.DataFrame,
) -> Dict[str, Any]:
    left_total = int(len(left_df))
    right_total = int(len(right_df))
    delta = right_total - left_total
    pct_change = round((delta / left_total) * 100.0, 2) if left_total > 0 else None

    if mode == "years":
        labels = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        l_map = left_df.groupby("month")["record_id"].count().to_dict()
        r_map = right_df.groupby("month")["record_id"].count().to_dict()
        left_series = [int(l_map.get(m, 0)) for m in range(1, 13)]
        right_series = [int(r_map.get(m, 0)) for m in range(1, 13)]
    else:
        # Compare across top categories
        combined = pd.concat([left_df, right_df], ignore_index=True)
        labels = combined["crime_type"].value_counts().index.tolist()[:10]
        if mode == "categories":
            # Compare across areas for two categories
            labels = combined["area"].value_counts().index.tolist()[:10]
            l_map = left_df.groupby("area")["record_id"].count().to_dict()
            r_map = right_df.groupby("area")["record_id"].count().to_dict()
        else:
            l_map = left_df.groupby("crime_type")["record_id"].count().to_dict()
            r_map = right_df.groupby("crime_type")["record_id"].count().to_dict()
        left_series = [int(l_map.get(lbl, 0)) for lbl in labels]
        right_series = [int(r_map.get(lbl, 0)) for lbl in labels]

    return {
        "mode": mode,
        "left_label": left_label,
        "right_label": right_label,
        "left_total": left_total,
        "right_total": right_total,
        "delta": delta,
        "pct_change": pct_change,
        "left_avg_severity": _safe_float(left_df["crime_severity"].mean()) if not left_df.empty else None,
        "right_avg_severity": _safe_float(right_df["crime_severity"].mean()) if not right_df.empty else None,
        "labels": labels,
        "left_series": left_series,
        "right_series": right_series,
        "is_forecast_comparison": False,
    }


def compute_calendar_data(df: pd.DataFrame, year: Optional[int] = None, month: Optional[int] = None) -> Dict[str, Any]:
    """Return daily incident counts and details for the Crime Pattern Calendar."""
    if df.empty:
        return {"days": {}, "years": [], "year": None, "month": None}

    years = sorted([int(y) for y in df["year"].unique()])
    target_year = year if (year in years) else years[-1]

    year_df = df[df["year"] == target_year]
    months_available = sorted([int(m) for m in year_df["month"].unique()])
    target_month = month if (month in months_available) else months_available[-1]

    month_df = year_df[year_df["month"] == target_month]
    daily = (
        month_df.groupby("date_str")
        .agg(
            count=("record_id", "count"),
            avg_severity=("crime_severity", "mean"),
        )
        .reset_index()
    )

    days_map: Dict[str, Any] = {}
    for _, row in daily.iterrows():
        d_str = row["date_str"]
        sub = month_df[month_df["date_str"] == d_str]
        cats = sub["crime_type"].value_counts().to_dict()
        areas = sub["area"].value_counts().to_dict()
        days_map[d_str] = {
            "date": d_str,
            "count": int(row["count"]),
            "avg_severity": _safe_float(row["avg_severity"]),
            "categories": {str(k): int(v) for k, v in cats.items()},
            "areas": {str(k): int(v) for k, v in areas.items()},
            "records": [
                {
                    "crime_type": r["crime_type"],
                    "area": r["area"],
                    "time": r["time"] or "N/A",
                    "severity": _safe_float(r["crime_severity"], 1),
                }
                for _, r in sub.head(15).iterrows()
            ],
        }

    return {
        "years": years,
        "months_available": months_available,
        "year": int(target_year),
        "month": int(target_month),
        "month_total": int(len(month_df)),
        "days": days_map,
    }
