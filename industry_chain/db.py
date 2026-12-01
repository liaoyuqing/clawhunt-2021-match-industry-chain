"""Engine and session helpers shared by the CLI and the HTTP layer."""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .config import database_url


def make_engine(url: str | None = None, *, echo: bool = False) -> Engine:
    """Build an engine for PostgreSQL 16 in production or SQLite for offline runs."""
    target = url or database_url()
    kwargs: dict = {"echo": echo, "future": True, "pool_pre_ping": True}
    if target.startswith('sqlite'):
        kwargs['connect_args'] = {'check_same_thread': False}
    return create_engine(target, **kwargs)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)
