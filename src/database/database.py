"""Database connection and session management for SQLite."""

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker, Session

from .models import Base


@event.listens_for(Engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    """Enable foreign key constraints for SQLite."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


class DatabaseManager:
    """Manages SQLite database connection and session lifecycle."""
    
    def __init__(self, database_path: str = "airbnb_data.db"):
        """Initialize database manager.
        
        Parameters
        ----------
        database_path : str
            Path to the SQLite database file.
        """
        self.database_path = Path(database_path)
        self.engine = None
        self.SessionLocal = None
        self._initialize_database()
    
    def _initialize_database(self) -> None:
        """Initialize database engine and session factory."""
        # Create database URL
        database_url = f"sqlite:///{self.database_path}"
        
        # Create engine with SQLite-specific settings
        self.engine = create_engine(
            database_url,
            echo=False,  # Set to True for SQL debugging
            connect_args={
                "check_same_thread": False,  # Allow multiple threads
                "timeout": 30  # 30 second timeout for locks
            }
        )
        
        # Create session factory
        self.SessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine
        )
        
        # Create tables if they don't exist
        self.create_tables()
    
    def create_tables(self) -> None:
        """Create all tables in the database."""
        Base.metadata.create_all(bind=self.engine)
        print(f"Database initialized at: {self.database_path.absolute()}")
    
    def drop_all_tables(self) -> None:
        """Drop all tables in the database. Use with caution!"""
        Base.metadata.drop_all(bind=self.engine)
        print("All tables dropped from database")
    
    def get_session(self) -> Session:
        """Get a new database session.
        
        Returns
        -------
        Session
            SQLAlchemy session instance.
        """
        if self.SessionLocal is None:
            raise RuntimeError("Database not initialized")
        return self.SessionLocal()
    
    @contextmanager
    def session_scope(self) -> Generator[Session, None, None]:
        """Provide a transactional scope around database operations.
        
        Yields
        ------
        Session
            SQLAlchemy session with automatic commit/rollback.
        """
        session = self.get_session()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
    
    def get_database_info(self) -> dict:
        """Get information about the database.
        
        Returns
        -------
        dict
            Database information including file size, table count, etc.
        """
        info = {
            "database_path": str(self.database_path.absolute()),
            "exists": self.database_path.exists(),
            "size_bytes": 0,
            "tables": []
        }
        
        if self.database_path.exists():
            info["size_bytes"] = self.database_path.stat().st_size
        
        if self.engine:
            # Get table names
            info["tables"] = list(Base.metadata.tables.keys())
        
        return info
    
    def vacuum_database(self) -> None:
        """Optimize the database by running VACUUM command."""
        if self.engine:
            with self.engine.connect() as conn:
                conn.execute("VACUUM")
            print("Database vacuumed successfully")
    
    def close(self) -> None:
        """Close the database connection."""
        if self.engine:
            self.engine.dispose()
            self.engine = None
            self.SessionLocal = None
            print("Database connection closed")


# Global database manager instance
_db_manager: Optional[DatabaseManager] = None


def initialize_database(database_path: str = "airbnb_data.db") -> DatabaseManager:
    """Initialize the global database manager.
    
    Parameters
    ----------
    database_path : str
        Path to the SQLite database file.
        
    Returns
    -------
    DatabaseManager
        The initialized database manager.
    """
    global _db_manager
    _db_manager = DatabaseManager(database_path)
    return _db_manager


def get_database_manager() -> DatabaseManager:
    """Get the global database manager.
    
    Returns
    -------
    DatabaseManager
        The global database manager instance.
        
    Raises
    ------
    RuntimeError
        If database manager is not initialized.
    """
    if _db_manager is None:
        raise RuntimeError("Database manager not initialized. Call initialize_database() first.")
    return _db_manager


def get_session() -> Session:
    """Get a new database session from the global manager.
    
    Returns
    -------
    Session
        SQLAlchemy session instance.
    """
    return get_database_manager().get_session()


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """Provide a transactional scope around database operations.
    
    Yields
    ------
    Session
        SQLAlchemy session with automatic commit/rollback.
    """
    with get_database_manager().session_scope() as session:
        yield session