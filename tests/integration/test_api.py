"""
Integration tests for the FastAPI admin REST API.

Requires a live PostgreSQL test database (TEST_DATABASE_URL env var).
Each test runs inside a rolled-back transaction so the DB is clean per test.

Run with:
    pytest tests/integration/test_api.py -v
"""
from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models.store import Store
from src.db.models.user import User

pytestmark = pytest.mark.asyncio


# ── Auth ──────────────────────────────────────────────────────────────────────

async def test_login_success(api_client: AsyncClient):
    from src.core.config import settings

    resp = await api_client.post(
        "/api/auth/login",
        data={"username": settings.admin_username, "password": settings.admin_password},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"


async def test_login_wrong_password(api_client: AsyncClient):
    resp = await api_client.post(
        "/api/auth/login",
        data={"username": "admin", "password": "wrong_password"},
    )
    assert resp.status_code == 401


async def test_login_wrong_username(api_client: AsyncClient):
    resp = await api_client.post(
        "/api/auth/login",
        data={"username": "nobody", "password": "pass"},
    )
    assert resp.status_code == 401


# ── Auth guard ────────────────────────────────────────────────────────────────

async def test_stats_requires_auth(api_client: AsyncClient):
    resp = await api_client.get("/api/admin/stats")
    assert resp.status_code == 401


async def test_users_requires_auth(api_client: AsyncClient):
    resp = await api_client.get("/api/admin/users")
    assert resp.status_code == 401


# ── Stats ─────────────────────────────────────────────────────────────────────

async def test_stats_returns_all_fields(api_client: AsyncClient, auth_headers: dict):
    resp = await api_client.get("/api/admin/stats", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    for key in (
        "total_users",
        "new_users_today",
        "total_stores",
        "active_stores",
        "total_audits",
        "audits_today",
        "active_subscriptions",
        "total_revenue_rub",
    ):
        assert key in body, f"Missing key: {key}"


async def test_stats_empty_db(api_client: AsyncClient, auth_headers: dict):
    resp = await api_client.get("/api/admin/stats", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    # Fresh test DB — all counts should be 0
    assert body["total_users"] >= 0
    assert body["total_revenue_rub"] >= 0.0


# ── Users ─────────────────────────────────────────────────────────────────────

async def _create_user(session: AsyncSession, **kwargs) -> User:
    defaults = dict(
        telegram_id=100_000_000,
        username="testuser",
        first_name="Test",
        role="free",
        is_banned=False,
    )
    defaults.update(kwargs)
    user = User(**defaults)
    session.add(user)
    await session.flush()
    return user


async def test_list_users_empty(api_client: AsyncClient, auth_headers: dict):
    resp = await api_client.get("/api/admin/users", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert "items" in body
    assert "total" in body
    assert isinstance(body["items"], list)


async def test_list_users_pagination_keys(api_client: AsyncClient, auth_headers: dict):
    resp = await api_client.get("/api/admin/users?page=1&per_page=5", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["page"] == 1
    assert body["per_page"] == 5
    assert body["total_pages"] >= 1


async def test_get_user_not_found(api_client: AsyncClient, auth_headers: dict):
    resp = await api_client.get("/api/admin/users/999999", headers=auth_headers)
    assert resp.status_code == 404


async def test_create_and_get_user(
    api_client: AsyncClient, auth_headers: dict, db_session: AsyncSession
):
    user = await _create_user(db_session, telegram_id=555_001)
    resp = await api_client.get(f"/api/admin/users/{user.id}", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == user.id
    assert body["telegram_id"] == 555_001


async def test_update_user_role(
    api_client: AsyncClient, auth_headers: dict, db_session: AsyncSession
):
    user = await _create_user(db_session, telegram_id=555_002, role="free")
    resp = await api_client.patch(
        f"/api/admin/users/{user.id}",
        json={"role": "pro"},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["role"] == "pro"


async def test_update_user_ban(
    api_client: AsyncClient, auth_headers: dict, db_session: AsyncSession
):
    user = await _create_user(db_session, telegram_id=555_003, is_banned=False)
    resp = await api_client.patch(
        f"/api/admin/users/{user.id}",
        json={"is_banned": True},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["is_banned"] is True


async def test_update_user_invalid_role(
    api_client: AsyncClient, auth_headers: dict, db_session: AsyncSession
):
    user = await _create_user(db_session, telegram_id=555_004)
    resp = await api_client.patch(
        f"/api/admin/users/{user.id}",
        json={"role": "superadmin"},
        headers=auth_headers,
    )
    assert resp.status_code == 422


async def test_list_users_search(
    api_client: AsyncClient, auth_headers: dict, db_session: AsyncSession
):
    await _create_user(db_session, telegram_id=555_010, username="alice_smith")
    await _create_user(db_session, telegram_id=555_011, username="bob_jones")

    resp = await api_client.get(
        "/api/admin/users?search=alice", headers=auth_headers
    )
    assert resp.status_code == 200
    body = resp.json()
    usernames = [u["username"] for u in body["items"]]
    assert "alice_smith" in usernames
    assert "bob_jones" not in usernames


async def test_list_users_filter_role(
    api_client: AsyncClient, auth_headers: dict, db_session: AsyncSession
):
    await _create_user(db_session, telegram_id=555_020, role="free")
    await _create_user(db_session, telegram_id=555_021, role="pro")

    resp = await api_client.get("/api/admin/users?role=pro", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    roles = [u["role"] for u in body["items"]]
    assert all(r == "pro" for r in roles)


# ── Stores ────────────────────────────────────────────────────────────────────

async def _create_store(session: AsyncSession, user_id: int, **kwargs) -> Store:
    defaults = dict(
        user_id=user_id,
        name="Test Store",
        url="https://example.com",
        is_active=True,
    )
    defaults.update(kwargs)
    store = Store(**defaults)
    session.add(store)
    await session.flush()
    return store


async def test_list_stores_empty(api_client: AsyncClient, auth_headers: dict):
    resp = await api_client.get("/api/admin/stores", headers=auth_headers)
    assert resp.status_code == 200
    assert "items" in resp.json()


async def test_get_store_not_found(api_client: AsyncClient, auth_headers: dict):
    resp = await api_client.get("/api/admin/stores/999999", headers=auth_headers)
    assert resp.status_code == 404


async def test_create_and_get_store(
    api_client: AsyncClient, auth_headers: dict, db_session: AsyncSession
):
    user = await _create_user(db_session, telegram_id=556_001)
    store = await _create_store(db_session, user_id=user.id, name="My Test Shop")

    resp = await api_client.get(f"/api/admin/stores/{store.id}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["name"] == "My Test Shop"


async def test_delete_store(
    api_client: AsyncClient, auth_headers: dict, db_session: AsyncSession
):
    user = await _create_user(db_session, telegram_id=556_002)
    store = await _create_store(db_session, user_id=user.id)

    resp = await api_client.delete(
        f"/api/admin/stores/{store.id}", headers=auth_headers
    )
    assert resp.status_code == 204

    # Verify it's gone
    resp2 = await api_client.get(f"/api/admin/stores/{store.id}", headers=auth_headers)
    assert resp2.status_code == 404


async def test_delete_store_not_found(api_client: AsyncClient, auth_headers: dict):
    resp = await api_client.delete("/api/admin/stores/999999", headers=auth_headers)
    assert resp.status_code == 404


# ── Audits ────────────────────────────────────────────────────────────────────

async def test_list_audits_empty(api_client: AsyncClient, auth_headers: dict):
    resp = await api_client.get("/api/admin/audits", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert "items" in body
    assert isinstance(body["items"], list)


async def test_get_audit_not_found(api_client: AsyncClient, auth_headers: dict):
    resp = await api_client.get("/api/admin/audits/999999", headers=auth_headers)
    assert resp.status_code == 404


# ── Subscriptions ─────────────────────────────────────────────────────────────

async def test_list_subscriptions_empty(api_client: AsyncClient, auth_headers: dict):
    resp = await api_client.get("/api/admin/subscriptions", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert "items" in body


async def test_list_subscriptions_pagination(api_client: AsyncClient, auth_headers: dict):
    resp = await api_client.get(
        "/api/admin/subscriptions?page=1&per_page=10", headers=auth_headers
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["page"] == 1
    assert body["per_page"] == 10
