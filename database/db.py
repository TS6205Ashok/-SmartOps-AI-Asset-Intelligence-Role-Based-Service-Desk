"""
database/db.py
SQLAlchemy engine and session factory.
Supports SQLite (default) and PostgreSQL.
"""

from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from utils.config import settings
from utils.logger import get_logger

logger = get_logger(__name__)

def _build_engine():
    db_url = settings.DATABASE_URL
    if db_url.startswith("sqlite:///./"):
        abs_path = Path(__file__).resolve().parent / "assets.db"
        db_url = f"sqlite:///{abs_path}"

    try:
        engine = create_engine(
            db_url,
            connect_args={"check_same_thread": False} if "sqlite" in db_url else {},
            echo=False,
        )
        return engine, db_url
    except Exception as exc:
        if "mysql" in db_url.lower():
            fallback_url = f"sqlite:///{Path(__file__).resolve().parent / 'assets.db'}"
            logger.warning(
                "Primary database unavailable (%s). Falling back to SQLite at %s.",
                exc,
                fallback_url,
            )
            engine = create_engine(
                fallback_url,
                connect_args={"check_same_thread": False},
                echo=False,
            )
            return engine, fallback_url
        raise


engine, db_url = _build_engine()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """Dependency: yields a DB session and closes it after use."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Create all tables if they don't exist."""
    from database import models  # noqa: F401 — import to register models
    Base.metadata.create_all(bind=engine)
    logger.info(f"Database initialized at: {db_url}")
