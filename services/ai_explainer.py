"""
AI Crime Trend Explainer & Ask CrimeSense AI Chatbot.
Generates natural-language explanations and answers strictly grounded in
the active dataset statistics, anomaly detection, and 2027 forecast outputs.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

import pandas as pd

from services.analytics_engine import (
    compute_dashboard_summary,
    compute_deep_analysis,
    compute_smart_comparison,
)

MONTH_LOOKUP = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}


def generate_trend_explanations(
    df: pd.DataFrame,
    summary: Dict[str, Any],
    deep: Dict[str, Any],
    forecast: Dict[str, Any],
    audit: Dict[str, Any],
) -> Dict[str, Any]:
    """Produce structured, plain-English explanations from real dataset & model metrics."""
    if df.empty or summary.get("empty"):
        return {"sections": [], "headline": "No active dataset loaded."}

    sections: List[Dict[str, str]] = []

    # 1. Historical Volume & Yearly Comparison
    total = summary["total_incidents"]
    months = summary["months_covered"]
    avg_m = summary["avg_monthly_incidents"]
    peak = summary.get("peak_month")
    low = summary.get("lowest_month")
    yearly = summary.get("yearly_series", [])
    yoy = summary.get("yoy_change_pct")

    yearly_text = ""
    if len(yearly) >= 2 and yoy is not None:
        direction = "increased" if yoy > 0 else "decreased"
        yearly_text = (
            f" Comparing {yearly[-2]['year']} ({yearly[-2]['count']} records) to "
            f"{yearly[-1]['year']} ({yearly[-1]['count']} records), recorded incidents {direction} by "
            f"{abs(yoy):.2f}%."
        )
    elif len(yearly) == 1:
        yearly_text = f" All {yearly[0]['count']} records fall in {yearly[0]['year']}."

    sections.append(
        {
            "id": "historical_volume",
            "title": "Monthly & Yearly Incident Dynamics",
            "badge": "Historical Trend",
            "narrative": (
                f"Across {months} months ({audit.get('date_min')} to {audit.get('date_max')}), "
                f"the active dataset contains {total:,} recorded incidents, averaging {avg_m} incidents per month. "
                f"The highest monthly volume occurred in {peak['year_month']} ({peak['count']} incidents), "
                f"while the lowest occurred in {low['year_month']} ({low['count']} incidents).{yearly_text}"
            ),
        }
    )

    # 2. Crime Category Distribution
    cats = summary.get("category_distribution", [])
    if cats:
        top3 = ", ".join(f"{c['crime_type']} ({c['count']} / {c['share_pct']}%)" for c in cats[:3])
        bottom = cats[-1]
        sev_note = ""
        if summary.get("avg_severity") is not None:
            highest_sev = max(
                (c for c in cats if c.get("avg_severity") is not None),
                key=lambda x: x["avg_severity"],
                default=None,
            )
            if highest_sev:
                sev_note = (
                    f" Overall average severity score is {summary['avg_severity']}/10, with "
                    f"{highest_sev['crime_type']} carrying the highest category severity ({highest_sev['avg_severity']})."
                )
        sections.append(
            {
                "id": "category_summary",
                "title": "Crime Category Composition",
                "badge": "Category Analysis",
                "narrative": (
                    f"The dataset spans {len(cats)} distinct crime categories. The top three recorded categories "
                    f"are {top3}. At the lower end, {bottom['crime_type']} accounts for {bottom['count']} records "
                    f"({bottom['share_pct']}%).{sev_note}"
                ),
            }
        )

    # 3. Spatial / Area Concentration
    areas = summary.get("area_distribution", [])
    if areas:
        top_areas_txt = ", ".join(f"{a['area']} ({a['count']} records, {a['share_pct']}%)" for a in areas[:3])
        sections.append(
            {
                "id": "area_summary",
                "title": "Bengaluru Area Concentration",
                "badge": "Spatial Pattern",
                "narrative": (
                    f"Incidents are distributed across {len(areas)} recorded Bengaluru localities. "
                    f"The highest historical incident concentrations appear in {top_areas_txt}. "
                    f"Higher recorded counts often correlate with transit hubs, commercial density, and reporting volume—"
                    f"they summarize historical records rather than absolute safety guarantees."
                ),
            }
        )

    # 4. Unusual Trend / Anomaly Summary
    anomalies = deep.get("anomalies", {})
    flagged = anomalies.get("anomalies", [])
    if flagged:
        anom_items = "; ".join(
            f"{a['year_month']} ({a['count']} incidents, {a['pct_vs_mean']:+.1f}% vs mean, top driver: {a['top_category']})"
            for a in flagged[:4]
        )
        anom_text = (
            f"Statistical anomaly screening (Z-score >= {anomalies['stats'].get('z_threshold', 1.45)}) "
            f"identified {len(flagged)} historical month(s) with notable deviation from the monthly baseline "
            f"({anomalies['stats'].get('mean')} incidents): {anom_items}. "
            f"These reflect historical statistical fluctuations rather than future predictions."
        )
    else:
        anom_text = (
            f"No months breached the statistical anomaly threshold around the historical mean of "
            f"{anomalies.get('stats', {}).get('mean', avg_m)} incidents/month, indicating relatively steady monthly variance."
        )
    sections.append(
        {
            "id": "anomaly_summary",
            "title": "Unusual Historical Trend Detection",
            "badge": "Anomaly Check",
            "narrative": anom_text,
        }
    )

    # 5. 2027 Forecast & Model Evaluation
    if forecast.get("supported"):
        fsum = forecast["summary"]
        fmet = forecast["metrics"]
        peak_27 = fsum.get("peak_month_2027")
        low_27 = fsum.get("lowest_month_2027")
        sections.append(
            {
                "id": "forecast_2027",
                "title": "2027 Forecast Estimates Summary",
                "badge": "2027 Estimate",
                "narrative": (
                    f"Using {forecast['model_name']} trained on {fsum['historical_records_used']:,} historical records "
                    f"({fsum['historical_months_used']} months), the model estimates roughly {fsum['estimated_total_2027']:,} "
                    f"total incidents across 2027 (averaging {fsum['estimated_monthly_avg_2027']} per month). "
                    f"Estimated seasonal peaks occur around {peak_27['label']} (~{peak_27['estimated_count']} incidents, "
                    f"80% interval {peak_27['lower_bound']}–{peak_27['upper_bound']}) and lows around "
                    f"{low_27['label']} (~{low_27['estimated_count']}). These are statistical estimates, not confirmed counts."
                ),
            }
        )
        sections.append(
            {
                "id": "model_evaluation",
                "title": "Forecast Model Validation Metrics",
                "badge": "Model Accuracy",
                "narrative": (
                    f"Evaluated via {fmet['evaluation_type']}, the model achieved a Mean Absolute Error (MAE) of "
                    f"{fmet['mae']} incidents/month, Root Mean Squared Error (RMSE) of {fmet['rmse']}, and "
                    f"Mean Squared Error (MSE) of {fmet['mse']} (MAPE {fmet['mape_pct']}%). "
                    f"MAE measures average monthly deviation in incident counts, while RMSE penalizes larger seasonal misses."
                ),
            }
        )

    # 6. Temporal & Environmental Signals (Day/Night & Lighting/CCTV)
    dn = deep.get("day_night")
    if dn:
        sections.append(
            {
                "id": "temporal_env",
                "title": "Day vs Night & Environmental Context",
                "badge": "Temporal Context",
                "narrative": (
                    f"Of the recorded incidents, {dn['night']:,} ({dn['night_pct']}%) occurred during night hours "
                    f"compared to {dn['day']:,} during daytime. Environmental attributes in the dataset help contextualize "
                    f"when and where incidents are logged across Bengaluru."
                ),
            }
        )

    return {
        "headline": f"Automated Data-Backed Intelligence Briefing ({audit.get('filename')})",
        "sections": sections,
    }


def answer_chatbot_query(
    query: str,
    df: pd.DataFrame,
    forecast_2027: Dict[str, Any],
    audit: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Answer user questions strictly using the active dataset and trained 2027 forecast.
    Explicitly states when requested data is unavailable rather than inventing figures.
    """
    q_raw = (query or "").strip()
    q = q_raw.lower()
    if not q:
        return {
            "answer": "Please enter a question about Bengaluru crime trends, categories, areas, anomalies, or 2027 estimates.",
            "intent": "empty",
            "evidence": [],
        }

    if df.empty:
        return {
            "answer": "No dataset is currently loaded. Please upload a valid CSV or Excel dataset first.",
            "intent": "no_data",
            "evidence": [],
        }

    summary = compute_dashboard_summary(df)
    deep = compute_deep_analysis(df)

    # 1. Specific 2027 month forecast (e.g., "March 2027", "2027-03", "forecast 2027")
    if "2027" in q:
        matched_month = None
        for name, m_num in MONTH_LOOKUP.items():
            if re.search(rf"\b{name}\b", q):
                matched_month = m_num
                break
        if matched_month is None:
            m_iso = re.search(r"2027-(\d{2})", q)
            if m_iso and 1 <= int(m_iso.group(1)) <= 12:
                matched_month = int(m_iso.group(1))

        if not forecast_2027.get("supported"):
            return {
                "answer": f"2027 forecasting is unavailable for the active dataset: {forecast_2027.get('error', 'insufficient data')}.",
                "intent": "forecast_unavailable",
                "evidence": [],
            }

        monthly_27 = forecast_2027.get("monthly_2027", [])
        if matched_month is not None:
            target_ym = f"2027-{matched_month:02d}"
            row = next((r for r in monthly_27 if r["year_month"] == target_ym), None)
            if row:
                return {
                    "answer": (
                        f"For **{row['label']}**, the {forecast_2027['model_name']} model estimates "
                        f"**{row['estimated_count']}** crime incidents in Bengaluru "
                        f"(80% uncertainty interval: **{row['lower_bound']} to {row['upper_bound']}**). "
                        f"Note: This is a statistical model estimate, not a confirmed future crime count."
                    ),
                    "intent": "forecast_specific_month",
                    "evidence": [
                        f"Estimate: {row['estimated_count']}",
                        f"80% Interval: {row['lower_bound']} – {row['upper_bound']}",
                        f"Model: {forecast_2027['model_name']}",
                    ],
                }
            return {
                "answer": f"I could not find a forecast entry for {target_ym} in the model output.",
                "intent": "forecast_missing_month",
                "evidence": [],
            }

        # General 2027 forecast summary
        fsum = forecast_2027["summary"]
        fmet = forecast_2027["metrics"]
        peak = fsum["peak_month_2027"]
        low = fsum["lowest_month_2027"]
        return {
            "answer": (
                f"**2027 Forecasting Summary ({forecast_2027['model_name']}):**\n"
                f"- Estimated 2027 annual total: **{fsum['estimated_total_2027']:,} incidents** "
                f"(avg **{fsum['estimated_monthly_avg_2027']}/month**)\n"
                f"- Highest estimated month: **{peak['label']}** (~{peak['estimated_count']})\n"
                f"- Lowest estimated month: **{low['label']}** (~{low['estimated_count']})\n"
                f"- Validation metrics ({fmet['evaluation_type']}): **MAE = {fmet['mae']}**, "
                f"**RMSE = {fmet['rmse']}**, **MSE = {fmet['mse']}**\n\n"
                f"_Disclaimer: All 2027 numbers are statistical estimates, not confirmed future crime counts._"
            ),
            "intent": "forecast_summary",
            "evidence": [
                f"2027 Est. Total: {fsum['estimated_total_2027']}",
                f"MAE: {fmet['mae']}",
                f"RMSE: {fmet['rmse']}",
            ],
        }

    # 2. Heatmap explanation
    if "heatmap" in q or "heat map" in q:
        top_area = summary.get("top_area") or {}
        return {
            "answer": (
                f"The **Crime Heatmap** visualizes the spatial concentration of recorded crime incidents across Bengaluru "
                f"using color intensity (cooler teal/blue for lower concentration, warmer amber/red for denser clusters). "
                f"In the current dataset ({audit.get('valid_geo_rows', 0):,} geolocated records), the highest recorded "
                f"concentration is in **{top_area.get('area', 'N/A')}** ({top_area.get('count', 0)} records). "
                f"Important: High density on the heatmap reflects historical incident counts and reporting volume—it does "
                f"not label an area as permanently dangerous or guarantee safety elsewhere."
            ),
            "intent": "explain_heatmap",
            "evidence": [
                f"Geolocated records: {audit.get('valid_geo_rows', 0)}",
                f"Highest recorded area: {top_area.get('area', 'N/A')} ({top_area.get('count', 0)})",
            ],
        }

    # 3. Compare two years
    years_found = [int(y) for y in re.findall(r"\b(20\d{2})\b", q)]
    if ("compare" in q or "comparison" in q or "vs" in q or "versus" in q) and len(years_found) >= 2:
        y1, y2 = years_found[0], years_found[1]
        avail_years = set(summary["yearly_series"][i]["year"] for i in range(len(summary["yearly_series"])))
        missing = [str(y) for y in (y1, y2) if y not in avail_years]
        if missing:
            return {
                "answer": (
                    f"Cannot compare {y1} and {y2} directly because year(s) **{', '.join(missing)}** "
                    f"are not present in the active dataset (available years: {', '.join(map(str, sorted(avail_years)))})."
                ),
                "intent": "compare_years_missing",
                "evidence": [],
            }
        comp = compute_smart_comparison(df, forecast_2027, "years", str(y1), str(y2))
        direction = "increase" if comp["delta"] > 0 else ("decrease" if comp["delta"] < 0 else "no change")
        return {
            "answer": (
                f"**Year Comparison ({y1} vs {y2}):**\n"
                f"- **{y1}**: {comp['left_total']:,} recorded incidents (avg severity {comp['left_avg_severity']})\n"
                f"- **{y2}**: {comp['right_total']:,} recorded incidents (avg severity {comp['right_avg_severity']})\n"
                f"- Net change: **{comp['delta']:+,} incidents** ({comp['pct_change']:+.2f}%, {direction})."
            ),
            "intent": "compare_years",
            "evidence": [
                f"{y1}: {comp['left_total']}",
                f"{y2}: {comp['right_total']}",
                f"Change: {comp['pct_change']:+.2f}%",
            ],
        }

    if "compare" in q and "year" in q:
        yearly = summary.get("yearly_series", [])
        if len(yearly) >= 2:
            y1, y2 = yearly[0]["year"], yearly[-1]["year"]
            comp = compute_smart_comparison(df, forecast_2027, "years", str(y1), str(y2))
            return {
                "answer": (
                    f"Comparing available years **{y1}** ({comp['left_total']:,} incidents) and **{y2}** "
                    f"({comp['right_total']:,} incidents): total recorded volume changed by **{comp['delta']:+,}** "
                    f"({comp['pct_change']:+.2f}%)."
                ),
                "intent": "compare_years_auto",
                "evidence": [f"{y1}: {comp['left_total']}", f"{y2}: {comp['right_total']}"],
            }

    # 4. Specific area lookup
    areas_list = summary.get("area_distribution", [])
    matched_area = next(
        (a for a in areas_list if a["area"].lower() in q),
        None,
    )
    if matched_area:
        area_df = df[df["area"] == matched_area["area"]]
        top_cats = area_df["crime_type"].value_counts().head(3)
        cat_txt = ", ".join(f"{k} ({v})" for k, v in top_cats.items())
        return {
            "answer": (
                f"**Area Summary — {matched_area['area']}:**\n"
                f"- Total recorded incidents: **{matched_area['count']:,}** ({matched_area['share_pct']}% of dataset)\n"
                f"- Average crime severity: **{matched_area['avg_severity']}**\n"
                f"- Top recorded categories: {cat_txt}"
            ),
            "intent": "area_lookup",
            "evidence": [
                f"Area: {matched_area['area']}",
                f"Records: {matched_area['count']}",
                f"Share: {matched_area['share_pct']}%",
            ],
        }

    # 5. Specific crime category lookup
    cats_list = summary.get("category_distribution", [])
    matched_cat = next((c for c in cats_list if c["crime_type"].lower() in q), None)
    if matched_cat:
        cat_df = df[df["crime_type"] == matched_cat["crime_type"]]
        top_areas = cat_df["area"].value_counts().head(3)
        area_txt = ", ".join(f"{k} ({v})" for k, v in top_areas.items())
        return {
            "answer": (
                f"**Category Summary — {matched_cat['crime_type']}:**\n"
                f"- Recorded incidents: **{matched_cat['count']:,}** ({matched_cat['share_pct']}% of total)\n"
                f"- Average severity: **{matched_cat['avg_severity']}**\n"
                f"- Most frequent areas: {area_txt}"
            ),
            "intent": "category_lookup",
            "evidence": [
                f"Category: {matched_cat['crime_type']}",
                f"Count: {matched_cat['count']}",
                f"Share: {matched_cat['share_pct']}%",
            ],
        }

    # 6. Highest / top crime category
    if any(w in q for w in ("highest", "top", "most common", "most frequent", "largest")) and any(
        w in q for w in ("category", "crime", "type", "offense")
    ):
        top = summary["top_category"]
        top3 = ", ".join(f"{c['crime_type']} ({c['count']})" for c in cats_list[:3])
        return {
            "answer": (
                f"The crime category with the highest recorded count is **{top['crime_type']}** with "
                f"**{top['count']:,} incidents** ({top['share_pct']}% of all {summary['total_incidents']:,} records). "
                f"Top 3 overall: {top3}."
            ),
            "intent": "top_category",
            "evidence": [f"Top: {top['crime_type']} ({top['count']})", f"Share: {top['share_pct']}%"],
        }

    # 7. Highest / top area
    if any(w in q for w in ("highest", "top", "most")) and any(w in q for w in ("area", "location", "locality", "place")):
        top_a = summary["top_area"]
        top3 = ", ".join(f"{a['area']} ({a['count']})" for a in areas_list[:3])
        return {
            "answer": (
                f"The area with the highest number of recorded incidents in the dataset is **{top_a['area']}** "
                f"with **{top_a['count']:,} records** ({top_a['share_pct']}% of total). Top 3 areas: {top3}."
            ),
            "intent": "top_area",
            "evidence": [f"Top Area: {top_a['area']} ({top_a['count']})"],
        }

    # 8. Anomalies / unusual trends
    if any(w in q for w in ("anomaly", "anomalies", "unusual", "spike", "drop", "outlier")):
        anom = deep.get("anomalies", {})
        flagged = anom.get("anomalies", [])
        if not flagged:
            return {
                "answer": (
                    f"No monthly counts exceeded the statistical anomaly threshold (Z >= {anom['stats']['z_threshold']}) "
                    f"around the monthly mean of {anom['stats']['mean']} incidents."
                ),
                "intent": "anomalies_none",
                "evidence": [],
            }
        details = "\n".join(
            f"- **{a['year_month']}** ({a['direction']}): {a['count']} incidents ({a['pct_vs_mean']:+.1f}% vs mean, top category: {a['top_category']})"
            for a in flagged
        )
        return {
            "answer": (
                f"**Detected Historical Monthly Anomalies ({len(flagged)}):**\n{details}\n\n"
                f"_Note: These are statistical deviations in past records, not future predictions._"
            ),
            "intent": "anomalies_list",
            "evidence": [f"Flagged months: {len(flagged)}"],
        }

    # 9. Monthly trends / overall summary
    if any(w in q for w in ("trend", "monthly", "summary", "overview", "bengaluru", "bangalore", "total")):
        peak = summary["peak_month"]
        low = summary["lowest_month"]
        return {
            "answer": (
                f"**Bengaluru Crime Trends ({audit.get('date_min')} to {audit.get('date_max')}):**\n"
                f"- Total recorded incidents: **{summary['total_incidents']:,}** across **{summary['months_covered']} months**\n"
                f"- Monthly average: **{summary['avg_monthly_incidents']} incidents/month**\n"
                f"- Peak month: **{peak['year_month']}** ({peak['count']} incidents) | Lowest month: **{low['year_month']}** ({low['count']} incidents)\n"
                f"- Top category: **{summary['top_category']['crime_type']}** ({summary['top_category']['count']}) | "
                f"Top area: **{summary['top_area']['area']}** ({summary['top_area']['count']})"
            ),
            "intent": "monthly_trends",
            "evidence": [
                f"Total: {summary['total_incidents']}",
                f"Monthly Avg: {summary['avg_monthly_incidents']}",
                f"Peak: {peak['year_month']} ({peak['count']})",
            ],
        }

    # 10. Honest fallback when question asks for unavailable or unrecognized info
    sample_areas = ", ".join(a["area"] for a in areas_list[:4])
    return {
        "answer": (
            f"I could not match your question directly to a metric or entity in the active dataset "
            f"({audit.get('filename')}, {summary['total_incidents']:,} records from {audit.get('date_min')} to {audit.get('date_max')}). "
            f"If you are asking about external records, unavailable years, or personal/private case data, that information is not available here.\n\n"
            f"Try asking about: monthly trends in Bengaluru, highest crime category, a specific area (e.g. {sample_areas}), "
            f"comparing two available years, March 2027 estimates, anomalies, or how the heatmap works."
        ),
        "intent": "unavailable_or_unmatched",
        "evidence": [],
    }
