"""
ml/train_model.py
XGBoost training pipeline for:
  1. Health Score prediction (regression, 0-100)
  2. Failure Risk classification (binary: 0=Low, 1=High)

Run: python ml/train_model.py
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np
import joblib
from pathlib import Path
from datetime import date

from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.metrics import (
    mean_absolute_error, r2_score,
    classification_report, roc_auc_score
)
from xgboost import XGBRegressor, XGBClassifier

from ml.preprocessing import clean_dataframe
from ml.feature_engineering import add_features, get_feature_columns
from utils.config import settings as config
from utils.logger import get_logger

logger = get_logger(__name__)

MODELS_DIR = config.SAVED_MODELS_DIR
MODELS_DIR.mkdir(parents=True, exist_ok=True)


def compute_health_score(df: pd.DataFrame) -> pd.Series:
    """
    Synthetic health score formula (0-100).
    This is the regression target. In production, replace with real measured values.
    """
    today = date.today()
    score = 100.0

    # Penalize age (max -30 for 5+ years old)
    age_penalty = np.clip(df["asset_age_years"] * 6, 0, 30)
    score -= age_penalty

    # Penalize failures (max -35)
    failure_penalty = np.clip(df["failures"] * 10, 0, 35)
    score -= failure_penalty

    # Penalize overdue service (max -20)
    overdue_penalty = np.clip(df["overdue_ratio"] * 10, 0, 20)
    score -= overdue_penalty

    # Reward good brand score (up to +15)
    brand_bonus = (df["brand_score"] - 7.0) * 3
    score += brand_bonus.clip(0, 15)

    # Reward active warranty (+5)
    score += df["warranty_active"] * 5

    # Penalize high failure rate (max -15)
    failure_rate_penalty = np.clip(df["failure_rate"] * 8, 0, 15)
    score -= failure_rate_penalty

    # Clip to valid range
    return score.clip(0, 100).round(2)


def compute_failure_label(health_score: pd.Series) -> pd.Series:
    """Binary label: 1 = High risk (health < 40), 0 = Low risk."""
    return (health_score < 40).astype(int)


def train(data_path: str = None):
    # ─── Load Data ────────────────────────────────────────────────────────────
    if data_path is None:
        data_path = config.DATA_RAW_DIR / "sample_assets.csv"

    logger.info(f"Loading data from: {data_path}")
    df = pd.read_csv(data_path)
    logger.info(f"Loaded {len(df)} records")

    # ─── Clean & Feature Engineer ─────────────────────────────────────────────
    df = clean_dataframe(df)
    df = add_features(df)

    # ─── Create Targets ───────────────────────────────────────────────────────
    df["health_score"] = compute_health_score(df)
    df["failure_label"] = compute_failure_label(df["health_score"])

    logger.info(f"Health score range: {df['health_score'].min():.1f} – {df['health_score'].max():.1f}")
    logger.info(f"Failure label distribution:\n{df['failure_label'].value_counts().to_string()}")

    # ─── Features ─────────────────────────────────────────────────────────────
    feature_cols = get_feature_columns()
    X = df[feature_cols].fillna(0)
    y_health = df["health_score"]
    y_failure = df["failure_label"]

    X_train, X_test, yh_train, yh_test, yf_train, yf_test = train_test_split(
        X, y_health, y_failure, test_size=0.2, random_state=42
    )

    # ─── Train Health Score Model (Regression) ────────────────────────────────
    logger.info("Training XGBoost Health Score Regressor...")
    health_model = XGBRegressor(
        n_estimators=300,
        max_depth=6,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=42,
        eval_metric="mae",
        early_stopping_rounds=20,
        verbosity=0,
    )
    health_model.fit(
        X_train, yh_train,
        eval_set=[(X_test, yh_test)],
        verbose=False,
    )

    yh_pred = health_model.predict(X_test)
    mae = mean_absolute_error(yh_test, yh_pred)
    r2 = r2_score(yh_test, yh_pred)
    logger.info(f"  Health Score — MAE: {mae:.2f}, R²: {r2:.4f}")

    # ─── Train Failure Risk Model (Classification) ────────────────────────────
    logger.info("Training XGBoost Failure Risk Classifier...")
    risk_model = XGBClassifier(
        n_estimators=300,
        max_depth=5,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        scale_pos_weight=2,
        random_state=42,
        eval_metric="logloss",
        early_stopping_rounds=20,
        verbosity=0,
        use_label_encoder=False,
    )
    risk_model.fit(
        X_train, yf_train,
        eval_set=[(X_test, yf_test)],
        verbose=False,
    )

    yf_pred = risk_model.predict(X_test)
    yf_prob = risk_model.predict_proba(X_test)[:, 1]
    auc = roc_auc_score(yf_test, yf_prob)
    logger.info(f"  Failure Risk — AUC: {auc:.4f}")
    logger.info(f"  Classification Report:\n{classification_report(yf_test, yf_pred)}")

    # ─── Feature Importance ───────────────────────────────────────────────────
    importance = pd.Series(
        health_model.feature_importances_, index=feature_cols
    ).sort_values(ascending=False)
    logger.info(f"Top features:\n{importance.head(5).to_string()}")

    # ─── Save Models ──────────────────────────────────────────────────────────
    health_path = MODELS_DIR / "health_score_model.joblib"
    risk_path = MODELS_DIR / "failure_risk_model.joblib"
    features_path = MODELS_DIR / "feature_columns.joblib"

    joblib.dump(health_model, health_path)
    joblib.dump(risk_model, risk_path)
    joblib.dump(feature_cols, features_path)

    logger.info(f"[OK] Models saved to {MODELS_DIR}")
    print(f"\n[OK] Training complete!")
    print(f"   Health Score MAE : {mae:.2f}")
    print(f"   Failure Risk AUC : {auc:.4f}")
    print(f"   Models saved to  : {MODELS_DIR}")

    return {
        "health_mae": mae,
        "health_r2": r2,
        "failure_auc": auc,
    }


if __name__ == "__main__":
    # Auto-generate sample data if not present
    sample_path = config.DATA_RAW_DIR / "sample_assets.csv"
    if not sample_path.exists():
        print("[INFO] Generating sample data...")
        import subprocess
        subprocess.run([sys.executable, str(config.BASE_DIR / "data" / "generate_sample_data.py")])

    train()
