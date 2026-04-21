"""
ML Prediction Agent — trains or loads XGBoost models for:
  - failure_risk_score (regression 0–1)
  - maintenance_urgency (multiclass: low/medium/high/critical)
  - replacement_recommended (binary classification)

Models are persisted to disk and reloaded on subsequent runs.
"""

import pickle
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder
from sklearn.metrics import (
    mean_squared_error,
    accuracy_score,
    classification_report,
)
import xgboost as xgb

from utils.config import settings
from utils.helpers import score_to_risk_level
from utils.logger import get_logger

logger = get_logger(__name__)

MODEL_DIR = settings.MODELS_DIR

FEATURE_COLS = [
    "asset_age_years",
    "days_since_last_service",
    "days_since_purchase",
    "failure_count",
    "maintenance_score",
    "overdue_service",
    "warranty_active",
    "reliability_score",
    "expected_lifespan_years",
    "recommended_service_interval_days",
    "life_used_pct",
    "resale_value_percentage",
    "health_score",
]

TARGETS = {
    "failure_risk": "risk_score_raw",          # 0-1 regression
    "maintenance_urgency": "risk_level",        # 4-class classification
    "replacement_recommended": "life_used_pct", # binary (>= 80% life used)
}

URGENCY_MAP = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
URGENCY_INV = {v: k for k, v in URGENCY_MAP.items()}


