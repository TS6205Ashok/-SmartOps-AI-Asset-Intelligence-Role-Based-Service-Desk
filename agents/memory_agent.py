"""
Memory Agent — SQLAlchemy-backed session persistence.
Stores conversations, upload summaries, and prior recommendations
for cross-session context retrieval. Works with SQLite or MySQL.
"""

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import Column, Integer, String, Text, DateTime, create_engine, select
from sqlalchemy.orm import sessionmaker, declarative_base
from utils.config import settings
from utils.logger import get_logger

logger = get_logger(__name__)

def _build_engine():
    """Create a database engine, falling back to SQLite when needed."""
    db_url = settings.DATABASE_URL
    connect_args = {"check_same_thread": False} if "sqlite" in db_url else {}

    try:
        return create_engine(db_url, connect_args=connect_args, echo=False), db_url
    except Exception as exc:
        if "mysql" in db_url.lower():
            fallback_path = Path(__file__).resolve().parent.parent / "database" / "assets.db"
            fallback_url = f"sqlite:///{fallback_path}"
            logger.warning(
                "Primary database unavailable (%s). Falling back to SQLite at %s.",
                exc,
                fallback_url,
            )
            return create_engine(
                fallback_url,
                connect_args={"check_same_thread": False},
                echo=False,
            ), fallback_url
        raise


engine, DATABASE_URL = _build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# ── ORM Models for Memory ──────────────────────────────────────────────────────

class MemorySession(Base):
    __tablename__ = "memory_sessions"
    
    session_id = Column(String(50), primary_key=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    upload_filename = Column(String(255))
    upload_summary = Column(Text)
    row_count = Column(Integer, default=0)
    asset_categories = Column(Text)  # JSON string


class ChatMessage(Base):
    __tablename__ = "memory_chat_history"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(50), nullable=False, index=True)
    role = Column(String(20), nullable=False)  # user or assistant
    content = Column(Text)
    timestamp = Column(DateTime, default=datetime.utcnow)


class StoredRecommendation(Base):
    __tablename__ = "memory_recommendations"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(50), nullable=False, index=True)
    asset_id = Column(String(100))
    recommendation = Column(Text)
    risk_level = Column(String(50))
    created_at = Column(DateTime, default=datetime.utcnow)


class PipelineRun(Base):
    __tablename__ = "memory_pipeline_runs"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(50), nullable=False, index=True)
    status = Column(String(50))
    started_at = Column(DateTime)
    finished_at = Column(DateTime)
    errors = Column(Text)  # JSON string


