"""
Dataset ingestion, validation, column mapping, SQLite logging, and filtering
for CrimeSense AI.
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

# Approximate bounding box covering Greater Bengaluru Metropolitan Region
BENGALURU_LAT_BOUNDS = (12.65, 13.30)
BENGALURU_LON_BOUNDS = (77.25, 77.95)

CANONICAL_FIELDS = [
    "date",
    "crime_type",
    "area",
    "latitude",
    "longitude",
    "crime_severity",
    "time",
    "hour",
    "lighting_score",
    "cctv_score",
    "crowd_density",
    "police_proximity",
    "is_night",
]

COLUMN_ALIASES: Dict[str, List[str]] = {
    "date": ["date", "incident_date", "crime_date", "reported_date", "dt", "timestamp", "occurred_on"],
    "crime_type": ["crime_type", "category", "crime_category", "offense", "offense_type", "type", "crime"],
    "area": ["area", "locality", "neighborhood", "neighbourhood", "location", "ward", "zone", "station", "district"],
    "latitude": ["latitude", "lat", "y", "coord_lat"],
    "longitude": ["longitude", "lon", "lng", "long", "x", "coord_lon"],
    "crime_severity": ["crime_severity", "severity", "severity_score", "risk_score", "weight"],
    "time": ["time", "incident_time", "crime_time", "occurred_at"],
    "hour": ["hour", "hr", "hour_of_day"],
    "lighting_score": ["lighting_score", "lighting", "street_lighting"],
    "cctv_score": ["cctv_score", "cctv", "camera_coverage"],
    "crowd_density": ["crowd_density", "crowd", "population_density"],
    "police_proximity": ["police_proximity", "police_distance", "patrol_proximity"],
    "is_night": ["is_night", "night", "night_flag"],
}


class DatasetValidationError(ValueError):
    """Raised when an uploaded or configured dataset cannot be processed."""


def _init_sqlite(db_path: str) -> None:
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS dataset_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                source_type TEXT NOT NULL,
                uploaded_at TEXT NOT NULL,
                raw_rows INTEGER NOT NULL,
                clean_rows INTEGER NOT NULL,
                duplicates_removed INTEGER NOT NULL,
                invalid_dates_dropped INTEGER NOT NULL,
                valid_geo_rows INTEGER NOT NULL,
                column_mapping_json TEXT NOT NULL
            )
            """
        )
        conn.commit()


def detect_column_mapping(columns: List[str]) -> Dict[str, Optional[str]]:
    """Automatically infer canonical field -> source column mapping."""
    normalized = {str(col).strip().lower().replace(" ", "_"): str(col) for col in columns}
    mapping: Dict[str, Optional[str]] = {}
    used: set[str] = set()

    for canonical, aliases in COLUMN_ALIASES.items():
        matched: Optional[str] = None
        for alias in aliases:
            if alias in normalized and normalized[alias] not in used:
                matched = normalized[alias]
                break
        if matched is None:
            for norm_col, orig_col in normalized.items():
                if orig_col in used:
                    continue
                if any(alias in norm_col for alias in aliases):
                    matched = orig_col
                    break
        mapping[canonical] = matched
        if matched:
            used.add(matched)
    return mapping


