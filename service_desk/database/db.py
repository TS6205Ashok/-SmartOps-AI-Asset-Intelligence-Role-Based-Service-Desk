"""
Database connection and initialization
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from service_desk.database.models import Base

# Load environment variables
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_SQLITE_URL = f"sqlite:///{(BASE_DIR / 'service_desk.db').as_posix()}"
DATABASE_URL = os.getenv("DATABASE_URL", "mysql+pymysql://root:password@localhost/service_desk_db")


def _build_engine(database_url: str):
    try:
        return create_engine(
            database_url,
            connect_args={"check_same_thread": False} if database_url.startswith("sqlite") else {}
        )
    except ModuleNotFoundError:
        fallback_url = DEFAULT_SQLITE_URL
        print(f"[WARN] Falling back to SQLite database: {fallback_url}")
        return create_engine(fallback_url, connect_args={"check_same_thread": False})


# Create engine
engine = _build_engine(DATABASE_URL)

# Create session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    """Get database session (for dependency injection)"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Initialize database tables"""
    Base.metadata.create_all(bind=engine)
    print("Database tables created successfully!")


if __name__ == "__main__":
    init_db()
