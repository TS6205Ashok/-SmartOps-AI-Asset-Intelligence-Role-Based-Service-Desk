"""
agents/data_agent.py
Fetches and loads asset data from CSV or database.
"""

import pandas as pd
from pathlib import Path
from utils.config import config
from utils.logger import get_logger

logger = get_logger(__name__)


class DataAgent:
    """
    Responsible for loading IT asset data from various sources:
    - CSV / Excel files
    - Uploaded files
    - Database (future)
    """

    def __init__(self):
        self._cache: pd.DataFrame | None = None
        self._source: str = ""

    def load_from_csv(self, path: str | Path = None) -> pd.DataFrame:
        """Load asset data from a CSV file."""
        if path is None:
            path = config.DATA_RAW_DIR / "sample_assets.csv"
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Data file not found: {path}")
        df = pd.read_csv(path)
        logger.info(f"DataAgent: Loaded {len(df)} records from {path}")
        self._cache = df
        self._source = str(path)
        return df

    def load_from_excel(self, path: str | Path) -> pd.DataFrame:
        """Load asset data from an Excel file."""
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Excel file not found: {path}")
        df = pd.read_excel(path)
        logger.info(f"DataAgent: Loaded {len(df)} records from Excel: {path}")
        self._cache = df
        self._source = str(path)
        return df

    def load_from_upload(self, uploaded_file) -> pd.DataFrame:
        """Load from Streamlit UploadedFile object."""
        name = uploaded_file.name.lower()
        if name.endswith(".csv"):
            df = pd.read_csv(uploaded_file)
        elif name.endswith((".xlsx", ".xls")):
            df = pd.read_excel(uploaded_file)
        else:
            raise ValueError(f"Unsupported file format: {name}")
        logger.info(f"DataAgent: Loaded {len(df)} records from upload: {name}")
        self._cache = df
        self._source = name
        return df

    def get_cached_data(self) -> pd.DataFrame | None:
        return self._cache

    def filter_by_type(self, df: pd.DataFrame, asset_type: str) -> pd.DataFrame:
        """Filter assets by type (case-insensitive)."""
        return df[df["asset_type"].str.lower().str.contains(asset_type.lower(), na=False)]

    def filter_by_location(self, df: pd.DataFrame, location: str) -> pd.DataFrame:
        return df[df["location"].str.lower().str.contains(location.lower(), na=False)]

    def filter_by_status(self, df: pd.DataFrame, status: str) -> pd.DataFrame:
        return df[df["status"].str.lower() == status.lower()]
