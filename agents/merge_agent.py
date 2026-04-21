"""
Merge Intelligence Agent — joins cleaned asset data with web research results,
resolves conflicts, and produces an enriched dataset.
"""

from typing import Any, Dict, List, Optional

import pandas as pd
import numpy as np

from utils.logger import get_logger

logger = get_logger(__name__)


class MergeAgent:
    """
    Left-joins the cleaned DataFrame with per-asset web research data.
    Uploaded data wins for user-owned fields; web data wins for spec fields.
    """

    WEB_COLUMNS = [
        "expected_lifespan_years",
        "recommended_service_interval_days",
        "common_failures",
        "warranty_details",
        "reliability_score",
        "spare_parts_availability",
        "manufacturer_maintenance_cycle",
        "resale_value_percentage",
        "research_confidence",
    ]

    def run(self, cleaned_df: pd.DataFrame, web_research: Dict[str, Any]) -> Dict[str, Any]:
        """
        Merge cleaned DataFrame with web research.

        Args:
            cleaned_df: Validated & cleaned asset DataFrame
            web_research: Dict mapping '{brand} {model}' → research dict

        Returns:
            dict with keys: enriched_df, merge_report
        """
        if cleaned_df is None or cleaned_df.empty:
            return {"enriched_df": pd.DataFrame(), "merge_report": {}}

        df = cleaned_df.copy()

        if not web_research:
            logger.warning("No web research data available — skipping merge")
            for col in self.WEB_COLUMNS:
                df[col] = None
            return {"enriched_df": df, "merge_report": {"merged_rows": 0, "total_rows": len(df)}}

        # Build lookup DataFrame from web_research dict
        research_rows = []
        for asset_key, data in web_research.items():
            row = {"_research_key": asset_key}
            for field in self.WEB_COLUMNS:
                val = data.get(field)
                # Flatten list fields to string
                if isinstance(val, list):
                    val = "; ".join(str(v) for v in val)
                row[field] = val
            research_rows.append(row)

        research_df = pd.DataFrame(research_rows)

        # Create matching key in cleaned_df
        df["_research_key"] = (
            df.get("brand", pd.Series(["Unknown"] * len(df))).astype(str).str.strip()
            + " "
            + df.get("model", pd.Series(["Unknown"] * len(df))).astype(str).str.strip()
        ).str.strip()

        # Merge
        before_cols = set(df.columns)
        df = df.merge(research_df, on="_research_key", how="left")
        df.drop(columns=["_research_key"], inplace=True, errors="ignore")

        merged_count = df["reliability_score"].notna().sum()
        logger.info(f"MergeAgent: {merged_count}/{len(df)} rows matched web research")

        # Fill unmatched rows with sensible defaults
        df = self._fill_unmatched(df)

        merge_report = {
            "total_rows": len(df),
            "merged_rows": int(merged_count),
            "unmatched_rows": int(len(df) - merged_count),
            "web_columns_added": self.WEB_COLUMNS,
        }

        return {"enriched_df": df, "merge_report": merge_report}

    def _fill_unmatched(self, df: pd.DataFrame) -> pd.DataFrame:
        """Apply defaults to rows that had no web research match."""
        defaults = {
            "expected_lifespan_years": 5.0,
            "recommended_service_interval_days": 180.0,
            "common_failures": "Hardware wear; Component failure",
            "warranty_details": "Standard manufacturer warranty",
            "reliability_score": 6.0,
            "spare_parts_availability": "Good",
            "manufacturer_maintenance_cycle": "Annual service",
            "resale_value_percentage": 30.0,
            "research_confidence": "Low",
        }
        for col, default in defaults.items():
            if col in df.columns:
                df[col] = df[col].fillna(default)
            else:
                df[col] = default

        # Ensure numeric types
        for col in ["expected_lifespan_years", "recommended_service_interval_days",
                    "reliability_score", "resale_value_percentage"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(
                    float(defaults.get(col, 0))
                )

        return df


# ── LangGraph node function ───────────────────────────────────────────────────

def merge_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """LangGraph node: Merge cleaned data with web research."""
    agent = MergeAgent()
    result = agent.run(
        cleaned_df=state.get("cleaned_df"),
        web_research=state.get("web_research", {}),
    )

    return {
        **state,
        "enriched_df": result["enriched_df"],
        "merge_report": result["merge_report"],
        "status": "merge_complete",
    }
