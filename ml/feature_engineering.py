"""
ml/feature_engineering.py
Creates ML-ready features from cleaned asset data.

New features created:
- asset_age_years
- failure_rate (failures per service)
- service_frequency (services per year)
- brand_score (reliability score by brand)
- type_score (asset type reliability weight)
- overdue_service (boolean: service overdue)
- cost_tier (Low / Mid / High)
- warranty_active (boolean)
"""

import pandas as pd
import numpy as np
from datetime import date
from utils.logger import get_logger

logger = get_logger(__name__)

# Brand reliability scores (higher = more reliable, 1-10)
BRAND_SCORES = {
    "Dell": 8.2, "HP": 7.8, "Lenovo": 8.0, "Apple": 9.0, "Asus": 7.5,
    "Logitech": 8.5, "Microsoft": 8.0,
    "Canon": 8.0, "Epson": 7.5, "Brother": 7.8,
    "Daikin": 9.0, "Voltas": 7.5, "Blue Star": 7.8, "Carrier": 8.5,
    "APC": 9.0, "Eaton": 8.8, "Luminous": 7.0, "Microtek": 6.5,
    "Cisco": 9.5, "TP-Link": 7.5, "Netgear": 7.8, "D-Link": 7.0,
    "Hikvision": 8.0, "Dahua": 7.8, "CP Plus": 7.0, "Axis": 8.5,
    "IBM": 9.0,
}

# Service frequency expectation in days per service (lower = needs more maintenance)
TYPE_SERVICE_INTERVAL = {
    "Computer": 180, "Laptop": 180, "Mouse": 365, "Keyboard": 365,
    "Printer": 90, "AC Unit": 90, "UPS": 180, "Router": 365,
    "CCTV": 180, "Server": 90,
}


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add engineered features to the dataframe."""
    logger.info("Starting feature engineering...")
    today = date.today()

    # 1. Asset age
    df["asset_age_days"] = df["asset_age_days"].fillna(365).clip(lower=1)
    df["asset_age_years"] = (df["asset_age_days"] / 365.0).round(2)

    # 2. Failure rate (failures per service done)
    df["failure_rate"] = np.where(
        df["services_done"] > 0,
        df["failures"] / df["services_done"],
        df["failures"] * 0.5,
    ).clip(0, 5)

    # 3. Service frequency (services per year)
    df["service_frequency"] = np.where(
        df["asset_age_years"] > 0,
        df["services_done"] / df["asset_age_years"],
        0,
    ).round(2)

    # 4. Brand score
    df["brand_score"] = df["brand"].map(BRAND_SCORES).fillna(7.0)

    # 5. Type score - how critical/maintenance-heavy the asset is
    df["expected_service_interval"] = df["asset_type"].map(TYPE_SERVICE_INTERVAL).fillna(180)

    # 6. Is service overdue?
    df["overdue_service"] = (
        df["days_since_last_service"] > df["expected_service_interval"]
    ).astype(int)

    # 7. Overdue ratio (how much past due vs expected)
    df["overdue_ratio"] = (
        df["days_since_last_service"] / df["expected_service_interval"].clip(lower=1)
    ).clip(0, 10).round(3)

    # 8. Warranty active
    if "warranty_expiry" in df.columns:
        df["warranty_active"] = df["warranty_expiry"].apply(
            lambda d: 1 if (pd.notna(d) and d >= today) else 0
        )
    else:
        df["warranty_active"] = 0

    # 9. Cost tier
    if "purchase_cost" in df.columns:
        df["cost_tier"] = pd.cut(
            df["purchase_cost"],
            bins=[0, 10000, 50000, float("inf")],
            labels=[0, 1, 2],  # Low, Mid, High
        ).astype(float).fillna(0)
    else:
        df["cost_tier"] = 1

    # 10. Asset type encoding
    type_order = [
        "Mouse", "Keyboard", "Router", "CCTV", "UPS",
        "Printer", "Computer", "AC Unit", "Laptop", "Server"
    ]
    type_map = {t: i for i, t in enumerate(type_order)}
    df["asset_type_code"] = df["asset_type"].map(type_map).fillna(5).astype(int)

    logger.info(f"Feature engineering complete. Columns: {list(df.columns)}")
    return df


def get_feature_columns() -> list:
    """Return the list of feature columns used by the ML model."""
    return [
        "asset_age_days",
        "asset_age_years",
        "services_done",
        "failures",
        "failure_rate",
        "days_since_last_service",
        "service_frequency",
        "brand_score",
        "overdue_service",
        "overdue_ratio",
        "warranty_active",
        "cost_tier",
        "asset_type_code",
        "expected_service_interval",
    ]
