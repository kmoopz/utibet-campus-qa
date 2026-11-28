"""Database engine and session ownership."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .config import PROJECT_ROOT, Settings
from .models import Base


def normalize_database_url(url: str) -> str:
    value = str(url or "").strip()
    if value.startswith("mysql://"):
        value = "mysql+pymysql://" + value[len("mysql://") :]
    if value.startswith("sqlite:///"):
        raw_path = value[len("sqlite:///") :]
        path = Path(raw_path)
        if not path.is_absolute():
            path = (PROJECT_ROOT / path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        value = "sqlite:///" + path.as_posix()
    return value


class Database:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.url = normalize_database_url(settings.database_url)
        connect_args = {}
        engine_kwargs: dict = {
            "echo": settings.db_echo,
            "future": True,
            "pool_pre_ping": True,
        }
        if self.url.startswith("sqlite"):
            connect_args["check_same_thread"] = False
        else:
            engine_kwargs["pool_recycle"] = 1800
            engine_kwargs["pool_size"] = 5
            engine_kwargs["max_overflow"] = 10
        self.engine: Engine = create_engine(
            self.url,
            connect_args=connect_args,
            **engine_kwargs,
        )
        if self.url.startswith("sqlite"):
            event.listen(self.engine, "connect", self._enable_sqlite_foreign_keys)
        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False, autoflush=False)

    @staticmethod
    def _enable_sqlite_foreign_keys(dbapi_connection, _record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    def create_all(self) -> None:
        Base.metadata.create_all(self.engine)

    def migrate_schema(self) -> None:
        """Additive, idempotent columns for existing databases.

        ``create_all`` creates new tables but never alters an existing one, so
        the Docker volume from the previous course build needs these explicit
        additions before the campus agent writes temperature/answer state.
        """
        inspector = inspect(self.engine)
        tables = set(inspector.get_table_names())
        statements: list[str] = []
        if "chat_messages" in tables:
            columns = {column["name"] for column in inspector.get_columns("chat_messages")}
            if "temperature" not in columns:
                statements.append("ALTER TABLE chat_messages ADD COLUMN temperature FLOAT NULL")
            if "answer_state" not in columns:
                statements.append("ALTER TABLE chat_messages ADD COLUMN answer_state VARCHAR(32) NULL")
        if "knowledge_chunks" in tables:
            columns = {column["name"] for column in inspector.get_columns("knowledge_chunks")}
            if "extra" not in columns:
                statements.append("ALTER TABLE knowledge_chunks ADD COLUMN extra JSON NULL")
        with self.engine.begin() as connection:
            for statement in statements:
                connection.execute(text(statement))

    @contextmanager
    def session(self) -> Iterator[Session]:
        session = self.session_factory()
        try:
            yield session
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def ping(self) -> bool:
        from sqlalchemy import text

        with self.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True

    def dispose(self) -> None:
        self.engine.dispose()
