import time
from typing import Any, Awaitable, Callable

import structlog
from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery, TelegramObject
from redis.asyncio import Redis

from src.core.config import settings

logger = structlog.get_logger(__name__)

# Separate rate limits for messages vs callback queries
_MSG_RATE_LIMIT = 1.0        # seconds between messages
_CB_RATE_LIMIT = 0.5         # seconds between callback presses
_THROTTLE_TTL = 2            # Redis key TTL in seconds (must be > rate limit)


class ThrottlingMiddleware(BaseMiddleware):
    """
    Inner middleware for anti-spam rate limiting.
    Uses Redis to track last-request timestamps per user.
    """

    def __init__(self) -> None:
        self._redis: Redis | None = None

    def _get_redis(self) -> Redis:
        if self._redis is None:
            self._redis = Redis.from_url(settings.redis_url, decode_responses=True)
        return self._redis

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("user")
        if user is None:
            return await handler(event, data)

        user_id = user.id
        is_callback = isinstance(event, CallbackQuery)
        rate_limit = _CB_RATE_LIMIT if is_callback else _MSG_RATE_LIMIT
        redis_key = f"throttle:{'cb' if is_callback else 'msg'}:{user_id}"

        redis = self._get_redis()
        now = time.monotonic()

        last_str: str | None = await redis.get(redis_key)

        if last_str is not None:
            elapsed = now - float(last_str)
            if elapsed < rate_limit:
                if isinstance(event, Message):
                    # Notify the user once; don't spam the "slow down" message itself
                    throttle_notify_key = f"throttle_notify:{user_id}"
                    if not await redis.exists(throttle_notify_key):
                        await redis.setex(throttle_notify_key, 3, "1")
                        await event.answer("⏳ Не так быстро, пожалуйста.")
                elif isinstance(event, CallbackQuery):
                    await event.answer()  # silently acknowledge
                return None

        await redis.setex(redis_key, _THROTTLE_TTL, str(now))
        return await handler(event, data)
