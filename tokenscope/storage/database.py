"""Database connection and session management."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from tokenscope.storage.models import Base


class DatabaseManager:
    """Manages SQLite database connections."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        # Create engine with WAL mode for better concurrency
        self.engine = create_engine(
            f"sqlite:///{db_path}",
            connect_args={"check_same_thread": False},
            pool_pre_ping=True,
        )

        # Enable WAL mode
        @event.listens_for(Engine, "connect")
        def set_sqlite_pragma(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA cache_size=10000")
            cursor.close()

        self.SessionFactory = sessionmaker(bind=self.engine, expire_on_commit=False)

    def create_tables(self) -> None:
        """Create all tables."""
        Base.metadata.create_all(self.engine)

    def drop_tables(self) -> None:
        """Drop all tables."""
        Base.metadata.drop_all(self.engine)

    @contextmanager
    def session(self) -> Generator[Session, None, None]:
        """Provide a transactional scope."""
        session = self.SessionFactory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get_session(self) -> Session:
        """Get a new session (caller must close)."""
        return self.SessionFactory()

    def close(self) -> None:
        """Close all connections."""
        self.engine.dispose()


# Global database manager instance (for CLI use)
_db_manager: Optional[DatabaseManager] = None


def get_database_manager(db_path: Optional[Path] = None) -> DatabaseManager:
    """Get or create the global database manager (CLI uses this)."""
    global _db_manager
    if _db_manager is None:
        if db_path is None:
            from tokenscope.config.manager import get_config
            config = get_config()
            db_path = Path(config.config.storage.path)
        _db_manager = DatabaseManager(db_path)
    elif db_path is not None and _db_manager.db_path != db_path:
        # Path changed, create new manager
        _db_manager.close()
        _db_manager = DatabaseManager(db_path)
    return _db_manager


def create_database_manager(db_path: Path) -> DatabaseManager:
    """Create a new database manager (for testing/isolation)."""
    return DatabaseManager(db_path)


def init_database(db_path: Optional[Path] = None) -> DatabaseManager:
    """Initialize database and create tables."""
    manager = get_database_manager(db_path)
    manager.create_tables()
    return manager


def reset_database_manager() -> None:
    """Reset global database manager (for testing)."""
    global _db_manager
    if _db_manager is not None:
        _db_manager.close()
        _db_manager = None