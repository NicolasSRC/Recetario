"""Motor y sesiones de base de datos."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.models import Base


def _ensure_sqlite_directory(database_url: str) -> None:
    url = make_url(database_url)
    if url.database and url.database != ":memory:":
        Path(url.database).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)


def create_db_engine(database_url: str) -> Engine:
    if database_url.startswith("sqlite"):
        _ensure_sqlite_directory(database_url)
        options: dict[str, object] = {"connect_args": {"check_same_thread": False}}
        if ":memory:" in database_url or database_url.rstrip("/") == "sqlite:":
            options["poolclass"] = StaticPool
        return create_engine(database_url, **options)
    return create_engine(database_url)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def init_db(engine: Engine) -> None:
    """Crea las tablas y aplica las columnas nuevas que falten.

    El proyecto no usa Alembic todavía: `create_all` no añade columnas a una
    tabla existente, así que las migraciones aditivas se hacen aquí.
    """
    Base.metadata.create_all(engine)
    _add_missing_recipe_media_columns(engine)


def _add_missing_recipe_media_columns(engine: Engine) -> None:
    inspector = inspect(engine)
    if "recipes" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("recipes")}
    missing = [
        ("image_url", "VARCHAR(1000)"),
        ("video_url", "VARCHAR(1000)"),
    ]
    statements = [
        f"ALTER TABLE recipes ADD COLUMN {name} {kind}"
        for name, kind in missing
        if name not in existing
    ]
    if not statements:
        return

    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))


@contextmanager
def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
