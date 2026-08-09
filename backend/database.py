# backend/database.py

import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()

# Defaults to a local SQLite file for zero-setup dev. Point DATABASE_URL at
# Postgres (e.g. via the provided docker-compose.yml, or a managed instance
# in production) - no code changes needed, SQLAlchemy handles both dialects.
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./research.db")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
