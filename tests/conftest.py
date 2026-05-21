"""
Shared pytest fixtures.

Unit tests don't need a database at all.
Integration tests use a real PostgreSQL database pointed at by
TEST_DATABASE_URL (defaults to the dev database with a separate schema).
"""
from __future__ import annotations

import os

# ── Provide minimal env vars so modules can be imported without a real .env ──
# These must be set BEFORE any src.* imports so that pydantic-settings
# validation succeeds at module-level (Settings reads env at import time).
os.environ.setdefault("BOT_TOKEN", "0000000000:test_token_for_pytest_only")
os.environ.setdefault("SECRET_KEY", "test_secret_key_for_pytest_only_32c")
os.environ.setdefault("ADMIN_USERNAME", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "admin")

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.db.base import Base

# ── Database URL for integration tests ───────────────────────────────────────

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://shopauditbot:shopauditbot_dev@localhost:5432/shopauditbot_test",
)


# ── Session-scoped test engine (integration tests) ────────────────────────────

@pytest_asyncio.fixture(scope="session")
async def test_engine():
    """Create all tables in the test database once per session."""
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine) -> AsyncSession:
    """
    Return a transactional session that is rolled back after each test.
    This keeps tests isolated without requiring truncate/create cycles.
    """
    SessionLocal = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with SessionLocal() as session:
        yield session
        await session.rollback()


# ── FastAPI test client (integration tests) ───────────────────────────────────

@pytest_asyncio.fixture
async def api_client(db_session: AsyncSession) -> AsyncClient:
    """
    httpx AsyncClient pointed at the FastAPI app.
    The database session dependency is overridden with the test session.
    """
    from src.api.deps import _get_session
    from src.api.main import app

    async def _override_session():
        yield db_session

    app.dependency_overrides[_get_session] = _override_session
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client
    app.dependency_overrides.clear()


# ── Admin JWT helper ──────────────────────────────────────────────────────────

@pytest.fixture
def admin_token() -> str:
    from src.core.config import settings
    from src.core.security import create_access_token
    return create_access_token(subject=settings.admin_username)


@pytest.fixture
def auth_headers(admin_token: str) -> dict:
    return {"Authorization": f"Bearer {admin_token}"}
