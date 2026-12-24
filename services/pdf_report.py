"""
ReportLab PDF Report Generator for CrimeSense AI.
Builds a comprehensive, styled analytical PDF report with embedded Matplotlib charts
(monthly trends, category distribution, area distribution, Bengaluru geo scatter,
and 2027 forecast estimates with uncertainty bounds) derived strictly from live data.
"""

from __future__ import annotations

import io
from datetime import datetime
from typing import Any, Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

DARK_BG = "#0b1324"
ACCENT_BLUE = "#38bdf8"
ACCENT_TEAL = "#14b8a6"
ACCENT_AMBER = "#f59e0b"


def _fig_to_rl_image(fig: plt.Figure, width_in: float = 6.6, height_in: float = 2.8) -> Image:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=160, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    buf.seek(0)
    return Image(buf, width=width_in * inch, height=height_in * inch)


def _chart_monthly_trend(summary: Dict[str, Any]) -> Image:
    series = summary.get("monthly_series", [])
    labels = [s["year_month"] for s in series]
    counts = [s["count"] for s in series]

    fig, ax = plt.subplots(figsize=(8.2, 3.2), facecolor="#0f172a")
    ax.set_facecolor("#0f172a")
    ax.plot(labels, counts, color=ACCENT_BLUE, linewidth=2.2, marker="o", markersize=4)
    ax.fill_between(range(len(labels)), counts, color=ACCENT_BLUE, alpha=0.16)
    ax.set_title("Historical Monthly Recorded Crime Incidents", color="#f8fafc", fontsize=11, pad=10)
    ax.set_ylabel("Incidents", color="#cbd5e1", fontsize=9)
    ax.tick_params(axis="x", colors="#94a3b8", labelsize=7, rotation=45)
    ax.tick_params(axis="y", colors="#94a3b8", labelsize=8)
    ax.grid(color="#1e293b", linestyle="--", linewidth=0.6)
    for spine in ax.spines.values():
        spine.set_color("#334155")
    return _fig_to_rl_image(fig, 6.7, 2.65)


def _chart_categories_and_areas(summary: Dict[str, Any]) -> Image:
    cats = summary.get("category_distribution", [])[:8]
    areas = summary.get("area_distribution", [])[:8]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.2, 3.4), facecolor="#0f172a")
    for ax in (ax1, ax2):
        ax.set_facecolor("#0f172a")
        ax.tick_params(colors="#cbd5e1", labelsize=8)
        ax.grid(axis="x", color="#1e293b", linestyle="--", linewidth=0.6)
        for spine in ax.spines.values():
            spine.set_color("#334155")

    if cats:
        ax1.barh([c["crime_type"] for c in reversed(cats)], [c["count"] for c in reversed(cats)], color=ACCENT_BLUE)
        ax1.set_title("Top Crime Categories", color="#f8fafc", fontsize=10)

    if areas:
        ax2.barh([a["area"] for a in reversed(areas)], [a["count"] for a in reversed(areas)], color=ACCENT_TEAL)
        ax2.set_title("Top Bengaluru Areas (Recorded Counts)", color="#f8fafc", fontsize=10)

    plt.tight_layout()
    return _fig_to_rl_image(fig, 6.8, 2.65)


def _chart_bengaluru_spatial(df: pd.DataFrame) -> Image | None:
    geo = df[df["has_valid_geo"]]
    if geo.empty:
        return None

    fig, ax = plt.subplots(figsize=(6.8, 3.6), facecolor="#0f172a")
    ax.set_facecolor("#091120")

    top_cats = geo["crime_type"].value_counts().head(6).index.tolist()
    palette = ["#38bdf8", "#14b8a6", "#f59e0b", "#f43f5e", "#a855f7", "#22c55e"]
    for idx, cat in enumerate(top_cats):
        sub = geo[geo["crime_type"] == cat]
        ax.scatter(
            sub["longitude"],
            sub["latitude"],
            s=14,
            alpha=0.72,
            color=palette[idx % len(palette)],
            label=cat,
        )

    # Annotate top 6 areas at centroid
    area_cent = geo.groupby("area")[["latitude", "longitude", "record_id"]].agg(
        {"latitude": "mean", "longitude": "mean", "record_id": "count"}
    ).sort_values("record_id", ascending=False).head(6)
    for area_name, row in area_cent.iterrows():
        ax.text(
            row["longitude"],
            row["latitude"],
            f" {area_name}",
            color="#f8fafc",
            fontsize=7.5,
            fontweight="bold",
        )

    ax.set_title("Bengaluru Spatial Incident Distribution (Validated Coordinates)", color="#f8fafc", fontsize=10.5)
    ax.set_xlabel("Longitude", color="#94a3b8", fontsize=8)
    ax.set_ylabel("Latitude", color="#94a3b8", fontsize=8)
    ax.tick_params(colors="#94a3b8", labelsize=7.5)
    ax.grid(color="#1e293b", linestyle=":", linewidth=0.6)
    ax.legend(facecolor="#0f172a", edgecolor="#334155", labelcolor="#e2e8f0", fontsize=7, loc="best", ncol=2)
    for spine in ax.spines.values():
        spine.set_color("#334155")
    return _fig_to_rl_image(fig, 6.6, 3.2)


