"""Pytest fixtures for isolated Phase 1 backend tests."""

import asyncio
import os
import httpx
import pytest

os.environ["DATABASE_URL"] = "sqlite:///./test_phase1.db"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-key-at-least-32-chars-long"
os.environ["CREDENTIALS_ENCRYPTION_KEY"] = "test-credentials-key-at-least-32-chars"

from app.core.config import get_settings
from app.core.database import Base, get_engine, get_session_factory
from app.agents.registry import sync_agent_registry_to_db
from app.main import create_app


class ASGISyncClient:
    """Synchronous test client using httpx.ASGITransport (compatible with httpx 0.28 + Starlette 0.36)."""

    def __init__(self, app):
        self._app = app
        self._transport = httpx.ASGITransport(app=app)

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        async def _call():
            async with httpx.AsyncClient(
                transport=self._transport,
                base_url="http://testserver",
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
    engine = get_engine("sqlite:///./test_phase1.db")
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    SessionLocal = get_session_factory("sqlite:///./test_phase1.db")
    db = SessionLocal()
    try:
        sync_agent_registry_to_db(db)
    finally:
        db.close()

    app = create_app()
    yield ASGISyncClient(app)

    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    if os.path.exists("./test_phase1.db"):
        os.remove("./test_phase1.db")
