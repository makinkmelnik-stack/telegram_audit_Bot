"""
Pydantic schemas for the admin REST API.
Separate from ORM models to keep the API contract stable.
"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


# ── Auth ──────────────────────────────────────────────────────────────────────

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ── Pagination envelope ───────────────────────────────────────────────────────

class PaginatedResponse(BaseModel):
    total: int
    page: int
    per_page: int
    total_pages: int


# ── Users ─────────────────────────────────────────────────────────────────────

class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    telegram_id: int
    username: str | None
    first_name: str | None
    language_code: str
    role: str
    is_banned: bool
    created_at: datetime


class UserListOut(PaginatedResponse):
    items: list[UserOut]


class UserUpdateIn(BaseModel):
    role: str | None = None
    is_banned: bool | None = None


# ── Stores ────────────────────────────────────────────────────────────────────

class StoreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    name: str
    url: str
    sitemap_url: str | None
    audit_schedule: str
    products_count: int
    is_active: bool
    created_at: datetime


class StoreListOut(PaginatedResponse):
    items: list[StoreOut]


# ── Audits ────────────────────────────────────────────────────────────────────

class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_id: int
    user_id: int
    status: str
    products_total: int | None
    products_with_issues: int | None
    issues_count: int | None
    health_pct: float
    started_at: datetime | None
    finished_at: datetime | None
    error_message: str | None
    created_at: datetime


class AuditListOut(PaginatedResponse):
    items: list[AuditOut]


# ── Subscriptions ─────────────────────────────────────────────────────────────

class SubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    plan: str
    amount: float | None
    currency: str | None
    provider: str
    provider_payment_id: str | None
    status: str
    period_start: datetime | None
    period_end: datetime | None
    created_at: datetime


class SubscriptionListOut(PaginatedResponse):
    items: list[SubscriptionOut]


# ── Dashboard stats ───────────────────────────────────────────────────────────

class StatsOut(BaseModel):
    total_users: int
    new_users_today: int
    total_stores: int
    active_stores: int
    total_audits: int
    audits_today: int
    active_subscriptions: int
    total_revenue_rub: float