def read_tabular_file(file_path: str) -> pd.DataFrame:
    """Read CSV or Excel (.xlsx, .xls) file into a DataFrame."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".csv":
        return pd.read_csv(file_path)
    if ext in (".xlsx", ".xls"):
        return pd.read_excel(file_path)
    raise DatasetValidationError(
        f"Unsupported file format '{ext}'. Please upload a .csv, .xlsx, or .xls file."
    )


class CrimeDataManager:
    """Manages active dataset loading, cleaning, coordinate checks, and filtering."""

    def __init__(self, default_dataset_path: str, db_path: str) -> None:
        self.default_dataset_path = default_dataset_path
        self.db_path = db_path
        _init_sqlite(self.db_path)

        self.active_file: str = default_dataset_path
        self.active_label: str = os.path.basename(default_dataset_path)
        self.is_demo_dataset: bool = False
        self.raw_df: pd.DataFrame = pd.DataFrame()
        self.df: pd.DataFrame = pd.DataFrame()
        self.column_mapping: Dict[str, Optional[str]] = {}
        self.audit: Dict[str, Any] = {}

        self.load_default_dataset()

    def load_default_dataset(self) -> Dict[str, Any]:
        """Load the primary Bengaluru crime dataset from the workspace."""
        if os.path.exists(self.default_dataset_path):
            self.is_demo_dataset = False
            return self.load_dataset(
                self.default_dataset_path,
                source_type="default_bengaluru_dataset",
                label=os.path.basename(self.default_dataset_path),
            )
        raise DatasetValidationError(
            f"Default dataset not found at {self.default_dataset_path}. Please upload a CSV or Excel dataset."
        )

    def inspect_file(self, file_path: str) -> Dict[str, Any]:
        """Inspect raw columns, missing values, and inferred mapping before committing."""
        raw = read_tabular_file(file_path)
        if raw.empty:
            raise DatasetValidationError("The uploaded dataset contains 0 rows.")

        cols = [str(c) for c in raw.columns]
        null_counts = {str(col): int(raw[col].isna().sum()) for col in raw.columns}
        suggested_mapping = detect_column_mapping(cols)
        sample_rows = raw.head(5).fillna("").to_dict(orient="records")

        return {
            "columns": cols,
            "row_count": int(len(raw)),
            "null_counts": null_counts,
            "duplicate_rows": int(raw.duplicated().sum()),
            "suggested_mapping": suggested_mapping,
            "sample_rows": sample_rows,
        }

    def load_dataset(
        self,
        file_path: str,
        user_mapping: Optional[Dict[str, Optional[str]]] = None,
        source_type: str = "uploaded_dataset",
        label: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Load, validate, clean, and index a crime dataset."""
        raw = read_tabular_file(file_path)
        if raw.empty:
            raise DatasetValidationError("Dataset is empty. Provide at least one crime record.")

        raw_rows = int(len(raw))
        raw_columns = [str(c) for c in raw.columns]
        raw_nulls = {str(c): int(raw[c].isna().sum()) for c in raw.columns}

        inferred = detect_column_mapping(raw_columns)
        mapping = dict(inferred)
        if user_mapping:
            for key, val in user_mapping.items():
                if key in CANONICAL_FIELDS:
                    mapping[key] = val if (val and val in raw_columns) else None

        # Validate required semantic columns
        if not mapping.get("date"):
            raise DatasetValidationError(
                "Missing date column. Please map a valid date column in the Column Mapper."
            )
        if not mapping.get("crime_type"):
            raise DatasetValidationError(
                "Missing crime category column. Please map a valid crime_type/category column."
            )

        # Deduplicate exact duplicate rows
        deduped = raw.drop_duplicates().copy()
        duplicates_removed = int(raw_rows - len(deduped))

        clean = pd.DataFrame(index=deduped.index)
        clean["date_raw"] = deduped[mapping["date"]]
        clean["date"] = pd.to_datetime(deduped[mapping["date"]], errors="coerce")
        invalid_dates_dropped = int(clean["date"].isna().sum())
        clean = clean.dropna(subset=["date"]).copy()

        # Standardize string fields
        clean["crime_type"] = (
            deduped.loc[clean.index, mapping["crime_type"]]
            .fillna("Unspecified")
            .astype(str)
            .str.strip()
        )
        clean.loc[clean["crime_type"] == "", "crime_type"] = "Unspecified"

        if mapping.get("area"):
            clean["area"] = (
                deduped.loc[clean.index, mapping["area"]]
                .fillna("Unspecified Area")
                .astype(str)
                .str.strip()
            )
            clean.loc[clean["area"] == "", "area"] = "Unspecified Area"
            has_area = True
        else:
            clean["area"] = "Unspecified Area"
            has_area = False

        # Coordinates validation (never invent missing coordinates)
        has_lat_col = bool(mapping.get("latitude"))
        has_lon_col = bool(mapping.get("longitude"))
        if has_lat_col and has_lon_col:
            clean["latitude"] = pd.to_numeric(deduped.loc[clean.index, mapping["latitude"]], errors="coerce")
            clean["longitude"] = pd.to_numeric(deduped.loc[clean.index, mapping["longitude"]], errors="coerce")
            global_valid = (
                clean["latitude"].between(-90, 90)
                & clean["longitude"].between(-180, 180)
                & ~(clean["latitude"].eq(0) & clean["longitude"].eq(0))
            )
            bengaluru_valid = (
                clean["latitude"].between(*BENGALURU_LAT_BOUNDS)
                & clean["longitude"].between(*BENGALURU_LON_BOUNDS)
            )
            clean["has_valid_geo"] = global_valid.fillna(False)
            clean["in_bengaluru_bounds"] = bengaluru_valid.fillna(False)
            clean.loc[~clean["has_valid_geo"], ["latitude", "longitude"]] = np.nan
        else:
            clean["latitude"] = np.nan
            clean["longitude"] = np.nan
            clean["has_valid_geo"] = False
            clean["in_bengaluru_bounds"] = False

        # Optional numeric / contextual fields
        numeric_optional = [
            "crime_severity",
            "hour",
            "lighting_score",
            "cctv_score",
            "crowd_density",
            "police_proximity",
            "is_night",
        ]
        for field in numeric_optional:
            col_name = mapping.get(field)
            if col_name:
                clean[field] = pd.to_numeric(deduped.loc[clean.index, col_name], errors="coerce")
            else:
                clean[field] = np.nan

        if mapping.get("time"):
            clean["time"] = deduped.loc[clean.index, mapping["time"]].fillna("").astype(str).str.strip()
        else:
            clean["time"] = ""

        # Derive hour from time if hour is missing
        if clean["hour"].isna().all() and not clean["time"].eq("").all():
            parsed_hours = pd.to_datetime(clean["time"], format="%H:%M", errors="coerce").dt.hour
            clean["hour"] = parsed_hours

        # Derived calendar columns
        clean["year"] = clean["date"].dt.year.astype(int)
        clean["month"] = clean["date"].dt.month.astype(int)
        clean["year_month"] = clean["date"].dt.to_period("M").astype(str)
        clean["date_str"] = clean["date"].dt.strftime("%Y-%m-%d")
        clean["day_of_week"] = clean["date"].dt.day_name()
        clean["record_id"] = np.arange(1, len(clean) + 1)

        clean = clean.sort_values("date").reset_index(drop=True)
        clean["record_id"] = np.arange(1, len(clean) + 1)

        if clean.empty:
            raise DatasetValidationError(
                "No valid records remained after date parsing. Check the date format in the mapped column."
            )

        valid_geo_rows = int(clean["has_valid_geo"].sum())
        bengaluru_geo_rows = int(clean["in_bengaluru_bounds"].sum())

        self.active_file = file_path
        self.active_label = label or os.path.basename(file_path)
        self.raw_df = raw
        self.df = clean
        self.column_mapping = mapping
        self.is_demo_dataset = source_type == "demo_dataset"

        self.audit = {
            "filename": self.active_label,
            "source_type": source_type,
            "is_demo_dataset": self.is_demo_dataset,
            "loaded_at": datetime.now().isoformat(timespec="seconds"),
            "raw_rows": raw_rows,
            "clean_rows": int(len(clean)),
            "duplicates_removed": duplicates_removed,
            "invalid_dates_dropped": invalid_dates_dropped,
            "raw_columns": raw_columns,
            "raw_null_counts": raw_nulls,
            "column_mapping": mapping,
            "has_area_column": has_area,
            "has_geo_columns": has_lat_col and has_lon_col,
            "valid_geo_rows": valid_geo_rows,
            "bengaluru_geo_rows": bengaluru_geo_rows,
            "date_min": clean["date_str"].min(),
            "date_max": clean["date_str"].max(),
            "years": sorted([int(y) for y in clean["year"].unique()]),
            "crime_types": sorted(clean["crime_type"].unique().tolist()),
            "areas": sorted(clean["area"].unique().tolist()),
            "has_severity": bool(clean["crime_severity"].notna().any()),
            "has_environment_metrics": bool(
                clean[["lighting_score", "cctv_score", "crowd_density", "police_proximity"]].notna().any().any()
            ),
        }

        self._record_upload_history()
        return self.audit

    def _record_upload_history(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO dataset_history (
                    filename, source_type, uploaded_at, raw_rows, clean_rows,
                    duplicates_removed, invalid_dates_dropped, valid_geo_rows, column_mapping_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    self.audit["filename"],
                    self.audit["source_type"],
                    self.audit["loaded_at"],
                    self.audit["raw_rows"],
                    self.audit["clean_rows"],
                    self.audit["duplicates_removed"],
                    self.audit["invalid_dates_dropped"],
                    self.audit["valid_geo_rows"],
                    json.dumps(self.column_mapping),
                ),
            )
            conn.commit()

    def get_history(self, limit: int = 10) -> List[Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM dataset_history ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def filter_df(
        self,
        category: Optional[str] = None,
        area: Optional[str] = None,
        year: Optional[str] = None,
        month: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        search: Optional[str] = None,
    ) -> pd.DataFrame:
        """Return a filtered view of the active dataset."""
        dff = self.df
        if dff.empty:
            return dff

        mask = pd.Series(True, index=dff.index)
        if category and category.lower() != "all":
            mask &= dff["crime_type"].str.lower() == category.strip().lower()
        if area and area.lower() != "all":
            mask &= dff["area"].str.lower() == area.strip().lower()
        if year and str(year).lower() != "all":
            try:
                mask &= dff["year"] == int(year)
            except ValueError:
                pass
        if month and str(month).lower() != "all":
            try:
                mask &= dff["month"] == int(month)
            except ValueError:
                pass
        if date_from:
            dt_from = pd.to_datetime(date_from, errors="coerce")
            if pd.notna(dt_from):
                mask &= dff["date"] >= dt_from
        if date_to:
            dt_to = pd.to_datetime(date_to, errors="coerce")
            if pd.notna(dt_to):
                mask &= dff["date"] <= dt_to
        if search:
            q = search.strip().lower()
            if q:
                mask &= (
                    dff["area"].str.lower().str.contains(q, na=False)
                    | dff["crime_type"].str.lower().str.contains(q, na=False)
                    | dff["date_str"].str.contains(q, na=False)
                )
        return dff.loc[mask].copy()
