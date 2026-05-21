"""
Bot entry point for development (polling mode).

In production, use src/api/main.py with webhook instead.
Set APP_ENV=development in .env to use this.
"""
import asyncio
import logging

import structlog
from aiogram.types import BotCommand

from src.bot.setup import create_bot_and_dispatcher
from src.core.config import settings

structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.dev.ConsoleRenderer(),
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)
logging.basicConfig(level=getattr(logging, settings.log_level))
logger = structlog.get_logger(__name__)

BOT_COMMANDS = [
    BotCommand(command="start", description="Запустить бота"),
    BotCommand(command="menu", description="Главное меню"),
    BotCommand(command="stores", description="Мои магазины"),
    BotCommand(command="help", description="Помощь и FAQ"),
    BotCommand(command="settings", description="Настройки"),
    BotCommand(command="subscription", description="Управление подпиской"),
]


async def main() -> None:
    bot, dp = await create_bot_and_dispatcher()

    await bot.set_my_commands(BOT_COMMANDS)
    bot_info = await bot.get_me()
    logger.info(
        "bot_started",
        username=bot_info.username,
        mode="polling",
        env=settings.app_env,
    )

    try:
        await dp.start_polling(
            bot,
            allowed_updates=dp.resolve_used_update_types(),
            drop_pending_updates=True,
        )
    finally:
        await bot.session.close()
        logger.info("bot_stopped")


if __name__ == "__main__":
    asyncio.run(main())