def _chart_forecast_2027(forecast: Dict[str, Any]) -> Image | None:
    if not forecast.get("supported"):
        return None
    hist = forecast.get("historical_timeline", [])
    m27 = forecast.get("monthly_2027", [])
    if not m27:
        return None

    fig, ax = plt.subplots(figsize=(8.4, 3.2), facecolor="#0f172a")
    ax.set_facecolor("#0f172a")

    hx = list(range(len(hist)))
    hy = [h["actual"] for h in hist]
    fx = list(range(len(hist), len(hist) + len(m27)))
    fy = [m["estimated_count"] for m in m27]
    flo = [m["lower_bound"] for m in m27]
    fhi = [m["upper_bound"] for m in m27]

    ax.plot(hx, hy, color=ACCENT_BLUE, linewidth=2, marker="o", markersize=3, label="Historical Actual")
    ax.plot(fx, fy, color=ACCENT_TEAL, linewidth=2.2, linestyle="--", marker="s", markersize=4, label="2027 Model Estimate")
    ax.fill_between(fx, flo, fhi, color=ACCENT_TEAL, alpha=0.2, label="80% Uncertainty Interval")

    all_ticks = hx[::3] + fx[::2]
    all_labels = [hist[i]["year_month"] for i in hx[::3]] + [m27[i - len(hist)]["year_month"] for i in fx[::2]]
    ax.set_xticks(all_ticks)
    ax.set_xticklabels(all_labels, rotation=40, fontsize=7, color="#94a3b8")
    ax.tick_params(axis="y", colors="#94a3b8", labelsize=8)
    ax.set_title("Historical Counts & 2027 Monthly Forecast Estimates", color="#f8fafc", fontsize=10.5)
    ax.set_ylabel("Incidents", color="#cbd5e1", fontsize=9)
    ax.grid(color="#1e293b", linestyle="--", linewidth=0.6)
    ax.legend(facecolor="#0f172a", edgecolor="#334155", labelcolor="#e2e8f0", fontsize=8)
    for spine in ax.spines.values():
        spine.set_color("#334155")
    return _fig_to_rl_image(fig, 6.7, 2.65)


