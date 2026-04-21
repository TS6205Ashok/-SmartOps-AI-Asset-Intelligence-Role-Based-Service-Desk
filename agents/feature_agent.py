"""
Feature Engineering Agent — computes derived ML-ready features from enriched data.
Generates: asset_age_years, days_since_last_service, failure_rate, maintenance_score,
           overdue_service, risk_level, warranty_active, estimated_remaining_life.
"""

from typing import Any, Dict

import numpy as np
import pandas as pd

from utils.helpers import days_since, age_in_years, score_to_risk_level
from utils.logger import get_logger

logger = get_logger(__name__)


class FeatureAgent:
    """
    Takes the enriched DataFrame and generates all ML features needed
    by the PredictionAgent.
    """

    def run(self, enriched_df: pd.DataFrame) -> Dict[str, Any]:
        """
        Generate features on top of enriched_df.

        Returns:
            dict with keys: features_df, feature_report
        """
        if enriched_df is None or enriched_df.empty:
            return {"features_df": pd.DataFrame(), "feature_report": {}}

        df = enriched_df.copy()
        logger.info(f"FeatureAgent: engineering features for {len(df)} rows")

        df = self._temporal_features(df)
        df = self._maintenance_features(df)
        df = self._risk_features(df)
        df = self._life_expectancy_features(df)
        df = self._financial_features(df)

        generated = [
            "asset_age_years", "days_since_last_service", "days_since_purchase",
            "failure_rate", "maintenance_score", "overdue_service",
            "warranty_active", "warranty_days_remaining",
            "estimated_remaining_life_days", "life_used_pct",
            "risk_score_raw", "risk_level", "health_score",
            "estimated_current_value",
        ]
        existing = [c for c in generated if c in df.columns]

        feature_report = {
            "total_features_generated": len(existing),
            "features": existing,
            "null_counts": df[existing].isnull().sum().to_dict(),
        }

        logger.info(f"FeatureAgent: generated {len(existing)} features")
        return {"features_df": df, "feature_report": feature_report}

    # ── Sub-steps ─────────────────────────────────────────────────────────────

    def _temporal_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Age and recency features from date columns."""
        today = pd.Timestamp.now()

        # Asset age
        if "purchase_date" in df.columns:
            df["asset_age_years"] = age_in_years(df["purchase_date"]).clip(lower=0)
            df["days_since_purchase"] = days_since(df["purchase_date"]).clip(lower=0)
        else:
            df["asset_age_years"] = 3.0
            df["days_since_purchase"] = 1095

        # Days since last service
        if "last_service_date" in df.columns:
            df["days_since_last_service"] = days_since(df["last_service_date"]).clip(lower=0)
        else:
            df["days_since_last_service"] = 365.0

        # Warranty remaining
        if "warranty_expiry" in df.columns:
            warranty_series = pd.to_datetime(df["warranty_expiry"], errors="coerce")
            df["warranty_days_remaining"] = (warranty_series - today).dt.days.fillna(-1)
            df["warranty_active"] = (df["warranty_days_remaining"] > 0).astype(int)
        else:
            df["warranty_days_remaining"] = -1
            df["warranty_active"] = 0

        # Set default expected lifespan if not present
        if "expected_lifespan_years" not in df.columns:
            # Default lifespans by category
            category_lifespans = {
                "Laptop": 4.0,
                "Desktop": 5.0,
                "Server": 7.0,
                "Printer": 6.0,
                "Network Equipment": 8.0,
                "Mobile Device": 3.0,
            }
            df["expected_lifespan_years"] = df.get("category", "").map(category_lifespans).fillna(5.0)

        return df

    def _maintenance_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Maintenance discipline score and overdue indicator."""
        svc_interval = df.get("recommended_service_interval_days", pd.Series([180.0] * len(df))).fillna(180)
        days_since_svc = df.get("days_since_last_service", pd.Series([365.0] * len(df))).fillna(365)

        # Overdue flag
        df["overdue_service"] = (days_since_svc > svc_interval).astype(int)

        # Maintenance score: 100 = perfect adherence, 0 = severely overdue
        maintenance_score = 100 * (1 - (days_since_svc / (svc_interval + 1e-6)).clip(0, 3) / 3)
        df["maintenance_score"] = maintenance_score.clip(0, 100).round(1)

        return df

    def _risk_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Composite risk score and categorical risk level."""
        # Weight components
        age_risk = (df.get("asset_age_years", 3) / df.get("expected_lifespan_years", 5).replace(0, 5)).clip(0, 1)
        maint_risk = 1 - df.get("maintenance_score", 50) / 100
        failure_count = df.get("failure_count", pd.Series([0.0] * len(df))).fillna(0)
        failure_risk = (failure_count / (failure_count.max() + 1e-6)).clip(0, 1)
        reliability_risk = 1 - (df.get("reliability_score", 6) / 10).clip(0, 1)

        # Composite weighted score
        risk_raw = (
            age_risk * 0.35
            + maint_risk * 0.30
            + failure_risk * 0.20
            + reliability_risk * 0.15
        ).clip(0, 1)

        df["risk_score_raw"] = risk_raw.round(4)
        df["risk_level"] = risk_raw.map(score_to_risk_level)

        # Health score = inverse of risk
        df["health_score"] = ((1 - risk_raw) * 100).round(1)

        return df

    def _life_expectancy_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remaining useful life estimate in days."""
        lifespan_years = df.get("expected_lifespan_years", pd.Series([5.0] * len(df))).fillna(5)
        age_years = df.get("asset_age_years", pd.Series([3.0] * len(df))).fillna(3)

        remaining_years = (lifespan_years - age_years).clip(lower=0)
        df["estimated_remaining_life_days"] = (remaining_years * 365.25).round(0).astype(int)

        total_life_days = (lifespan_years * 365.25).replace(0, 1)
        df["life_used_pct"] = (df.get("days_since_purchase", 1095) / total_life_days * 100).clip(0, 100).round(1)

        return df

    def _financial_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Estimated current resale/book value."""
        cost = df.get("cost", pd.Series([0.0] * len(df))).fillna(0)
        resale_pct = df.get("resale_value_percentage", pd.Series([30.0] * len(df))).fillna(30) / 100
        age_factor = (1 - df.get("life_used_pct", 50) / 100).clip(0, 1)

        df["estimated_current_value"] = (cost * resale_pct * age_factor).round(2)
        return df

    # ── Failure Rate ──────────────────────────────────────────────────────────

    def _compute_failure_rate(self, df: pd.DataFrame) -> pd.Series:
        """Failures per year of operation."""
        age = df.get("asset_age_years", pd.Series([1.0] * len(df))).replace(0, 0.5)
        failures = df.get("failure_count", pd.Series([0.0] * len(df))).fillna(0)
        return (failures / age).round(3)


# ── LangGraph node function ───────────────────────────────────────────────────

def feature_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """LangGraph node: Engineer ML features from enriched data."""
    agent = FeatureAgent()
    result = agent.run(state.get("enriched_df"))

    return {
        **state,
        "features_df": result["features_df"],
        "feature_report": result["feature_report"],
        "status": "features_complete",
    }
