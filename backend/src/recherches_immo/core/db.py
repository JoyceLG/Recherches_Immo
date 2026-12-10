"""Moteur SQLAlchemy et sessions."""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from recherches_immo.core.config import get_settings


class Base(DeclarativeBase):
    pass


@lru_cache
def get_engine() -> Engine:
    # Petit pool : le NAS n'a que 2 Go de RAM et PostgreSQL est limité à 20 connexions.
    return create_engine(
        get_settings().database_url,
        pool_size=3,
        max_overflow=2,
        pool_pre_ping=True,
    )


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


@contextmanager
def session_scope() -> Iterator[Session]:
    """Session transactionnelle pour le worker et la CLI."""
    session = get_sessionmaker()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db() -> Iterator[Session]:
    """Dépendance FastAPI."""
    session = get_sessionmaker()()
    try:
        yield session
    finally:
        session.close()
