"""
Subscription service — DB operations for plan management.

Centralises the "activate plan" logic used by all three payment providers:
  YuKassa webhook, Stripe webhook, Telegram Stars successful_payment.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models.subscription import Subscription
from src.db.models.user import User

# Active subscription lasts 31 days (generous for monthly billing)
_SUBSCRIPTION_DAYS = 31


class SubscriptionService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── Activation ────────────────────────────────────────────────────────────

    async def activate_plan(
        self,
        *,
        user_telegram_id: int,
        plan: str,
        amount: float | None,
        currency: str | None,
        provider: str,
        provider_payment_id: str | None = None,
    ) -> User | None:
        """
        Core activation logic called by all payment providers:
        1. Find user by telegram_id
        2. Guard against duplicate processing
        3. Expire any current active subscription
        4. Create new Subscription record
        5. Update user.role
        6. Return updated User (or None if user not found)
        """
        # 1. Resolve user
        user = await self._get_user_by_telegram_id(user_telegram_id)
        if user is None:
            return None

        # 2. Duplicate guard
        if provider_payment_id:
            exists = await self.is_already_processed(provider, provider_payment_id)
            if exists:
                return user  # idempotent — payment already handled

        # 3. Expire previous active subscriptions for this user
        await self.session.execute(
            update(Subscription)
            .where(
                Subscription.user_id == user.id,
                Subscription.status == "active",
            )
            .values(status="expired")
        )

        # 4. Create new subscription record
        now = datetime.now(timezone.utc)
        sub = Subscription(
            user_id=user.id,
            plan=plan,
            amount=amount,
            currency=currency,
            provider=provider,
            provider_payment_id=provider_payment_id,
            status="active",
            period_start=now,
            period_end=now + timedelta(days=_SUBSCRIPTION_DAYS),
        )
        self.session.add(sub)

        # 5. Upgrade user role
        user.role = plan
        await self.session.flush()

        return user

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_active(self, user_id: int) -> Subscription | None:
        result = await self.session.execute(
            select(Subscription)
            .where(
                Subscription.user_id == user_id,
                Subscription.status == "active",
            )
            .order_by(Subscription.period_end.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def is_already_processed(self, provider: str, provider_payment_id: str) -> bool:
        result = await self.session.execute(
            select(Subscription.id)
            .where(
                Subscription.provider == provider,
                Subscription.provider_payment_id == provider_payment_id,
            )
            .limit(1)
        )
        return result.scalar_one_or_none() is not None

    async def get_history(self, user_id: int, limit: int = 5) -> list[Subscription]:
        result = await self.session.execute(
            select(Subscription)
            .where(Subscription.user_id == user_id)
            .order_by(Subscription.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    # ── Internal ──────────────────────────────────────────────────────────────

    async def _get_user_by_telegram_id(self, telegram_id: int) -> User | None:
        result = await self.session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        return result.scalar_one_or_none()
