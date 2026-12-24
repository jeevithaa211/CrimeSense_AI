"""
CrimeSense AI — Intelligent Crime Pattern Analysis, Interactive Crime Mapping
and 2027 Forecasting System (Flask Backend Application).
"""

from __future__ import annotations

import os
import uuid
from typing import Any, Dict

from flask import Flask, Response, jsonify, render_template, request
from werkzeug.utils import secure_filename

from services.ai_explainer import answer_chatbot_query, generate_trend_explanations
from services.analytics_engine import (
    build_map_records,
    compute_calendar_data,
    compute_dashboard_summary,
    compute_deep_analysis,
    compute_smart_comparison,
)
from services.data_manager import CrimeDataManager, DatasetValidationError
from services.forecast_engine import CrimeForecastEngine
from services.pdf_report import build_pdf_report_bytes

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATASET = os.path.join(BASE_DIR, "bangalore_crime_dataset.csv")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
DB_PATH = os.path.join(BASE_DIR, "data", "crimesense.db")

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(os.path.join(BASE_DIR, "data"), exist_ok=True)

app = Flask(__name__, template_folder="templates", static_folder="static")
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024  # 25 MB upload cap

data_manager = CrimeDataManager(default_dataset_path=DEFAULT_DATASET, db_path=DB_PATH)
forecast_engine = CrimeForecastEngine()


@app.route("/")
def index() -> str:
    return render_template("index.html")


@app.route("/api/health", methods=["GET"])
def api_health():
    return jsonify(
        {
            "status": "ok",
            "app": "CrimeSense AI",
            "location": "Bengaluru",
            "active_dataset": data_manager.active_label,
            "records": len(data_manager.df),
        }
    )


@app.route("/api/dataset/info", methods=["GET"])
def api_dataset_info():
    return jsonify(
        {
            "audit": data_manager.audit,
            "history": data_manager.get_history(limit=8),
        }
    )


@app.route("/api/dataset/inspect", methods=["POST"])
def api_dataset_inspect():
    if "file" not in request.files:
        return jsonify({"error": "No file part provided in request."}), 400
    f = request.files["file"]
    if not f or not f.filename:
        return jsonify({"error": "Please select a CSV or Excel file to upload."}), 400

    safe_name = secure_filename(f.filename)
    ext = os.path.splitext(safe_name)[1].lower()
    if ext not in (".csv", ".xlsx", ".xls"):
        return jsonify({"error": "Unsupported file format. Allowed: .csv, .xlsx, .xls"}), 400

    token = f"{uuid.uuid4().hex}_{safe_name}"
    saved_path = os.path.join(UPLOAD_DIR, token)
    f.save(saved_path)

    try:
        inspection = data_manager.inspect_file(saved_path)
        inspection["file_token"] = token
        inspection["filename"] = safe_name
        return jsonify(inspection)
    except Exception as exc:
        if os.path.exists(saved_path):
            os.remove(saved_path)
        return jsonify({"error": str(exc)}), 400


@app.route("/api/dataset/apply", methods=["POST"])
def api_dataset_apply():
    payload: Dict[str, Any] = request.get_json(silent=True) or {}
    token = payload.get("file_token", "")
    mapping = payload.get("mapping")
    if not token:
        return jsonify({"error": "Missing file_token."}), 400

    safe_token = os.path.basename(token)
    target_path = os.path.join(UPLOAD_DIR, safe_token)
    if not os.path.exists(target_path):
        return jsonify({"error": "Uploaded file session expired. Please upload the file again."}), 404

    original_label = safe_token.split("_", 1)[1] if "_" in safe_token else safe_token
    try:
        audit = data_manager.load_dataset(
            target_path,
            user_mapping=mapping,
            source_type="uploaded_dataset",
            label=original_label,
        )
        forecast_engine.clear_cache()
        return jsonify({"audit": audit, "message": f"Loaded {audit['clean_rows']:,} clean records from {original_label}."})
    except DatasetValidationError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Failed to process dataset: {exc}"}), 400


@app.route("/api/dataset/reset", methods=["POST"])
def api_dataset_reset():
    try:
        audit = data_manager.load_default_dataset()
        forecast_engine.clear_cache()
        return jsonify({"audit": audit, "message": "Restored default Bengaluru crime dataset."})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/dashboard", methods=["GET"])
def api_dashboard():
    df = data_manager.df
    summary = compute_dashboard_summary(df)
    forecast = forecast_engine.forecast_2027(df, category="All")
    return jsonify(
        {
            "audit": data_manager.audit,
            "summary": summary,
            "forecast_summary": forecast.get("summary") if forecast.get("supported") else None,
            "forecast_metrics": forecast.get("metrics") if forecast.get("supported") else None,
            "forecast_2027_monthly": forecast.get("monthly_2027") if forecast.get("supported") else [],
        }
    )


