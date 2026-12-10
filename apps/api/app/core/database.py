"""Database engine, session lifecycle, and PostgreSQL RLS tenant context helpers."""

from contextlib import contextmanager
from typing import Generator, Optional

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from app.core.config import get_settings

Base = declarative_base()

_engine = None
_SessionLocal = None


def get_engine(database_url: Optional[str] = None):
    """Create or return the SQLAlchemy engine."""
    global _engine
    url = database_url or get_settings().DATABASE_URL
    if _engine is None or database_url is not None:
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        engine = create_engine(url, pool_pre_ping=True, connect_args=connect_args)
        if url.startswith("sqlite"):
            @event.listens_for(engine, "connect")
            def _enable_sqlite_fks(dbapi_connection, _connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()
        if database_url is None:
            _engine = engine
        return engine
    return _engine


def get_session_factory(database_url: Optional[str] = None):
    """Return a configured sessionmaker."""
    global _SessionLocal
    if database_url is not None:
        return sessionmaker(autocommit=False, autoflush=False, bind=get_engine(database_url))
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=get_engine())
    return _SessionLocal


def set_tenant_context(db: Session, tenant_id: str) -> None:
    """Apply PostgreSQL RLS session variable for the active transaction."""
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.current_tenant_id', :tid, true)"), {"tid": tenant_id})


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency providing a database session."""
    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def tenant_session(tenant_id: str) -> Generator[Session, None, None]:
    """Context manager opening a tenant-scoped session with RLS variable set."""
    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        set_tenant_context(db, tenant_id)
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
