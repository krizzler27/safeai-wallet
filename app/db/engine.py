import os
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def get_database_url(db_path: str | None = None) -> str:
    """Build a SQLite SQLAlchemy URL from an explicit path or WALLET_DB_PATH."""
    path = db_path or os.getenv("WALLET_DB_PATH", "./wallet.db")
    return f"sqlite:///{path}"


def create_wallet_engine(database_url: str | None = None) -> Engine:
    """Create a SQLite engine configured with WAL mode, FULL sync, and immediate-tx support."""
    url = database_url or get_database_url()
    engine = create_engine(
        url,
        # timeout=15 sets SQLite's busy timeout in seconds.
        connect_args={"check_same_thread": False, "timeout": 15},
    )

    @event.listens_for(engine, "connect")
    def _configure_sqlite(dbapi_connection, _connection_record) -> None:
        # Disable pysqlite's implicit transactions so we control BEGIN / BEGIN IMMEDIATE explicitly.
        dbapi_connection.isolation_level = None
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        # Keep FULL synchronous mode for wallet durability on power loss.
        cursor.execute("PRAGMA synchronous=FULL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    @event.listens_for(engine, "begin")
    def _begin_transaction(conn) -> None:
        # execution_options(immediate=True) on write_engine passes the flag here.
        if conn.get_execution_options().get("immediate", False):
            conn.exec_driver_sql("PRAGMA query_only=OFF")
            conn.exec_driver_sql("BEGIN IMMEDIATE")
        else:
            conn.exec_driver_sql("PRAGMA query_only=ON")
            conn.exec_driver_sql("BEGIN")

    return engine


class Database:
    """Manages the SQLAlchemy engine and read/write session factories."""

    def __init__(self, database_url: str | None = None) -> None:
        self.engine = create_wallet_engine(database_url)
        # Lightweight view over the same engine/pool that tags connections with immediate=True.
        self.write_engine = self.engine.execution_options(immediate=True)
        self._read_session_factory = sessionmaker(
            bind=self.engine, autoflush=False, expire_on_commit=False
        )
        self._write_session_factory = sessionmaker(
            bind=self.write_engine, autoflush=False, expire_on_commit=False
        )

    def create_tables(self) -> None:
        """Create all tables if they do not exist."""
        Base.metadata.create_all(bind=self.write_engine)

    @contextmanager
    def read_session(self) -> Iterator[Session]:
        """Yield a read-only SQLAlchemy session (PRAGMA query_only=ON)."""
        with self._read_session_factory() as session:
            with session.begin():
                yield session

    @contextmanager
    def write_session(self) -> Iterator[Session]:
        """Yield a write SQLAlchemy session backed by BEGIN IMMEDIATE."""
        with self._write_session_factory() as session:
            with session.begin():
                yield session

    def dispose(self) -> None:
        """Dispose underlying engine connections."""
        self.engine.dispose()
