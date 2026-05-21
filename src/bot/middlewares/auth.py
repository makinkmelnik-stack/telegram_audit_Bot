import structlog
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Update

from src.db.session import AsyncSessionFactory
from src.services.user_service import UserService

logger = structlog.get_logger(__name__)


class AuthMiddleware(BaseMiddleware):
    """
    Outer middleware on dp.update.

    For every update that contains a real user:
    1. Get or create the user record in the database.
    2. Block banned users immediately.
    3. Inject `user` and `session` into handler data.
    4. Commit the session after the handler returns; rollback on exception.
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        update: Update = event  # type: ignore[assignment]

        tg_user = self._extract_telegram_user(update)

        # Updates without a real sender (channel posts, etc.) pass through
        if tg_user is None or tg_user.is_bot:
            return await handler(event, data)

        bot = data["bot"]

        async with AsyncSessionFactory() as session:
            svc = UserService(session)
            user, is_new = await svc.get_or_create(
                telegram_id=tg_user.id,
                username=tg_user.username,
                first_name=tg_user.first_name,
                language_code=tg_user.language_code,
            )

            if user.is_banned:
                await self._send_ban_notice(bot, update)
                return None

            data["user"] = user
            data["is_new_user"] = is_new
            data["session"] = session

            if is_new:
                logger.info("new_user_registered", telegram_id=tg_user.id)

            try:
                result = await handler(event, data)
                await session.commit()
                return result
            except Exception:
                await session.rollback()
                raise

    @staticmethod
    def _extract_telegram_user(update: Update):
        """Return the Telegram User from whichever sub-update is present."""
        if update.message:
            return update.message.from_user
        if update.callback_query:
            return update.callback_query.from_user
        if update.inline_query:
            return update.inline_query.from_user
        if update.my_chat_member:
            return update.my_chat_member.from_user
        if update.chat_member:
            return update.chat_member.from_user
        return None

    @staticmethod
    async def _send_ban_notice(bot, update: Update) -> None:
        chat_id: int | None = None
        if update.message:
            chat_id = update.message.chat.id
        elif update.callback_query and update.callback_query.message:
            chat_id = update.callback_query.message.chat.id

        if chat_id:
            try:
                await bot.send_message(
                    chat_id,
                    "🚫 Ваш аккаунт заблокирован. Напишите в поддержку, если считаете это ошибкой.",
                )
            except Exception:
                pass
