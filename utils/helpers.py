"""
Shared helper utilities for the Smart Service Desk platform.
"""

import re
import json
import hashlib
from datetime import datetime, date
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd
import numpy as np

from utils.logger import get_logger

logger = get_logger(__name__)


# ── Column Normalization ──────────────────────────────────────────────────────

def normalize_column_name(col: str) -> str:
    """Convert any column header to snake_case."""
    col = col.strip().lower()
    col = re.sub(r"[\s\-/]+", "_", col)
    col = re.sub(r"[^\w]", "", col)
    col = re.sub(r"_+", "_", col)
    return col


def normalize_dataframe_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize all DataFrame column names to snake_case."""
    df.columns = [normalize_column_name(c) for c in df.columns]
    return df


# ── Column Alias Mapping ──────────────────────────────────────────────────────

COLUMN_ALIASES: Dict[str, str] = {
    "id": "asset_id",
    "asset": "asset_name",
    "name": "asset_name",
    "item": "asset_name",
    "product": "asset_name",
    "device": "asset_name",
    "type": "category",
    "asset_type": "category",
    "vendor": "brand",
    "manufacturer": "brand",
    "make": "brand",
    "asset_model": "model",
    "device_model": "model",
    "bought_on": "purchase_date",
    "purchased_on": "purchase_date",
    "date_of_purchase": "purchase_date",
    "last_maintenance": "last_service_date",
    "last_serviced": "last_service_date",
    "service_date": "last_service_date",
    "warranty_end": "warranty_expiry",
    "warranty_date": "warranty_expiry",
    "price": "cost",
    "value": "cost",
    "branch": "location",
    "office": "location",
    "site": "location",
    "failures": "failure_count",
    "fault_count": "failure_count",
    "user": "assigned_to",
    "employee": "assigned_to",
}


def apply_column_aliases(df: pd.DataFrame) -> pd.DataFrame:
    """Rename columns using COLUMN_ALIASES mapping."""
    rename_map = {}
    for col in df.columns:
        if col in COLUMN_ALIASES:
            rename_map[col] = COLUMN_ALIASES[col]
    if rename_map:
        logger.info(f"Applying column aliases: {rename_map}")
        df = df.rename(columns=rename_map)
    return df


# ── Date Parsing ──────────────────────────────────────────────────────────────

DATE_FORMATS = [
    "%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y", "%d/%m/%Y",
    "%Y/%m/%d", "%d-%b-%Y", "%b %d, %Y", "%Y%m%d",
]


def parse_date_column(series: pd.Series) -> pd.Series:
    """Attempt flexible date parsing across common formats."""
    # Try pandas auto-detection first
    try:
        return pd.to_datetime(series, infer_datetime_format=True, errors="coerce")
    except Exception:
        pass

    for fmt in DATE_FORMATS:
        try:
            result = pd.to_datetime(series, format=fmt, errors="coerce")
            if result.notna().sum() > len(series) * 0.5:
                return result
        except Exception:
            continue

    return pd.to_datetime(series, errors="coerce")


def days_since(date_series: pd.Series) -> pd.Series:
    """Return number of days between today and each date in the series."""
    today = pd.Timestamp.now().normalize()
    return (today - date_series).dt.days


def age_in_years(date_series: pd.Series) -> pd.Series:
    """Return age in fractional years from each date to today."""
    return days_since(date_series) / 365.25


# ── JSON Cache ────────────────────────────────────────────────────────────────

def load_json_cache(path: Path) -> Dict:
    """Load JSON cache file, returning empty dict if missing."""
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError:
            logger.warning(f"Corrupted cache at {path}, starting fresh")
    return {}


def save_json_cache(path: Path, data: Dict) -> None:
    """Save data to JSON cache file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=str)


def cache_key(text: str) -> str:
    """Generate a stable cache key from text."""
    return hashlib.md5(text.lower().strip().encode()).hexdigest()


# ── DataFrame Utilities ───────────────────────────────────────────────────────

def safe_numeric(series: pd.Series) -> pd.Series:
    """Convert series to numeric, coercing errors to NaN."""
    return pd.to_numeric(series, errors="coerce")


def df_to_markdown(df: pd.DataFrame, max_rows: int = 20) -> str:
    """Return a markdown table representation of a DataFrame slice."""
    return df.head(max_rows).to_markdown(index=False)


def first_available_df(state: Dict[str, Any], *keys: str) -> Optional[pd.DataFrame]:
    """
    Return the first non-empty DataFrame found in a state dict.

    This avoids pandas truthiness errors and still falls back to a later
    frame when the earlier one exists but is empty.
    """
    fallback = None
    for key in keys:
        value = state.get(key)
        if value is None:
            continue
        if isinstance(value, pd.DataFrame):
            if not value.empty:
                return value
            if fallback is None:
                fallback = value
        else:
            return value
    return fallback


def series_or_default(df: pd.DataFrame, column: str, default: Any) -> pd.Series:
    """Return an existing column or a same-length default series."""
    if column in df.columns:
        return df[column]

    if isinstance(default, pd.Series):
        if len(default) == len(df):
            return default.reset_index(drop=True)
        if len(default) == 0:
            default_value = None
        else:
            default_value = default.iloc[0]
    else:
        default_value = default

    return pd.Series([default_value] * len(df), index=df.index)


def df_summary(df: pd.DataFrame) -> str:
    """Return a compact human-readable summary of a DataFrame."""
    lines = [
        f"Rows: {len(df):,}",
        f"Columns: {list(df.columns)}",
        f"Dtypes: {df.dtypes.to_dict()}",
        f"Null counts: {df.isnull().sum().to_dict()}",
    ]
    return "\n".join(lines)


# ── Risk Level Mapping ────────────────────────────────────────────────────────

def score_to_risk_level(score: float) -> str:
    """Map a 0-1 failure risk score to a categorical risk level."""
    if score >= 0.75:
        return "CRITICAL"
    elif score >= 0.5:
        return "HIGH"
    elif score >= 0.25:
        return "MEDIUM"
    else:
        return "LOW"


def risk_color(level: str) -> str:
    """Return hex color for risk level badges."""
    return {
        "CRITICAL": "#ef4444",
        "HIGH": "#f97316",
        "MEDIUM": "#eab308",
        "LOW": "#22c55e",
    }.get(level, "#94a3b8")


# ── Misc ──────────────────────────────────────────────────────────────────────

def truncate(text: str, max_len: int = 200) -> str:
    """Truncate long strings for logging."""
    return text[:max_len] + "..." if len(text) > max_len else text


def now_str() -> str:
    """Return current timestamp as a filename-safe string."""
    return datetime.now().strftime("%Y%m%d_%H%M%S")
