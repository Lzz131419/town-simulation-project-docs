"""Database engine and sessions (SQLite WAL locally, PostgreSQL via TOWN_DATABASE_URL)."""

from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from .config import database_url

_engine = None
Session = sessionmaker(expire_on_commit=False)


def engine():
    global _engine
    if _engine is None:
        url = database_url()
        kwargs = {"pool_pre_ping": True}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False, "timeout": 15}
        _engine = create_engine(url, **kwargs)
        if url.startswith("sqlite"):
            @event.listens_for(_engine, "connect")
            def _pragmas(conn, _record):
                cur = conn.cursor()
                cur.execute("PRAGMA journal_mode=WAL")
                cur.execute("PRAGMA synchronous=NORMAL")
                cur.execute("PRAGMA foreign_keys=ON")
                cur.close()
        Session.configure(bind=_engine)
    return _engine


def reset_engine() -> None:
    """Tests switch databases between cases."""
    global _engine
    if _engine is not None:
        _engine.dispose()
    _engine = None