class PredictionAgent:
    """
    Trains or loads XGBoost models and generates predictions + explanations
    for every asset in the features DataFrame.
    """

    def __init__(self):
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        self.models: Dict[str, Any] = {}
        self.model_metrics: Dict[str, Any] = {}

    # ── Public API ────────────────────────────────────────────────────────────

    def run(self, features_df: pd.DataFrame, browser_research: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Run predictions on features_df, incorporating browser research data.

        Args:
            features_df: DataFrame with asset features
            browser_research: Dict containing 'individual_assets' and 'unique_products' research

        Returns:
            dict with keys: predictions_df, model_metrics, feature_importance, browser_comparison
        """
        if features_df is None or features_df.empty:
            return {
                "predictions_df": pd.DataFrame(),
                "model_metrics": {},
                "feature_importance": {},
                "browser_comparison": {}
            }

        df = features_df.copy()

        # Integrate browser research data into features
        if browser_research:
            df = self._integrate_browser_research(df, browser_research)

        # Prepare feature matrix
        X = self._prepare_features(df)

        # Load or train models (now with browser-enhanced data)
        self._load_or_train(X, df)

        # Generate predictions
        df = self._predict(df, X)

        # Compare browser data with Excel data
        browser_comparison = self._compare_browser_vs_excel(df, browser_research) if browser_research else {}

        logger.info(f"PredictionAgent: predictions complete for {len(df)} assets with browser integration")

        return {
            "predictions_df": df,
            "model_metrics": self.model_metrics,
            "feature_importance": self._get_feature_importance(),
            "browser_comparison": browser_comparison,
        }

    # ── Browser Research Integration ──────────────────────────────────────────

    def _integrate_browser_research(self, df: pd.DataFrame, browser_research: Dict[str, Any]) -> pd.DataFrame:
        """
        Integrate browser research data into the DataFrame for enhanced ML training.
        """
        individual_assets = browser_research.get('individual_assets', {})

        # Add browser research columns
        browser_columns = [
            'browser_service_interval_days',
            'browser_warranty_years',
            'browser_reliability_score',
            'browser_maintenance_priority',
            'browser_service_urgency',
            'browser_days_until_service',
            'browser_next_service_date',
        ]

        for col in browser_columns:
            df[col] = np.nan

        # Populate browser data for each asset
        for idx, row in df.iterrows():
            asset_id = str(row.get('asset_id', f'asset_{idx}'))

            if asset_id in individual_assets:
                research = individual_assets[asset_id]

                # Extract browser research data
                df.at[idx, 'browser_service_interval_days'] = research.get('recommended_service_interval_days', np.nan)
                df.at[idx, 'browser_warranty_years'] = research.get('warranty_info', {}).get('years', np.nan)
                df.at[idx, 'browser_reliability_score'] = research.get('reliability_score', np.nan)
                df.at[idx, 'browser_maintenance_priority'] = research.get('maintenance_priority', 'Medium')
                df.at[idx, 'browser_service_urgency'] = research.get('service_urgency_level', 5)
                df.at[idx, 'browser_days_until_service'] = research.get('days_until_next_service', np.nan)
                df.at[idx, 'browser_next_service_date'] = research.get('next_service_due_date', None)

        # Update FEATURE_COLS to include browser features
        global FEATURE_COLS
        browser_features = [
            'browser_service_interval_days',
            'browser_warranty_years',
            'browser_reliability_score',
            'browser_service_urgency',
            'browser_days_until_service',
        ]

        for feature in browser_features:
            if feature not in FEATURE_COLS:
                FEATURE_COLS.append(feature)

        logger.info(f"Integrated browser research for {len(individual_assets)} assets")
        return df

    def _compare_browser_vs_excel(self, df: pd.DataFrame, browser_research: Dict[str, Any]) -> Dict[str, Any]:
        """
        Compare browser research data with Excel data to identify discrepancies and insights.
        """
        individual_assets = browser_research.get('individual_assets', {})

        comparisons = {
            'total_assets': len(df),
            'assets_with_browser_data': len(individual_assets),
            'service_interval_discrepancies': [],
            'warranty_discrepancies': [],
            'maintenance_recommendations': [],
            'urgent_service_alerts': [],
        }

        for idx, row in df.iterrows():
            asset_id = str(row.get('asset_id', f'asset_{idx}'))

            if asset_id in individual_assets:
                research = individual_assets[asset_id]

                # Compare service intervals
                excel_interval = row.get('recommended_service_interval_days', np.nan)
                browser_interval = research.get('recommended_service_interval_days', np.nan)

                if not (np.isnan(excel_interval) or np.isnan(browser_interval)):
                    diff = abs(excel_interval - browser_interval)
                    if diff > 30:  # More than 30 days difference
                        comparisons['service_interval_discrepancies'].append({
                            'asset_id': asset_id,
                            'excel_interval': excel_interval,
                            'browser_interval': browser_interval,
                            'difference_days': diff,
                            'recommendation': 'Review service schedule'
                        })

                # Compare warranty info
                excel_warranty = row.get('warranty_years', np.nan)
                browser_warranty = research.get('warranty_info', {}).get('years', np.nan)

                if not (np.isnan(excel_warranty) or np.isnan(browser_warranty)):
                    if abs(excel_warranty - browser_warranty) > 0:
                        comparisons['warranty_discrepancies'].append({
                            'asset_id': asset_id,
                            'excel_warranty': excel_warranty,
                            'browser_warranty': browser_warranty,
                            'recommendation': 'Verify warranty status'
                        })

                # Check for urgent service needs
                days_until_service = research.get('days_until_next_service', np.nan)
                if not np.isnan(days_until_service) and days_until_service <= 30:
                    comparisons['urgent_service_alerts'].append({
                        'asset_id': asset_id,
                        'days_until_service': days_until_service,
                        'priority': 'HIGH',
                        'recommendation': 'Schedule service immediately'
                    })

                # Add maintenance recommendations
                priority = research.get('maintenance_priority', 'Medium')
                if priority in ['High', 'Critical']:
                    comparisons['maintenance_recommendations'].append({
                        'asset_id': asset_id,
                        'priority': priority,
                        'reason': research.get('key_maintenance_requirements', 'Based on browser research'),
                        'action_required': 'Immediate attention needed'
                    })

        logger.info(f"Browser vs Excel comparison complete: {len(comparisons['service_interval_discrepancies'])} discrepancies found")
        return comparisons

    # ── Feature Preparation ───────────────────────────────────────────────────

    def _prepare_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Select and clean the feature matrix."""
        available = [c for c in FEATURE_COLS if c in df.columns]
        X = df[available].copy()

        # Fill any remaining NaNs with 0
        X = X.fillna(0)

        # Ensure all numeric
        for col in X.columns:
            X[col] = pd.to_numeric(X[col], errors="coerce").fillna(0)

        return X

    # ── Model Load / Train ────────────────────────────────────────────────────

    def _load_or_train(self, X: pd.DataFrame, df: pd.DataFrame) -> None:
        """Load models from disk if available, otherwise train from scratch."""
        model_paths = {
            "failure_risk": MODEL_DIR / "failure_risk_model.pkl",
            "maintenance_urgency": MODEL_DIR / "urgency_model.pkl",
            "replacement": MODEL_DIR / "replacement_model.pkl",
        }

        all_models_exist = all(p.exists() for p in model_paths.values())

        if all_models_exist and len(df) < 50:
            logger.info("Loading pre-trained models from disk")
            for name, path in model_paths.items():
                with open(path, "rb") as f:
                    self.models[name] = pickle.load(f)
        else:
            logger.info("Training XGBoost models...")
            self._train(X, df, model_paths)

    def _train(
        self,
        X: pd.DataFrame,
        df: pd.DataFrame,
        model_paths: Dict[str, Path],
    ) -> None:
        """Train all three XGBoost models."""

        # ── 1. Failure Risk Regression ─────────────────────────────────
        y_risk = df.get("risk_score_raw", pd.Series(np.random.uniform(0.1, 0.9, len(df))))
        y_risk = pd.to_numeric(y_risk, errors="coerce").fillna(0.5)

        X_tr, X_te, y_tr, y_te = train_test_split(X, y_risk, test_size=0.2, random_state=42)
        risk_model = xgb.XGBRegressor(
            n_estimators=200,
            learning_rate=0.05,
            max_depth=5,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=42,
            verbosity=0,
        )
        risk_model.fit(X_tr, y_tr)
        risk_preds = risk_model.predict(X_te)
        rmse = np.sqrt(mean_squared_error(y_te, risk_preds))
        self.models["failure_risk"] = risk_model
        self.model_metrics["failure_risk"] = {"rmse": round(float(rmse), 4)}
        logger.info(f"Failure risk model RMSE: {rmse:.4f}")

        # ── 2. Maintenance Urgency Multiclass ─────────────────────────
        if "risk_level" in df.columns:
            y_urgency = df["risk_level"].map(URGENCY_MAP).fillna(1).astype(int)
        else:
            y_urgency = (y_risk * 3).clip(0, 3).round().astype(int)

        X_tr, X_te, y_tr, y_te = train_test_split(X, y_urgency, test_size=0.2, random_state=42)
        urgency_model = xgb.XGBClassifier(
            n_estimators=200,
            learning_rate=0.05,
            max_depth=4,
            num_class=4,
            objective="multi:softmax",
            random_state=42,
            verbosity=0,
            use_label_encoder=False,
            eval_metric="mlogloss",
        )
        urgency_model.fit(X_tr, y_tr)
        urg_preds = urgency_model.predict(X_te)
        acc = accuracy_score(y_te, urg_preds)
        self.models["maintenance_urgency"] = urgency_model
        self.model_metrics["maintenance_urgency"] = {"accuracy": round(float(acc), 4)}
        logger.info(f"Maintenance urgency accuracy: {acc:.4f}")

        # ── 3. Replacement Recommended Binary ─────────────────────────
        life_pct = df.get("life_used_pct", pd.Series([50.0] * len(df))).fillna(50)
        y_replace = (life_pct >= 80).astype(int)

        X_tr, X_te, y_tr, y_te = train_test_split(X, y_replace, test_size=0.2, random_state=42)
        replace_model = xgb.XGBClassifier(
            n_estimators=150,
            learning_rate=0.1,
            max_depth=4,
            random_state=42,
            verbosity=0,
            use_label_encoder=False,
            eval_metric="logloss",
        )
        replace_model.fit(X_tr, y_tr)
        rep_preds = replace_model.predict(X_te)
        rep_acc = accuracy_score(y_te, rep_preds)
        self.models["replacement"] = replace_model
        self.model_metrics["replacement"] = {"accuracy": round(float(rep_acc), 4)}
        logger.info(f"Replacement model accuracy: {rep_acc:.4f}")

        # Save models
        for name, model in self.models.items():
            path = model_paths.get(name)
            if path:
                with open(path, "wb") as f:
                    pickle.dump(model, f)
                logger.info(f"Saved model: {path}")

    # ── Prediction ────────────────────────────────────────────────────────────

    def _predict(self, df: pd.DataFrame, X: pd.DataFrame) -> pd.DataFrame:
        """Run all models and append prediction columns."""
        # Failure risk score
        if "failure_risk" in self.models:
            preds = self.models["failure_risk"].predict(X).clip(0, 1)
            df["predicted_failure_risk"] = preds.round(4)
            df["predicted_risk_level"] = [score_to_risk_level(s) for s in preds]
        else:
            df["predicted_failure_risk"] = df.get("risk_score_raw", 0.5)
            df["predicted_risk_level"] = df.get("risk_level", "MEDIUM")

        # Maintenance urgency
        if "maintenance_urgency" in self.models:
            urg_preds = self.models["maintenance_urgency"].predict(X)
            df["predicted_maintenance_urgency"] = [URGENCY_INV.get(int(u), "MEDIUM") for u in urg_preds]
        else:
            df["predicted_maintenance_urgency"] = df.get("risk_level", "MEDIUM")

        # Replacement recommended
        if "replacement" in self.models:
            rep_preds = self.models["replacement"].predict(X)
            rep_proba = self.models["replacement"].predict_proba(X)[:, 1]
            df["replacement_recommended"] = rep_preds.astype(bool)
            df["replacement_probability"] = rep_proba.round(3)
        else:
            df["replacement_recommended"] = df.get("life_used_pct", 50) >= 80
            df["replacement_probability"] = 0.5

        # Remaining useful life (days) — use feature-engineered value + model adjustment
        rul = df.get("estimated_remaining_life_days", pd.Series([365] * len(df))).fillna(365)
        risk_adj = df.get("predicted_failure_risk", pd.Series([0.5] * len(df))).fillna(0.5)
        df["predicted_rul_days"] = (rul * (1 - risk_adj * 0.3)).round(0).astype(int).clip(0)

        return df

    def _get_feature_importance(self) -> Dict[str, Any]:
        """Return feature importances from the failure risk model."""
        model = self.models.get("failure_risk")
        if model is None:
            return {}

        importance = model.feature_importances_
        features = model.feature_names_in_ if hasattr(model, "feature_names_in_") else FEATURE_COLS[:len(importance)]
        return {f: round(float(i), 4) for f, i in sorted(zip(features, importance), key=lambda x: -x[1])}


# ── LangGraph node function ───────────────────────────────────────────────────

def prediction_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """LangGraph node: Run ML predictions on feature-engineered data with browser research integration."""
    agent = PredictionAgent()
    browser_research = state.get("web_research", {})
    result = agent.run(state.get("features_df"), browser_research)

    return {
        **state,
        "predictions_df": result["predictions_df"],
        "model_metrics": result["model_metrics"],
        "feature_importance": result["feature_importance"],
        "browser_comparison": result["browser_comparison"],
        "status": "predictions_complete",
    }
