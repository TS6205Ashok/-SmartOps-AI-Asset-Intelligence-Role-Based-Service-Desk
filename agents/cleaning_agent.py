"""
Data Cleaning Agent — deduplicates, normalizes, fills nulls, converts types,
and detects anomalies in the raw uploaded DataFrame.
"""

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from utils.helpers import parse_date_column, safe_numeric, df_summary
from utils.logger import get_logger

logger = get_logger(__name__)

DATE_COLUMNS = ["purchase_date", "last_service_date", "warranty_expiry"]
NUMERIC_COLUMNS = ["cost", "failure_count"]
TEXT_COLUMNS = ["asset_id", "asset_name", "category", "brand", "model", "location", "assigned_to", "status"]


class CleaningAgent:
    """
    Performs full data cleaning pipeline on a raw asset DataFrame.
    Returns cleaned DataFrame + cleaning report.
    """

    def run(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Run end-to-end cleaning.

        Args:
            df: Raw DataFrame from UploadAgent

        Returns:
            dict with keys: cleaned_df, cleaning_report
        """
        if df is None or df.empty:
            logger.error("CleaningAgent received empty/None DataFrame")
            return {"cleaned_df": pd.DataFrame(), "cleaning_report": {}}

        original_count = len(df)
        report: Dict[str, Any] = {"original_rows": original_count, "steps": []}

        logger.info(f"CleaningAgent: starting with {original_count} rows")

        df = df.copy()

        # Step 1: Lowercase / strip string columns
        df = self._clean_strings(df, report)

        # Step 2: Parse date columns
        df = self._parse_dates(df, report)

        # Step 3: Convert numeric columns
        df = self._convert_numerics(df, report)

        # Step 4: Remove duplicates
        df = self._remove_duplicates(df, report)

        # Step 5: Handle nulls
        df = self._handle_nulls(df, report)

        # Step 6: Validate and clamp numeric ranges
        df = self._validate_ranges(df, report)

        # Step 7: Detect anomalies (flag, don't drop)
        df = self._detect_anomalies(df, report)

        # Step 8: Sort by asset_id if possible
        if "asset_id" in df.columns:
            df = df.sort_values("asset_id").reset_index(drop=True)

        report["final_rows"] = len(df)
        report["rows_removed"] = original_count - len(df)

        logger.info(f"CleaningAgent: done — {len(df)} rows, removed {report['rows_removed']}")
        logger.debug(df_summary(df))

        return {"cleaned_df": df, "cleaning_report": report}

    # ── Steps ─────────────────────────────────────────────────────────────────

    def _clean_strings(self, df: pd.DataFrame, report: Dict) -> pd.DataFrame:
        """Strip whitespace and normalize casing on text columns."""
        cleaned = []
        for col in TEXT_COLUMNS:
            if col in df.columns:
                df[col] = df[col].astype(str).str.strip()
                if col not in ["asset_id"]:
                    df[col] = df[col].str.title()
                cleaned.append(col)
        report["steps"].append({"step": "clean_strings", "columns": cleaned})
        return df

    def _parse_dates(self, df: pd.DataFrame, report: Dict) -> pd.DataFrame:
        """Parse all date columns to datetime."""
        parsed = []
        for col in DATE_COLUMNS:
            if col in df.columns:
                before_nulls = df[col].isnull().sum()
                df[col] = parse_date_column(df[col])
                after_nulls = df[col].isnull().sum()
                parsed.append({
                    "column": col,
                    "failed_parses": int(after_nulls - before_nulls),
                })
        report["steps"].append({"step": "parse_dates", "columns": parsed})
        return df

    def _convert_numerics(self, df: pd.DataFrame, report: Dict) -> pd.DataFrame:
        """Convert numeric columns with coercion."""
        converted = []
        for col in NUMERIC_COLUMNS:
            if col in df.columns:
                df[col] = safe_numeric(df[col])
                converted.append(col)
        report["steps"].append({"step": "convert_numerics", "columns": converted})
        return df

    def _remove_duplicates(self, df: pd.DataFrame, report: Dict) -> pd.DataFrame:
        """Remove duplicate rows based on asset_id."""
        before = len(df)
        if "asset_id" in df.columns:
            # Keep last occurrence (most recent data preferred)
            df = df.drop_duplicates(subset=["asset_id"], keep="last")
        else:
            df = df.drop_duplicates()
        removed = before - len(df)
        report["steps"].append({"step": "remove_duplicates", "removed": removed})
        logger.info(f"Removed {removed} duplicate rows")
        return df

    def _handle_nulls(self, df: pd.DataFrame, report: Dict) -> pd.DataFrame:
        """
        Strategy:
        - Numeric columns → fill with median
        - Date columns → leave as NaT (handled downstream)
        - Text columns → fill with 'Unknown'
        """
        actions = []

        for col in df.columns:
            null_count = int(df[col].isnull().sum())
            if null_count == 0:
                continue

            if col in DATE_COLUMNS:
                actions.append({"column": col, "action": "leave_NaT", "count": null_count})

            elif col in NUMERIC_COLUMNS or pd.api.types.is_numeric_dtype(df[col]):
                median_val = df[col].median()
                df[col] = df[col].fillna(median_val if pd.notna(median_val) else 0)
                actions.append({"column": col, "action": "fill_median", "count": null_count, "value": median_val})

            else:
                df[col] = df[col].fillna("Unknown")
                actions.append({"column": col, "action": "fill_unknown", "count": null_count})

        # Drop rows where critical required fields are still null
        critical = ["asset_id", "asset_name", "purchase_date"]
        before = len(df)
        df = df.dropna(subset=[c for c in critical if c in df.columns])
        dropped = before - len(df)
        if dropped:
            logger.warning(f"Dropped {dropped} rows missing critical fields")
        actions.append({"step": "drop_critical_nulls", "dropped": dropped})

        report["steps"].append({"step": "handle_nulls", "actions": actions})
        return df

    def _validate_ranges(self, df: pd.DataFrame, report: Dict) -> pd.DataFrame:
        """Clamp numeric columns to valid ranges."""
        if "cost" in df.columns:
            df["cost"] = df["cost"].clip(lower=0)
        if "failure_count" in df.columns:
            df["failure_count"] = df["failure_count"].clip(lower=0).fillna(0).astype(int)

        # Reject assets with purchase_date in the future
        if "purchase_date" in df.columns:
            today = pd.Timestamp.now()
            future_mask = df["purchase_date"] > today
            if future_mask.any():
                count = int(future_mask.sum())
                logger.warning(f"Clamping {count} purchase_date values from future to today")
                df.loc[future_mask, "purchase_date"] = today
                report["steps"].append({"step": "clamp_future_dates", "count": count})

        return df

    def _detect_anomalies(self, df: pd.DataFrame, report: Dict) -> pd.DataFrame:
        """
        Use IQR method to flag statistical outliers.
        Adds 'anomaly_flag' column — does NOT drop rows.
        """
        df["anomaly_flag"] = False
        anomaly_cols = [c for c in ["cost", "failure_count"] if c in df.columns]
        flags = pd.Series([False] * len(df), index=df.index)

        for col in anomaly_cols:
            q1 = df[col].quantile(0.25)
            q3 = df[col].quantile(0.75)
            iqr = q3 - q1
            lower = q1 - 3 * iqr
            upper = q3 + 3 * iqr
            mask = (df[col] < lower) | (df[col] > upper)
            flags = flags | mask
            logger.info(f"Anomaly: {mask.sum()} outliers in '{col}' ({lower:.1f} – {upper:.1f})")

        df["anomaly_flag"] = flags
        report["anomaly_count"] = int(flags.sum())
        report["steps"].append({"step": "detect_anomalies", "flagged": int(flags.sum())})
        return df


# ── LangGraph node function ───────────────────────────────────────────────────

def cleaning_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """LangGraph node: Clean the raw DataFrame."""
    agent = CleaningAgent()
    result = agent.run(state.get("raw_df"))

    return {
        **state,
        "cleaned_df": result["cleaned_df"],
        "cleaning_report": result["cleaning_report"],
        "status": "cleaning_complete",
    }