class MemoryAgent:
    """
    Manages persistent session memory using SQLAlchemy.
    Supports both SQLite and MySQL via DATABASE_URL configuration.
    Provides CRUD for sessions, chat history, and recommendations.
    """

    def __init__(self):
        self._init_db()

    # ── Schema Init ───────────────────────────────────────────────────────────

    def _init_db(self) -> None:
        """Create tables if they don't exist."""
        Base.metadata.create_all(bind=engine)
        logger.info(f"MemoryAgent initialized with DATABASE_URL: {DATABASE_URL}")

    def _session(self):
        """Get a database session."""
        return SessionLocal()

    # ── Session Management ────────────────────────────────────────────────────

    def create_session(
        self,
        upload_filename: str = "",
        upload_summary: str = "",
        row_count: int = 0,
        categories: List[str] = None,
    ) -> str:
        """Create a new session and return its ID."""
        session_id = str(uuid.uuid4())[:8].upper()
        now = datetime.utcnow().isoformat()

        db = self._session()
        try:
            mem_session = MemorySession(
                session_id=session_id,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
                upload_filename=upload_filename,
                upload_summary=upload_summary,
                row_count=row_count,
                asset_categories=json.dumps(categories or []),
            )
            db.add(mem_session)
            db.commit()
            logger.info(f"Created session {session_id}")
            return session_id
        finally:
            db.close()

    def get_session(self, session_id: str) -> Optional[Dict]:
        """Retrieve session metadata by ID."""
        db = self._session()
        try:
            mem_session = db.query(MemorySession).filter_by(session_id=session_id).first()
            if not mem_session:
                return None
            result = {
                "session_id": mem_session.session_id,
                "created_at": mem_session.created_at.isoformat() if mem_session.created_at else "",
                "updated_at": mem_session.updated_at.isoformat() if mem_session.updated_at else "",
                "upload_filename": mem_session.upload_filename,
                "upload_summary": mem_session.upload_summary,
                "row_count": mem_session.row_count,
                "asset_categories": json.loads(mem_session.asset_categories or "[]"),
            }
            return result
        finally:
            db.close()

    def list_sessions(self, limit: int = 20) -> List[Dict]:
        """Return recent sessions sorted by updated_at desc."""
        db = self._session()
        try:
            sessions = db.query(MemorySession).order_by(MemorySession.updated_at.desc()).limit(limit).all()
            return [
                {
                    "session_id": s.session_id,
                    "created_at": s.created_at.isoformat() if s.created_at else "",
                    "upload_filename": s.upload_filename,
                    "row_count": s.row_count,
                }
                for s in sessions
            ]
        finally:
            db.close()

    def update_session(self, session_id: str, **kwargs) -> None:
        """Update arbitrary session fields."""
        db = self._session()
        try:
            mem_session = db.query(MemorySession).filter_by(session_id=session_id).first()
            if mem_session:
                for key, val in kwargs.items():
                    if key in ["upload_filename", "upload_summary", "row_count", "asset_categories"]:
                        setattr(mem_session, key, val)
                mem_session.updated_at = datetime.utcnow()
                db.commit()
        finally:
            db.close()

    # ── Chat History ──────────────────────────────────────────────────────────

    def add_chat_message(self, session_id: str, role: str, content: str) -> None:
        """Persist a chat message (role: 'user' or 'assistant')."""
        db = self._session()
        try:
            msg = ChatMessage(
                session_id=session_id,
                role=role,
                content=content,
                timestamp=datetime.utcnow(),
            )
            db.add(msg)
            db.commit()
        finally:
            db.close()

    def get_chat_history(self, session_id: str, limit: int = 50) -> List[Dict]:
        """Return recent chat messages for a session."""
        db = self._session()
        try:
            messages = db.query(ChatMessage).filter_by(session_id=session_id).order_by(ChatMessage.id.desc()).limit(limit).all()
            return [
                {
                    "role": m.role,
                    "content": m.content,
                    "timestamp": m.timestamp.isoformat() if m.timestamp else "",
                }
                for m in reversed(messages)
            ]
        finally:
            db.close()

    def clear_chat_history(self, session_id: str) -> None:
        """Delete all chat messages for a session."""
        db = self._session()
        try:
            db.query(ChatMessage).filter_by(session_id=session_id).delete()
            db.commit()
        finally:
            db.close()

    # ── Recommendations ───────────────────────────────────────────────────────

    def save_recommendations(self, session_id: str, recommendations: List[Dict]) -> None:
        """Persist LLM-generated recommendations."""
        db = self._session()
        try:
            for rec in recommendations:
                rec_obj = StoredRecommendation(
                    session_id=session_id,
                    asset_id=rec.get("asset_id", ""),
                    recommendation=rec.get("recommendation", ""),
                    risk_level=rec.get("risk_level", ""),
                    created_at=datetime.utcnow(),
                )
                db.add(rec_obj)
            db.commit()
        finally:
            db.close()

    def get_recommendations(self, session_id: str) -> List[Dict]:
        """Retrieve recommendations for a session."""
        db = self._session()
        try:
            recs = db.query(StoredRecommendation).filter_by(session_id=session_id).order_by(StoredRecommendation.id.desc()).all()
            return [
                {
                    "asset_id": r.asset_id,
                    "recommendation": r.recommendation,
                    "risk_level": r.risk_level,
                    "created_at": r.created_at.isoformat() if r.created_at else "",
                }
                for r in recs
            ]
        finally:
            db.close()

    # ── Pipeline Runs ─────────────────────────────────────────────────────────

    def log_pipeline_run(self, session_id: str, status: str, errors: List[str] = None) -> None:
        """Log a full pipeline run entry."""
        db = self._session()
        try:
            run = PipelineRun(
                session_id=session_id,
                status=status,
                started_at=datetime.utcnow(),
                finished_at=datetime.utcnow(),
                errors=json.dumps(errors or []),
            )
            db.add(run)
            db.commit()
        finally:
            db.close()


# ── LangGraph node function ───────────────────────────────────────────────────

def memory_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """LangGraph node: Save pipeline results to memory."""
    agent = MemoryAgent()
    session_id = state.get("session_id", "")

    if not session_id:
        df = state.get("cleaned_df")
        session_id = agent.create_session(
            upload_filename=state.get("filename", ""),
            upload_summary=state.get("llm_fleet_summary", ""),
            row_count=len(df) if df is not None else 0,
        )

    recommendations = state.get("recommendations", [])
    if recommendations:
        agent.save_recommendations(session_id, recommendations)

    agent.log_pipeline_run(
        session_id=session_id,
        status=state.get("status", "complete"),
        errors=state.get("errors", []),
    )

    return {
        **state,
        "session_id": session_id,
        "memory_agent": agent,
        "status": "memory_saved",
    }
