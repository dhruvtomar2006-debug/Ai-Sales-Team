"""Database engine, session lifecycle, and PostgreSQL RLS tenant context helpers."""

from contextlib import contextmanager
from typing import Generator, Optional

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from app.core.config import get_settings

Base = declarative_base()

_engine = None
_SessionLocal = None
_rls_listener_registered = False


def _register_rls_listener() -> None:
    """Ensure every new PostgreSQL transaction on a tenant-bound session sets RLS tenant context."""
    global _rls_listener_registered
    if _rls_listener_registered:
        return

    @event.listens_for(Session, "after_begin")
    def _apply_tenant_on_begin(session: Session, _transaction, connection) -> None:
        tenant_id = session.info.get("tenant_id")
        login_user_id = session.info.get("login_user_id")
        if connection.dialect.name == "postgresql":
            if tenant_id:
                connection.execute(
                    text("SELECT set_config('app.current_tenant_id', :tid, true)"),
                    {"tid": tenant_id},
                )
            if login_user_id:
                connection.execute(
                    text("SELECT set_config('app.login_user_id', :uid, true)"),
                    {"uid": login_user_id},
                )

    _rls_listener_registered = True


def reset_db_globals() -> None:
    """Dispose cached engine/sessionmaker (used by isolated test fixtures)."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None


def get_engine(database_url: Optional[str] = None):
    """Create or return the SQLAlchemy engine."""
    global _engine
    _register_rls_listener()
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
    """Bind tenant_id to session so every PostgreSQL transaction enforces RLS."""
    db.info["tenant_id"] = tenant_id
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.current_tenant_id', :tid, true)"), {"tid": tenant_id})


def set_login_user_context(db: Session, user_id: str) -> None:
    """Bind verified user_id strictly for login membership lookup under PostgreSQL RLS."""
    db.info["login_user_id"] = user_id
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.login_user_id', :uid, true)"), {"uid": user_id})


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
