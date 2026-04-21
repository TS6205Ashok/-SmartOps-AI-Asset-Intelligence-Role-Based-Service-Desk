"""
ml/preprocessing.py
Data cleaning and normalization for IT asset data.
"""

import pandas as pd
import numpy as np
from datetime import date
from utils.logger import get_logger

logger = get_logger(__name__)

REQUIRED_COLUMNS = [
    "asset_id", "asset_type", "purchase_date",
    "services_done", "failures", "days_since_last_service"
]

ASSET_TYPE_MAP = {
    "pc": "Computer", "desktop": "Computer", "computer": "Computer",
    "laptop": "Laptop", "notebook": "Laptop",
    "mouse": "Mouse", "keyboard": "Keyboard",
    "printer": "Printer", "copier": "Printer",
    "ac": "AC Unit", "air conditioner": "AC Unit", "ac unit": "AC Unit",
    "ups": "UPS", "uninterruptible": "UPS",
    "router": "Router", "switch": "Router", "network": "Router",
    "cctv": "CCTV", "camera": "CCTV",
    "server": "Server",
}


def normalize_asset_type(val: str) -> str:
    if not isinstance(val, str):
        return "Unknown"
    key = val.lower().strip()
    for k, v in ASSET_TYPE_MAP.items():
        if k in key:
            return v
    return val.strip().title()


def parse_date_column(series: pd.Series, col_name: str) -> pd.Series:
    try:
        return pd.to_datetime(series, errors="coerce").dt.date
    except Exception as e:
        logger.warning(f"Date parsing issue in column '{col_name}': {e}")
        return pd.to_datetime(series, errors="coerce").dt.date


def clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """
    Full cleaning pipeline:
    1. Drop exact duplicates
    2. Normalize asset_type
    3. Parse dates
    4. Fill missing numeric values
    5. Clip outliers
    """
    logger.info(f"Starting cleaning: {len(df)} rows, {len(df.columns)} columns")
    original_count = len(df)

    # 1. Drop duplicates
    df = df.drop_duplicates(subset=["asset_id"] if "asset_id" in df.columns else None)
    logger.info(f"  Removed {original_count - len(df)} duplicate rows")

    # 2. Strip whitespace from string columns
    str_cols = df.select_dtypes(include="object").columns
    df[str_cols] = df[str_cols].apply(lambda c: c.str.strip() if c.dtype == object else c)

    # 3. Normalize asset_type
    if "asset_type" in df.columns:
        df["asset_type"] = df["asset_type"].apply(normalize_asset_type)

    # 4. Parse date columns
    date_cols = ["purchase_date", "last_service_date", "next_service_due", "warranty_expiry"]
    for col in date_cols:
        if col in df.columns:
            df[col] = parse_date_column(df[col], col)

    # 5. Compute asset_age_days if not present
    if "asset_age_days" not in df.columns:
        if "purchase_date" in df.columns:
            today = date.today()
            df["asset_age_days"] = df["purchase_date"].apply(
                lambda d: (today - d).days if pd.notna(d) else np.nan
            )

    # 6. Fill missing numeric values
    numeric_defaults = {
        "services_done": 0,
        "failures": 0,
        "days_since_last_service": df.get("asset_age_days", pd.Series(dtype=float)),
        "purchase_cost": 0.0,
        "asset_age_days": 365,
    }
    for col, default in numeric_defaults.items():
        if col in df.columns:
            if isinstance(default, pd.Series):
                df[col] = df[col].fillna(default)
            else:
                df[col] = df[col].fillna(default)

    # 7. Clip negative values
    for col in ["services_done", "failures", "days_since_last_service", "asset_age_days"]:
        if col in df.columns:
            df[col] = df[col].clip(lower=0)

    # 8. Fill missing categoricals
    for col in ["brand", "location", "department", "status"]:
        if col in df.columns:
            df[col] = df[col].fillna("Unknown")

    logger.info(f"Cleaning complete: {len(df)} rows remaining")
    return df.reset_index(drop=True)