@app.route("/api/map", methods=["GET"])
def api_map():
    dff = data_manager.filter_df(
        category=request.args.get("category"),
        area=request.args.get("area"),
        year=request.args.get("year"),
        month=request.args.get("month"),
        date_from=request.args.get("date_from"),
        date_to=request.args.get("date_to"),
        search=request.args.get("search"),
    )
    payload = build_map_records(dff)
    payload["filters"] = {
        "categories": data_manager.audit.get("crime_types", []),
        "areas": data_manager.audit.get("areas", []),
        "years": data_manager.audit.get("years", []),
        "date_min": data_manager.audit.get("date_min"),
        "date_max": data_manager.audit.get("date_max"),
    }
    return jsonify(payload)


@app.route("/api/heatmap", methods=["GET"])
def api_heatmap():
    dff = data_manager.filter_df(
        category=request.args.get("category"),
        year=request.args.get("year"),
        month=request.args.get("month"),
    )
    map_data = build_map_records(dff, max_points=5000)
    heat_points = [
        [m["lat"], m["lon"], round(max(0.35, min(1.0, (m["severity"] or 5.0) / 10.0)), 2)]
        for m in map_data["markers"]
    ]
    return jsonify(
        {
            "total_filtered": map_data["total_filtered"],
            "mapped_count": map_data["mapped_count"],
            "has_geo": map_data["has_geo"],
            "heat_points": heat_points,
            "area_summary": map_data["area_summary"],
            "disclaimer": (
                "This heatmap visualizes historical recorded incident concentration across Bengaluru. "
                "Higher color intensity reflects higher recorded incident counts in the dataset, NOT a "
                "guarantee of absolute risk or safety, and small record counts should not be over-interpreted."
            ),
        }
    )


@app.route("/api/analysis", methods=["GET"])
def api_analysis():
    df = data_manager.df
    summary = compute_dashboard_summary(df)
    deep = compute_deep_analysis(df)
    return jsonify({"summary": summary, "analysis": deep, "audit": data_manager.audit})


@app.route("/api/forecast", methods=["GET"])
def api_forecast():
    category = request.args.get("category", "All")
    result = forecast_engine.forecast_2027(data_manager.df, category=category)
    return jsonify(result)


@app.route("/api/explainer", methods=["GET"])
def api_explainer():
    df = data_manager.df
    summary = compute_dashboard_summary(df)
    deep = compute_deep_analysis(df)
    forecast = forecast_engine.forecast_2027(df, category="All")
    explainer = generate_trend_explanations(df, summary, deep, forecast, data_manager.audit)
    return jsonify(explainer)


@app.route("/api/chat", methods=["POST"])
def api_chat():
    payload = request.get_json(silent=True) or {}
    query = payload.get("query", "")
    forecast = forecast_engine.forecast_2027(data_manager.df, category="All")
    reply = answer_chatbot_query(query, data_manager.df, forecast, data_manager.audit)
    return jsonify(reply)


@app.route("/api/compare", methods=["GET"])
def api_compare():
    df = data_manager.df
    mode = request.args.get("mode", "years")
    left = request.args.get("left", "")
    right = request.args.get("right", "")
    forecast = forecast_engine.forecast_2027(df, category="All")
    comp = compute_smart_comparison(df, forecast, mode, left, right)

    months_avail = sorted(df["year_month"].unique().tolist()) if not df.empty else []
    years_avail = sorted([int(y) for y in df["year"].unique()]) if not df.empty else []
    cats_avail = sorted(df["crime_type"].unique().tolist()) if not df.empty else []
    comp["options"] = {
        "months": months_avail,
        "years": [str(y) for y in years_avail],
        "categories": cats_avail,
    }
    return jsonify(comp)


@app.route("/api/calendar", methods=["GET"])
def api_calendar():
    year_arg = request.args.get("year")
    month_arg = request.args.get("month")
    year_val = int(year_arg) if (year_arg and year_arg.isdigit()) else None
    month_val = int(month_arg) if (month_arg and month_arg.isdigit()) else None
    cal = compute_calendar_data(data_manager.df, year=year_val, month=month_val)
    return jsonify(cal)


@app.route("/api/report/pdf", methods=["GET"])
def api_report_pdf():
    df = data_manager.df
    summary = compute_dashboard_summary(df)
    deep = compute_deep_analysis(df)
    forecast = forecast_engine.forecast_2027(df, category="All")
    explainer = generate_trend_explanations(df, summary, deep, forecast, data_manager.audit)
    pdf_bytes = build_pdf_report_bytes(df, data_manager.audit, summary, deep, forecast, explainer)

    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": "attachment; filename=CrimeSense_AI_Bengaluru_Report_2027.pdf"
        },
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5050"))
    app.run(host="127.0.0.1", port=port, debug=False)
