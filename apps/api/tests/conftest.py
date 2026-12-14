"""Pytest fixtures for isolated Phase 1 backend tests."""

import asyncio
import os
import httpx
import pytest

os.environ["APP_ENV"] = "test"
os.environ["AUTH_PROVIDER"] = "local_jwt"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase1.db"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-key-at-least-32-chars-long"
os.environ["CREDENTIALS_ENCRYPTION_KEY"] = "test-credentials-key-at-least-32-chars"

from app.core.config import get_settings
from app.core.database import Base, get_engine, get_session_factory, reset_db_globals
from app.core.rate_limit import auth_rate_limiter, workflow_rate_limiter
from app.core.security import token_revocation_store
from app.agents.registry import sync_agent_registry_to_db
from app.main import create_app


class ASGISyncClient:
    """Synchronous ASGI test client using httpx.ASGITransport."""

    def __init__(self, app):
        self._app = app
        self._transport = httpx.ASGITransport(app=app)

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        req_cookies = kwargs.pop("cookies", None)

        async def _call():
            async with httpx.AsyncClient(
                transport=self._transport,
                base_url="http://testserver",
                cookies=req_cookies,
            ) as ac:
                return await ac.request(method, url, **kwargs)

        return asyncio.run(_call())

    def get(self, url: str, **kwargs) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    def put(self, url: str, **kwargs) -> httpx.Response:
        return self.request("PUT", url, **kwargs)

    def patch(self, url: str, **kwargs) -> httpx.Response:
        return self.request("PATCH", url, **kwargs)

    def delete(self, url: str, **kwargs) -> httpx.Response:
        return self.request("DELETE", url, **kwargs)


@pytest.fixture(scope="function")
def client():
    get_settings.cache_clear()
    auth_rate_limiter.reset()
    workflow_rate_limiter.reset()
    token_revocation_store.reset()
    reset_db_globals()
    engine = get_engine()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        sync_agent_registry_to_db(db)
    finally:
        db.close()

    app = create_app()
    yield ASGISyncClient(app)

    Base.metadata.drop_all(bind=engine)
    reset_db_globals()
    if os.path.exists("./test_phase1.db"):
        os.remove("./test_phase1.db")
