"""
database/queries.py
Reusable query functions for all tables.
"""

from sqlalchemy.orm import Session
from database.models import Asset, ServiceLog, Prediction, Alert
from utils.logger import get_logger

logger = get_logger(__name__)


# ─── Asset Queries ───────────────────────────────────────────────────────────

def get_all_assets(db: Session):
    return db.query(Asset).filter(Asset.status == "Active").all()


def get_asset_by_id(db: Session, asset_id: str):
    return db.query(Asset).filter(Asset.asset_id == asset_id).first()


def get_assets_by_type(db: Session, asset_type: str):
    return db.query(Asset).filter(Asset.asset_type.ilike(f"%{asset_type}%")).all()


def upsert_asset(db: Session, asset_data: dict):
    existing = get_asset_by_id(db, asset_data["asset_id"])
    if existing:
        for k, v in asset_data.items():
            setattr(existing, k, v)
    else:
        asset = Asset(**asset_data)
        db.add(asset)
    db.commit()


# ─── Prediction Queries ───────────────────────────────────────────────────────

def get_latest_predictions(db: Session, limit: int = 500):
    """Return the most recent prediction per asset."""
    from sqlalchemy import func
    subq = (
        db.query(
            Prediction.asset_id,
            func.max(Prediction.prediction_date).label("max_date"),
        )
        .group_by(Prediction.asset_id)
        .subquery()
    )
    return (
        db.query(Prediction)
        .join(
            subq,
            (Prediction.asset_id == subq.c.asset_id)
            & (Prediction.prediction_date == subq.c.max_date),
        )
        .limit(limit)
        .all()
    )


def get_critical_assets(db: Session, threshold: float = 30.0):
    return (
        db.query(Prediction)
        .filter(Prediction.health_score <= threshold)
        .order_by(Prediction.health_score.asc())
        .all()
    )


def save_prediction(db: Session, prediction_data: dict):
    pred = Prediction(**prediction_data)
    db.add(pred)
    db.commit()
    db.refresh(pred)
    return pred


# ─── Alert Queries ────────────────────────────────────────────────────────────

def save_alert(db: Session, alert_data: dict):
    alert = Alert(**alert_data)
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


def get_recent_alerts(db: Session, limit: int = 50):
    return (
        db.query(Alert)
        .order_by(Alert.sent_at.desc())
        .limit(limit)
        .all()
    )


# ─── Service Log Queries ──────────────────────────────────────────────────────

def get_service_history(db: Session, asset_id: str):
    return (
        db.query(ServiceLog)
        .filter(ServiceLog.asset_id == asset_id)
        .order_by(ServiceLog.service_date.desc())
        .all()
    )


def get_upcoming_services(db: Session, days_ahead: int = 30):
    from datetime import date, timedelta
    cutoff = date.today() + timedelta(days=days_ahead)
    return (
        db.query(ServiceLog)
        .filter(ServiceLog.next_service_due <= cutoff)
        .order_by(ServiceLog.next_service_due.asc())
        .all()
    )
