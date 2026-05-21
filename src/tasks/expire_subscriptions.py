"""
Celery periodic task — expire overdue subscriptions and downgrade user roles.

Runs every 6 hours. For each active subscription whose period_end has passed:
  1. Marks the subscription status → "expired"
  2. Downgrades user.role → "free"
  3. Sends a Telegram notification to the user

This task ensures that users who don't renew automatically lose paid-tier access
once their 31-day period ends.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import structlog
from aiogram import Bot
from sqlalchemy import select, update

from src.core.config import settings
from src.db.models.subscription import Subscription
from src.db.models.user import User
from src.db.session import AsyncSessionFactory
from src.tasks.celery_app import celery_app

logger = structlog.get_logger(__name__)


# ── Task registration ─────────────────────────────────────────────────────────

@celery_app.task(
    name="tasks.expire_subscriptions",
    max_retries=0,
)
def expire_subscriptions() -> dict:
    """
    Celery Beat entry point.
    Returns {'expired': N} for monitoring.
    """
    return asyncio.run(_expire())


# ── Async implementation ──────────────────────────────────────────────────────

async def _expire() -> dict:
    now = datetime.now(timezone.utc)
    expired_count = 0

    async with AsyncSessionFactory() as session:
        # Fetch active subs that have passed their period_end
        result = await session.execute(
            select(Subscription).where(
                Subscription.status == "active",
                Subscription.period_end.is_not(None),
                Subscription.period_end < now,
            )
        )
        expired_subs = list(result.scalars().all())

        if not expired_subs:
            logger.debug("expire_subscriptions_none_due")
            return {"expired": 0}

        for sub in expired_subs:
            sub.status = "expired"
            # Downgrade user role to free
            await session.execute(
                update(User)
                .where(User.id == sub.user_id)
                .values(role="free")
            )
            logger.info(
                "subscription_expired",
                subscription_id=sub.id,
                user_id=sub.user_id,
                plan=sub.plan,
                period_end=str(sub.period_end),
            )
            expired_count += 1

        await session.commit()

    # Notify each affected user (best-effort — failures don't affect DB state)
    if expired_count:
        await _notify_expired_users([s.user_id for s in expired_subs])

    logger.info("expire_subscriptions_done", expired=expired_count)
    return {"expired": expired_count}


async def _notify_expired_users(user_ids: list[int]) -> None:
    """
    Fetch telegram_ids for the given user_ids and send expiry notifications.
    Errors are logged but do not propagate.
    """
    async with AsyncSessionFactory() as session:
        result = await session.execute(
            select(User.telegram_id).where(User.id.in_(user_ids))
        )
        telegram_ids = [row[0] for row in result.all()]

    bot = Bot(token=settings.bot_token)
    text = (
        "💳 <b>Ваша подписка истекла</b>\n\n"
        "Ваш план переведён на <b>Free</b>.\n\n"
        "Для продления используйте /subscription.\n"
        "Ваши данные аудитов сохранены."
    )
    try:
        for tg_id in telegram_ids:
            try:
                await bot.send_message(chat_id=tg_id, text=text, parse_mode="HTML")
            except Exception as exc:
                logger.warning("expire_notify_failed", telegram_id=tg_id, error=str(exc))
    finally:
        await bot.session.close()