def build_pdf_report_bytes(
    df: pd.DataFrame,
    audit: Dict[str, Any],
    summary: Dict[str, Any],
    deep: Dict[str, Any],
    forecast: Dict[str, Any],
    explainer: Dict[str, Any],
) -> bytes:
    """Generate the complete CrimeSense AI analytical PDF report in memory."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
        title="CrimeSense AI Analytical Report",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "CS_Title",
        parent=styles["Title"],
        fontSize=20,
        leading=24,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=6,
    )
    subtitle_style = ParagraphStyle(
        "CS_Subtitle",
        parent=styles["Normal"],
        fontSize=10.5,
        textColor=colors.HexColor("#0284c7"),
        spaceAfter=14,
    )
    h2_style = ParagraphStyle(
        "CS_H2",
        parent=styles["Heading2"],
        fontSize=13,
        leading=16,
        textColor=colors.HexColor("#0f172a"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "CS_Body",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13.5,
        textColor=colors.HexColor("#1e293b"),
        spaceAfter=6,
    )
    note_style = ParagraphStyle(
        "CS_Note",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#475569"),
        backColor=colors.HexColor("#f1f5f9"),
        borderPadding=6,
        spaceAfter=10,
    )

    story = []

    # Header
    story.append(Paragraph("CrimeSense AI", title_style))
    story.append(
        Paragraph(
            "Intelligent Crime Pattern Analysis, Interactive Crime Mapping & 2027 Forecasting System — Bengaluru Study",
            subtitle_style,
        )
    )
    story.append(
        Paragraph(
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')} | Active Dataset: {audit.get('filename')} "
            f"| Records Analyzed: {summary.get('total_incidents', 0):,} | Period: {audit.get('date_min')} to {audit.get('date_max')}",
            note_style,
        )
    )

    # 1. Dataset & Statistical Summary Table
    story.append(Paragraph("1. Dataset & Historical Crime Summary", h2_style))
    peak = summary.get("peak_month") or {}
    low = summary.get("lowest_month") or {}
    top_cat = summary.get("top_category") or {}
    top_area = summary.get("top_area") or {}

    summary_table_data = [
        ["Metric", "Value", "Metric", "Value"],
        ["Total Clean Records", f"{summary.get('total_incidents', 0):,}", "Months Covered", str(summary.get("months_covered", 0))],
        ["Monthly Average", str(summary.get("avg_monthly_incidents", 0)), "Avg Crime Severity", str(summary.get("avg_severity", "N/A"))],
        ["Peak Historical Month", f"{peak.get('year_month', 'N/A')} ({peak.get('count', 0)})", "Lowest Month", f"{low.get('year_month', 'N/A')} ({low.get('count', 0)})"],
        ["Top Crime Category", f"{top_cat.get('crime_type', 'N/A')} ({top_cat.get('count', 0)})", "Top Area", f"{top_area.get('area', 'N/A')} ({top_area.get('count', 0)})"],
        ["Valid Geo Coordinates", f"{audit.get('valid_geo_rows', 0):,}", "Duplicates Removed", str(audit.get("duplicates_removed", 0))],
    ]
    t1 = Table(summary_table_data, colWidths=[1.65 * inch, 1.7 * inch, 1.65 * inch, 1.7 * inch])
    t1.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#f8fafc")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(t1)
    story.append(Spacer(1, 8))

    # 2. Monthly Trend Chart
    story.append(Paragraph("2. Monthly Historical Crime Trends", h2_style))
    story.append(_chart_monthly_trend(summary))
    story.append(Spacer(1, 8))

    # 3. Category & Area Analysis
    story.append(Paragraph("3. Crime Category & Area-Wise Analysis", h2_style))
    story.append(_chart_categories_and_areas(summary))
    story.append(Spacer(1, 8))

    # 4. Bengaluru Spatial Visualization
    geo_img = _chart_bengaluru_spatial(df)
    if geo_img is not None:
        story.append(Paragraph("4. Bengaluru Recorded Crime Spatial Distribution", h2_style))
        story.append(geo_img)
        story.append(
            Paragraph(
                "Note: Plotted points depict validated historical incident locations in the active dataset. "
                "Spatial concentration reflects recorded counts rather than guaranteed safety or future risk.",
                note_style,
            )
        )

    story.append(PageBreak())

    # 5. 2027 Crime Forecasting & Model Metrics
    story.append(Paragraph("5. 2027 Monthly Crime Forecast Estimates", h2_style))
    if forecast.get("supported"):
        fmet = forecast["metrics"]
        fsum = forecast["summary"]
        story.append(
            Paragraph(
                f"Model: <b>{forecast['model_name']}</b> | Estimated 2027 Total: <b>{fsum['estimated_total_2027']:,}</b> "
                f"| Validation ({fmet['evaluation_type']}): MAE = <b>{fmet['mae']}</b>, RMSE = <b>{fmet['rmse']}</b>, MSE = <b>{fmet['mse']}</b>",
                body_style,
            )
        )
        fc_img = _chart_forecast_2027(forecast)
        if fc_img:
            story.append(fc_img)
            story.append(Spacer(1, 8))

        fc_rows = [["Month", "2027 Estimate", "Lower Bound (80%)", "Upper Bound (80%)"]]
        for m in forecast.get("monthly_2027", []):
            fc_rows.append([m["label"], str(m["estimated_count"]), str(m["lower_bound"]), str(m["upper_bound"])])
        t2 = Table(fc_rows, colWidths=[1.7 * inch, 1.65 * inch, 1.65 * inch, 1.7 * inch])
        t2.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f0fdfa")]),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("PADDING", (0, 0), (-1, -1), 4.5),
                ]
            )
        )
        story.append(t2)
        story.append(Spacer(1, 6))
        story.append(Paragraph(forecast.get("disclaimer", ""), note_style))
    else:
        story.append(Paragraph(forecast.get("error", "2027 forecast unavailable."), body_style))

    # 6. AI Analytical Insights & Conclusion
    story.append(Paragraph("6. AI Trend Summary & Conclusion", h2_style))
    for sec in explainer.get("sections", []):
        story.append(Paragraph(f"<b>{sec['title']}:</b> {sec['narrative']}", body_style))

    story.append(
        Paragraph(
            "<b>Conclusion:</b> CrimeSense AI synthesizes empirical historical records, statistical anomaly detection, "
            "geospatial concentration mapping, and time-series forecasting to assist academic research and urban safety planning. "
            "All 2027 projections must be interpreted as data-driven estimates subject to uncertainty intervals rather than deterministic outcomes.",
            note_style,
        )
    )

    doc.build(story)
    buf.seek(0)
    return buf.read()
