"""Persistance SQLAlchemy (SQLite par défaut, compatible Postgres via DATABASE_URL).

Created By Sabir MGALLES
"""
import os
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Integer, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./ran_foresight.db")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class SimState(Base):
    __tablename__ = "sim_state"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    now_idx: Mapped[int] = mapped_column(Integer)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(128))
    role: Mapped[str] = mapped_column(String(16), default="operator")


class Alarm(Base):
    __tablename__ = "alarms"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    t_idx: Mapped[int] = mapped_column(Integer, index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cell_id: Mapped[str] = mapped_column(String(32), index=True)
    tech: Mapped[str] = mapped_column(String(4))
    kind: Mapped[str] = mapped_column(String(16))  # PREDICTION | PANNE
    probability: Mapped[float] = mapped_column(Float)
    message: Mapped[str] = mapped_column(String(200))
    acked: Mapped[bool] = mapped_column(Boolean, default=False)


def init_db():
    Base.metadata.create_all(engine)


def utcnow():
    return datetime.now(timezone.utc)
