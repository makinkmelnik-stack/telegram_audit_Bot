"""
FastAPI dependency providers.

Usage in route handlers:
    async def my_route(session: SessionDep, admin: AdminDep) -> ...:
"""
from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.security import decode_access_token
from src.db.session import AsyncSessionFactory

_oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


# ── Database session ──────────────────────────────────────────────────────────

async def _get_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionFactory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


SessionDep = Annotated[AsyncSession, Depends(_get_session)]


# ── Admin authentication ──────────────────────────────────────────────────────

async def _get_current_admin(
    token: Annotated[str, Depends(_oauth2_scheme)],
) -> str:
    subject = decode_access_token(token)
    if subject is None or subject != settings.admin_username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return subject


AdminDep = Annotated[str, Depends(_get_current_admin)]
