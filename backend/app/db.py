"""Database sessions.

Every transaction announces who it is for (app.user_id) or that it is trusted system work
(app.system). PostgreSQL row-level security policies read those values, so a query that forgets
its user filter returns nothing instead of another person's data.
"""
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

engine = create_engine(get_settings().database_url, pool_pre_ping=True, pool_size=10, max_overflow=20)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


@event.listens_for(Session, "after_begin")
def _announce(session: Session, _transaction, connection) -> None:
    connection.execute(
        text("SELECT set_config('app.user_id', :u, true), set_config('app.system', :s, true)"),
        {"u": str(session.info.get("user_id") or ""), "s": "on" if session.info.get("system") else "off"},
    )


@contextmanager
def system_session() -> Iterator[Session]:
    with SessionLocal(info={"system": True}) as s:
        yield s


@contextmanager
def user_session(user_id: uuid.UUID) -> Iterator[Session]:
    with SessionLocal(info={"user_id": user_id}) as s:
        yield s
