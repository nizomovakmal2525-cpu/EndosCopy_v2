from __future__ import annotations

import os
from collections import defaultdict
from collections.abc import Generator

from sqlalchemy import create_engine, event, func, inspect, select
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


settings = get_settings()
is_sqlite = settings.database_url.startswith("sqlite")
connect_args: dict = {"check_same_thread": False} if is_sqlite else {}
engine_options: dict = {
    "pool_pre_ping": True,
    "connect_args": connect_args,
}
if not is_sqlite:
    statement_timeout_ms = max(1000, int(os.getenv("DB_STATEMENT_TIMEOUT_MS", "30000")))
    connect_args["options"] = f"-c statement_timeout={statement_timeout_ms}"
    engine_options.update(
        {
            "pool_size": max(1, int(os.getenv("DB_POOL_SIZE", "10"))),
            "max_overflow": max(0, int(os.getenv("DB_MAX_OVERFLOW", "10"))),
            "pool_timeout": max(1, int(os.getenv("DB_POOL_TIMEOUT_SECONDS", "10"))),
            "pool_recycle": max(60, int(os.getenv("DB_POOL_RECYCLE_SECONDS", "1800"))),
        }
    )

engine = create_engine(settings.database_url, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@event.listens_for(SessionLocal, "before_flush")
def allocate_sqlite_bigint_ids(session: Session, flush_context, instances) -> None:
    if session.get_bind().dialect.name != "sqlite":
        return
    next_ids: dict[tuple[type, str], int] = defaultdict(int)
    for obj in session.new:
        mapper = inspect(obj).mapper
        if len(mapper.primary_key) != 1:
            continue
        column = mapper.primary_key[0]
        if getattr(obj, column.key, None) is not None:
            continue
        key = (type(obj), column.key)
        if not next_ids[key]:
            maximum = session.scalar(select(func.max(column))) or 0
            next_ids[key] = maximum + 1
        setattr(obj, column.key, next_ids[key])
        next_ids[key] += 1


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
