"""
Dashboard Reports helpers — generates downloadable bytes for Streamlit.
"""

from typing import Any, Dict, Optional

from agents.report_agent import ReportAgent
from utils.helpers import first_available_df
from utils.logger import get_logger

logger = get_logger(__name__)


def get_excel_download(state: Dict[str, Any]) -> Optional[bytes]:
    """Return Excel report bytes for Streamlit download button."""
    try:
        agent = ReportAgent()
        return agent.get_excel_bytes(state)
    except Exception as e:
        logger.error(f"Excel download error: {e}")
        return None


def get_pdf_download(state: Dict[str, Any]) -> Optional[bytes]:
    """Return PDF report bytes for Streamlit download button."""
    try:
        agent = ReportAgent()
        return agent.get_pdf_bytes(state)
    except Exception as e:
        logger.error(f"PDF download error: {e}")
        return None


def get_csv_download(state: Dict[str, Any]) -> Optional[bytes]:
    """Return CSV bytes for Streamlit download button."""
    import io
    df = first_available_df(state, "predictions_df", "features_df", "cleaned_df")
    if df is None:
        return None
    buf = io.BytesIO()
    df.to_csv(buf, index=False)
    return buf.getvalue()
