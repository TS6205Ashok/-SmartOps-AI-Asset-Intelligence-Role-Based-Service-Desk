"""
ml/predict.py
Load saved models and run batch predictions on asset dataframes.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np
import joblib
from pathlib import Path

from ml.preprocessing import clean_dataframe
from ml.feature_engineering import add_features, get_feature_columns
from utils.config import config
from utils.logger import get_logger

logger = get_logger(__name__)

MODELS_DIR = config.SAVED_MODELS_DIR

_health_model = None
_risk_model = None
_feature_cols = None


def _load_models():
    global _health_model, _risk_model, _feature_cols
    health_path = MODELS_DIR / "health_score_model.joblib"
    risk_path = MODELS_DIR / "failure_risk_model.joblib"
    features_path = MODELS_DIR / "feature_columns.joblib"

    if not health_path.exists():
        raise FileNotFoundError(
            f"Models not found at {MODELS_DIR}. Run: python ml/train_model.py"
        )

    if _health_model is None:
        _health_model = joblib.load(health_path)
        _risk_model = joblib.load(risk_path)
        _feature_cols = joblib.load(features_path)
        logger.info("Models loaded from disk.")


def get_risk_label(probability: float) -> str:
    if probability >= 0.75:
        return "Critical"
    elif probability >= 0.5:
        return "High"
    elif probability >= 0.25:
        return "Medium"
    else:
        return "Low"


def predict(df: pd.DataFrame) -> pd.DataFrame:
    """
    Run health score and failure risk predictions on a dataframe.

    Returns the original dataframe enriched with prediction columns:
      - health_score (float, 0–100)
      - failure_probability (float, 0–1)
      - risk_label (str: Low/Medium/High/Critical)
      - service_due_days (int)
      - replacement_needed (bool)
    """
    _load_models()

    df_clean = clean_dataframe(df.copy())
    df_clean = add_features(df_clean)

    feature_cols = _feature_cols or get_feature_columns()
    X = df_clean[feature_cols].fillna(0)

    # Predictions
    health_scores = _health_model.predict(X).clip(0, 100)
    failure_probs = _risk_model.predict_proba(X)[:, 1]
    risk_labels = [get_risk_label(p) for p in failure_probs]

    # Estimate days until service is needed
    service_due_days = np.where(
        df_clean["overdue_service"] == 1,
        0,
        (df_clean["expected_service_interval"] - df_clean["days_since_last_service"]).clip(0),
    ).astype(int)

    # Replacement flag: health < 20 or failure prob > 0.85
    replacement_needed = (health_scores < 20) | (failure_probs > 0.85)

    result = df_clean.copy()
    result["health_score"] = np.round(health_scores, 1)
    result["failure_probability"] = np.round(failure_probs, 3)
    result["risk_label"] = risk_labels
    result["service_due_days"] = service_due_days
    result["replacement_needed"] = replacement_needed

    logger.info(f"Predictions complete for {len(result)} assets.")
    return result


def predict_from_csv(csv_path: str) -> pd.DataFrame:
    """Convenience wrapper — load CSV, predict, return result."""
    df = pd.read_csv(csv_path)
    return predict(df)


def get_summary_stats(df_with_predictions: pd.DataFrame) -> dict:
    """Return summary statistics for the dashboard KPI cards."""
    df = df_with_predictions
    return {
        "total_assets": len(df),
        "healthy": int((df["health_score"] >= 60).sum()),
        "warning": int(((df["health_score"] >= 30) & (df["health_score"] < 60)).sum()),
        "critical": int((df["health_score"] < 30).sum()),
        "avg_health": float(df["health_score"].mean()),
        "services_due": int((df["service_due_days"] == 0).sum()),
        "replacement_needed": int(df["replacement_needed"].sum()),
        "high_risk": int((df["risk_label"].isin(["High", "Critical"])).sum()),
    }
