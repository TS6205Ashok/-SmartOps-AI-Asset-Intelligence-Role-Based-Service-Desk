"""
database/models.py
SQLAlchemy ORM models for all tables.
Tables: assets, service_logs, alerts, predictions, users
"""

from sqlalchemy import (
    Column, Integer, String, Float, DateTime, Boolean, Text, ForeignKey, Date
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database.db import Base


class Asset(Base):
    __tablename__ = "assets"

    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(String(50), unique=True, nullable=False, index=True)
    asset_type = Column(String(50), nullable=False)   # Computer, Laptop, Printer, etc.
    brand = Column(String(100))
    model = Column(String(100))
    serial_number = Column(String(100), unique=True)
    location = Column(String(200))
    department = Column(String(100))
    purchase_date = Column(Date)
    purchase_cost = Column(Float)
    warranty_expiry = Column(Date)
    status = Column(String(50), default="Active")  # Active, Retired, Under Repair
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    service_logs = relationship("ServiceLog", back_populates="asset")
    predictions = relationship("Prediction", back_populates="asset")
    alerts = relationship("Alert", back_populates="asset")


class ServiceLog(Base):
    __tablename__ = "service_logs"

    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(String(50), ForeignKey("assets.asset_id"), nullable=False)
    service_date = Column(Date, nullable=False)
    service_type = Column(String(100))   # Routine, Repair, Replacement
    technician = Column(String(100))
    cost = Column(Float, default=0.0)
    notes = Column(Text)
    next_service_due = Column(Date)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    asset = relationship("Asset", back_populates="service_logs")


class Prediction(Base):
    __tablename__ = "predictions"

    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(String(50), ForeignKey("assets.asset_id"), nullable=False)
    prediction_date = Column(DateTime(timezone=True), server_default=func.now())
    health_score = Column(Float)            # 0–100
    failure_probability = Column(Float)     # 0.0–1.0
    risk_level = Column(String(20))         # Low, Medium, High, Critical
    service_due_days = Column(Integer)      # Days until next service recommended
    replacement_needed = Column(Boolean, default=False)
    model_version = Column(String(50))

    asset = relationship("Asset", back_populates="predictions")


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(String(50), ForeignKey("assets.asset_id"), nullable=False)
    alert_type = Column(String(50))         # Critical, Warning, Info
    message = Column(Text)
    sent_to = Column(String(500))           # Comma-separated emails
    sent_at = Column(DateTime(timezone=True), server_default=func.now())
    acknowledged = Column(Boolean, default=False)

    asset = relationship("Asset", back_populates="alerts")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, nullable=False)
    email = Column(String(200), unique=True, nullable=False)
    role = Column(String(50), default="viewer")   # admin, manager, viewer
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
