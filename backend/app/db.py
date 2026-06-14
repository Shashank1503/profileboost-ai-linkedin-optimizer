"""SQLite engine + session management."""

from __future__ import annotations

from sqlmodel import Session, SQLModel, create_engine

from app.config import get_settings

_engine = None


def _make_engine():
    settings = get_settings()
    settings.ensure_dirs()
    url = f"sqlite:///{settings.db_path}"
    return create_engine(url, connect_args={"check_same_thread": False})


def get_engine():
    global _engine
    if _engine is None:
        _engine = _make_engine()
    return _engine


def reset_engine() -> None:
    """Drop the cached engine (used by tests switching data dirs)."""
    global _engine
    if _engine is not None:
        _engine.dispose()
    _engine = None


def init_db() -> None:
    # Ensure all tables are registered on SQLModel.metadata before create_all.
    import app.models  # noqa: F401

    SQLModel.metadata.create_all(get_engine())


def get_session() -> Session:
    return Session(get_engine())
