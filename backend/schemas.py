# backend/schemas.py

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: str
    email: EmailStr

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ResearchRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=500)
    # Pass a previous response's thread_id to continue that conversation
    # with memory (e.g. "compare it with classical computing"). Omit to
    # start a fresh, unrelated topic.
    conversation_id: Optional[str] = None


class ResearchSessionOut(BaseModel):
    id: str
    thread_id: str
    topic: str
    status: str
    draft: str
    sources: list[dict]
    fact_check_notes: str
    critique_notes: str
    revision_number: int
    error: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ResearchSessionSummary(BaseModel):
    id: str
    thread_id: str
    topic: str
    status: str
    created_at: datetime

    class Config:
        from_attributes = True
