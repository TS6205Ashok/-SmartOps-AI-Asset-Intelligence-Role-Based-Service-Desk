"""
Upload Agent — validates and ingests CSV/Excel files into a cleaned DataFrame.
This is the entry point of the LangGraph pipeline.
"""

import io
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from utils.config import settings
from utils.helpers import (
    normalize_dataframe_columns,
    apply_column_aliases,
    df_summary,
    now_str,
)
from utils.logger import get_logger

logger = get_logger(__name__)

# Required columns after normalization
REQUIRED_COLUMNS: List[str] = [
    "asset_id",
    "asset_name",
    "category",
    "brand",
    "purchase_date",
    "last_service_date",
]

OPTIONAL_DEFAULTS: Dict[str, Any] = {
    "model": "Unknown",
    "location": "Unknown",
    "assigned_to": "Unassigned",
    "warranty_expiry": None,
    "cost": 0.0,
    "failure_count": 0,
    "status": "Active",
}


class UploadAgent:
    """
    Accepts a file-like object (Streamlit UploadedFile or path),
    validates schema, normalizes columns, and returns a raw DataFrame
    along with a validation report.
    """

    def __init__(self):
        self.upload_dir = settings.UPLOADS_DIR

    # ── Public API ────────────────────────────────────────────────────────────

    def run(self, file_input: Any, filename: str = "upload") -> Dict[str, Any]:
        """
        Main entry point.

        Args:
            file_input: Streamlit UploadedFile, file path, or bytes-like object
            filename: Original filename for logging/saving

        Returns:
            dict with keys: df, validation_report, saved_path, errors
        """
        logger.info(f"UploadAgent: processing '{filename}'")
        errors: List[str] = []

        try:
            raw_df = self._read_file(file_input, filename)
        except Exception as e:
            logger.error(f"Failed to read file: {e}")
            return {"df": None, "validation_report": {}, "saved_path": None, "errors": [str(e)]}

        # Normalize columns
        raw_df = normalize_dataframe_columns(raw_df)
        raw_df = apply_column_aliases(raw_df)

        # Validate
        validation_report = self._validate(raw_df, errors)

        if errors:
            logger.warning(f"Validation issues: {errors}")

        # Add optional columns with defaults
        raw_df = self._fill_optional(raw_df)

        # Save to disk
        saved_path = self._save(raw_df, filename)

        logger.info(f"UploadAgent: loaded {len(raw_df)} rows, {len(raw_df.columns)} columns")
        logger.debug(df_summary(raw_df))

        return {
            "df": raw_df,
            "validation_report": validation_report,
            "saved_path": str(saved_path),
            "errors": errors,
        }

    # ── Private Helpers ───────────────────────────────────────────────────────

    def _read_file(self, file_input: Any, filename: str) -> pd.DataFrame:
        """Read CSV or Excel files from various input types."""
        ext = Path(filename).suffix.lower()

        if hasattr(file_input, "read"):
            content = file_input.read()
            buffer = io.BytesIO(content)
        elif isinstance(file_input, (str, Path)):
            buffer = open(file_input, "rb")
            ext = Path(str(file_input)).suffix.lower()
        elif isinstance(file_input, bytes):
            buffer = io.BytesIO(file_input)
        else:
            raise ValueError(f"Unsupported file_input type: {type(file_input)}")

        if ext in [".xlsx", ".xls"]:
            df = pd.read_excel(buffer, engine="openpyxl")
        elif ext == ".csv":
            # Try multiple encodings
            if hasattr(buffer, "seek"):
                buffer.seek(0)
            try:
                df = pd.read_csv(buffer, encoding="utf-8")
            except UnicodeDecodeError:
                if hasattr(buffer, "seek"):
                    buffer.seek(0)
                df = pd.read_csv(buffer, encoding="latin-1")
        else:
            raise ValueError(f"Unsupported file extension: '{ext}'. Use .csv, .xlsx, or .xls")

        if df.empty:
            raise ValueError("Uploaded file is empty")

        return df

    def _validate(self, df: pd.DataFrame, errors: List[str]) -> Dict[str, Any]:
        """Check for required columns and return a validation report."""
        present_cols = set(df.columns.tolist())
        required_set = set(REQUIRED_COLUMNS)
        missing = required_set - present_cols
        extra = present_cols - required_set - set(OPTIONAL_DEFAULTS.keys())

        if missing:
            errors.append(f"Missing required columns: {sorted(missing)}")

        null_report = df.isnull().sum().to_dict()
        high_null_cols = [c for c, n in null_report.items() if n > len(df) * 0.5]
        if high_null_cols:
            errors.append(f"Columns with >50% null values: {high_null_cols}")

        return {
            "total_rows": len(df),
            "total_columns": len(df.columns),
            "missing_required_columns": sorted(missing),
            "extra_columns": sorted(extra),
            "null_counts": null_report,
            "high_null_columns": high_null_cols,
            "is_valid": len(missing) == 0,
        }

    def _fill_optional(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add optional columns with default values if not present."""
        for col, default in OPTIONAL_DEFAULTS.items():
            if col not in df.columns:
                df[col] = default
        return df

    def _save(self, df: pd.DataFrame, original_filename: str) -> Path:
        """Persist raw upload to disk as CSV."""
        stem = Path(original_filename).stem
        path = self.upload_dir / f"{stem}_{now_str()}.csv"
        df.to_csv(path, index=False)
        logger.info(f"Saved upload to: {path}")
        return path


# ── LangGraph node function ───────────────────────────────────────────────────

def upload_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    LangGraph node: Upload & validate the incoming file.
    Expects state['file_input'] and state['filename'].
    """
    agent = UploadAgent()
    result = agent.run(state.get("file_input"), state.get("filename", "upload.csv"))

    return {
        **state,
        "raw_df": result["df"],
        "validation_report": result["validation_report"],
        "upload_path": result["saved_path"],
        "errors": state.get("errors", []) + result["errors"],
        "status": "upload_complete" if result["df"] is not None else "upload_failed",
    }
