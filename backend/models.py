# backend/models.py

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from backend.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=_uuid)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    created_at = Column(DateTime, default=_now)

    sessions = relationship("ResearchSession", back_populates="user", cascade="all, delete-orphan")


class ResearchSession(Base):
    """One row per generated report. `thread_id` is the LangGraph
    checkpoint thread - reusing it across sessions is what gives the
    conversational memory feature (see graph.py's MemorySaver)."""

    __tablename__ = "research_sessions"

    id = Column(String, primary_key=True, default=_uuid)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    thread_id = Column(String, nullable=False, index=True)
    topic = Column(String, nullable=False)
    status = Column(String, default="running")  # running | completed | failed
    draft = Column(Text, default="")
    sources = Column(JSON, default=list)
    fact_check_notes = Column(Text, default="")
    critique_notes = Column(Text, default="")
    revision_number = Column(Integer, default=0)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_now)
    completed_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="sessions")
