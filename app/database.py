from pathlib import Path

from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import PROJECT_ROOT, settings


class Base(DeclarativeBase):
    pass


def build_engine():
    url = make_url(settings.effective_database_url)
    options = {"pool_pre_ping": True}
    if url.get_backend_name() == "sqlite":
        options["connect_args"] = {"check_same_thread": False}
        if url.database in (None, "", ":memory:"):
            options["poolclass"] = StaticPool
        else:
            database_path = Path(url.database)
            if not database_path.is_absolute():
                database_path = (PROJECT_ROOT / database_path).resolve()
            database_path.parent.mkdir(parents=True, exist_ok=True)
            url = url.set(database=str(database_path))
    database_engine = create_engine(url, **options)

    if url.get_backend_name() == "sqlite":
        @event.listens_for(database_engine, "connect")
        def enable_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return database_engine


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def initialize_database() -> None:
    from app.models import AppMetadata

    Base.metadata.create_all(bind=engine)
    with SessionLocal.begin() as session:
        existing = session.scalar(
            select(AppMetadata).where(AppMetadata.key == "schema_version")
        )
        if existing is None:
            session.add(AppMetadata(key="schema_version", value="5"))
        elif existing.value in {"1", "2", "3", "4"}:
            existing.value = "5"
        elif existing.value != "5":
            raise RuntimeError("Unsupported database schema version; do not downgrade.")
