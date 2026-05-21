"""
Admin REST API — protected CRUD + stats endpoints.

All routes require a valid admin JWT (Bearer token).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select

from src.api.deps import AdminDep, SessionDep
from src.api.schemas.admin import (
    AuditListOut,
    AuditOut,
    StatsOut,
    StoreListOut,
    StoreOut,
    SubscriptionListOut,
    SubscriptionOut,
    UserListOut,
    UserOut,
    UserUpdateIn,
)
from src.db.models.audit import Audit
from src.db.models.store import Store
from src.db.models.subscription import Subscription
from src.db.models.user import User

router = APIRouter(prefix="/api/admin", tags=["admin"])

_DEFAULT_PER_PAGE = 20
_MAX_PER_PAGE = 100


# ── Dashboard stats ───────────────────────────────────────────────────────────

@router.get("/stats", response_model=StatsOut)
async def get_stats(session: SessionDep, _admin: AdminDep) -> StatsOut:
    """Aggregated dashboard statistics."""
    today_start = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )

    total_users = await _scalar(session, select(func.count()).select_from(User))
    new_users_today = await _scalar(
        session,
        select(func.count()).select_from(User).where(User.created_at >= today_start),
    )
    total_stores = await _scalar(session, select(func.count()).select_from(Store))
    active_stores = await _scalar(
        session,
        select(func.count()).select_from(Store).where(Store.is_active.is_(True)),
    )
    total_audits = await _scalar(session, select(func.count()).select_from(Audit))
    audits_today = await _scalar(
        session,
        select(func.count())
        .select_from(Audit)
        .where(Audit.created_at >= today_start),
    )
    active_subs = await _scalar(
        session,
        select(func.count())
        .select_from(Subscription)
        .where(Subscription.status == "active"),
    )
    revenue_result = await session.execute(
        select(func.coalesce(func.sum(Subscription.amount), 0))
        .where(
            Subscription.status == "active",
            Subscription.currency == "RUB",
        )
    )
    total_revenue_rub = float(revenue_result.scalar_one() or 0)

    return StatsOut(
        total_users=total_users,
        new_users_today=new_users_today,
        total_stores=total_stores,
        active_stores=active_stores,
        total_audits=total_audits,
        audits_today=audits_today,
        active_subscriptions=active_subs,
        total_revenue_rub=total_revenue_rub,
    )


# ── Users ─────────────────────────────────────────────────────────────────────

@router.get("/users", response_model=UserListOut)
async def list_users(
    session: SessionDep,
    _admin: AdminDep,
    page: int = Query(1, ge=1),
    per_page: int = Query(_DEFAULT_PER_PAGE, ge=1, le=_MAX_PER_PAGE),
    search: str = Query("", description="Filter by username or first_name"),
    role: str | None = Query(None),
    is_banned: bool | None = Query(None),
) -> UserListOut:
    q = select(User).order_by(User.created_at.desc())

    if search:
        pattern = f"%{search}%"
        q = q.where(
            User.username.ilike(pattern) | User.first_name.ilike(pattern)
        )
    if role:
        q = q.where(User.role == role)
    if is_banned is not None:
        q = q.where(User.is_banned.is_(is_banned))

    total = await _scalar(session, select(func.count()).select_from(q.subquery()))
    items_result = await session.execute(
        q.limit(per_page).offset((page - 1) * per_page)
    )
    items = [UserOut.model_validate(u) for u in items_result.scalars().all()]

    return UserListOut(
        items=items,
        total=total,
        page=page,
        per_page=per_page,
        total_pages=max(1, -(-total // per_page)),
    )


@router.get("/users/{user_id}", response_model=UserOut)
async def get_user(user_id: int, session: SessionDep, _admin: AdminDep) -> UserOut:
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return UserOut.model_validate(user)


@router.patch("/users/{user_id}", response_model=UserOut)
async def update_user(
    user_id: int,
    body: UserUpdateIn,
    session: SessionDep,
    _admin: AdminDep,
) -> UserOut:
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    valid_roles = {"free", "pro", "agency", "admin"}
    if body.role is not None:
        if body.role not in valid_roles:
            raise HTTPException(status_code=422, detail=f"role must be one of {valid_roles}")
        user.role = body.role

    if body.is_banned is not None:
        user.is_banned = body.is_banned

    await session.flush()
    return UserOut.model_validate(user)


# ── Stores ────────────────────────────────────────────────────────────────────

@router.get("/stores", response_model=StoreListOut)
async def list_stores(
    session: SessionDep,
    _admin: AdminDep,
    page: int = Query(1, ge=1),
    per_page: int = Query(_DEFAULT_PER_PAGE, ge=1, le=_MAX_PER_PAGE),
    user_id: int | None = Query(None),
    is_active: bool | None = Query(None),
) -> StoreListOut:
    q = select(Store).order_by(Store.created_at.desc())

    if user_id is not None:
        q = q.where(Store.user_id == user_id)
    if is_active is not None:
        q = q.where(Store.is_active.is_(is_active))

    total = await _scalar(session, select(func.count()).select_from(q.subquery()))
    result = await session.execute(q.limit(per_page).offset((page - 1) * per_page))
    items = [StoreOut.model_validate(s) for s in result.scalars().all()]

    return StoreListOut(
        items=items,
        total=total,
        page=page,
        per_page=per_page,
        total_pages=max(1, -(-total // per_page)),
    )


@router.get("/stores/{store_id}", response_model=StoreOut)
async def get_store(store_id: int, session: SessionDep, _admin: AdminDep) -> StoreOut:
    store = await session.get(Store, store_id)
    if store is None:
        raise HTTPException(status_code=404, detail="Store not found")
    return StoreOut.model_validate(store)


@router.delete("/stores/{store_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_store(store_id: int, session: SessionDep, _admin: AdminDep) -> None:
    store = await session.get(Store, store_id)
    if store is None:
        raise HTTPException(status_code=404, detail="Store not found")
    await session.delete(store)


# ── Audits ────────────────────────────────────────────────────────────────────

@router.get("/audits", response_model=AuditListOut)
async def list_audits(
    session: SessionDep,
    _admin: AdminDep,
    page: int = Query(1, ge=1),
    per_page: int = Query(_DEFAULT_PER_PAGE, ge=1, le=_MAX_PER_PAGE),
    store_id: int | None = Query(None),
    user_id: int | None = Query(None),
    status_filter: str | None = Query(None, alias="status"),
) -> AuditListOut:
    q = select(Audit).order_by(Audit.created_at.desc())

    if store_id is not None:
        q = q.where(Audit.store_id == store_id)
    if user_id is not None:
        q = q.where(Audit.user_id == user_id)
    if status_filter:
        q = q.where(Audit.status == status_filter)

    total = await _scalar(session, select(func.count()).select_from(q.subquery()))
    result = await session.execute(q.limit(per_page).offset((page - 1) * per_page))
    items = [AuditOut.model_validate(a) for a in result.scalars().all()]

    return AuditListOut(
        items=items,
        total=total,
        page=page,
        per_page=per_page,
        total_pages=max(1, -(-total // per_page)),
    )


@router.get("/audits/{audit_id}", response_model=AuditOut)
async def get_audit(audit_id: int, session: SessionDep, _admin: AdminDep) -> AuditOut:
    audit = await session.get(Audit, audit_id)
    if audit is None:
        raise HTTPException(status_code=404, detail="Audit not found")
    return AuditOut.model_validate(audit)


# ── Subscriptions ─────────────────────────────────────────────────────────────

@router.get("/subscriptions", response_model=SubscriptionListOut)
async def list_subscriptions(
    session: SessionDep,
    _admin: AdminDep,
    page: int = Query(1, ge=1),
    per_page: int = Query(_DEFAULT_PER_PAGE, ge=1, le=_MAX_PER_PAGE),
    status_filter: str | None = Query(None, alias="status"),
    plan: str | None = Query(None),
) -> SubscriptionListOut:
    q = select(Subscription).order_by(Subscription.created_at.desc())

    if status_filter:
        q = q.where(Subscription.status == status_filter)
    if plan:
        q = q.where(Subscription.plan == plan)

    total = await _scalar(session, select(func.count()).select_from(q.subquery()))
    result = await session.execute(q.limit(per_page).offset((page - 1) * per_page))
    items = [SubscriptionOut.model_validate(s) for s in result.scalars().all()]

    return SubscriptionListOut(
        items=items,
        total=total,
        page=page,
        per_page=per_page,
        total_pages=max(1, -(-total // per_page)),
    )


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _scalar(session, stmt) -> int:
    result = await session.execute(stmt)
    return result.scalar_one() or 0
