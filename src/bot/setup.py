import structlog
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.redis import DefaultKeyBuilder, RedisStorage

from src.bot.handlers import register_all_handlers
from src.bot.middlewares.auth import AuthMiddleware
from src.bot.middlewares.i18n import I18nMiddleware
from src.bot.middlewares.throttling import ThrottlingMiddleware
from src.core.config import settings

logger = structlog.get_logger(__name__)


async def create_bot() -> Bot:
    return Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


async def create_dispatcher() -> Dispatcher:
    storage = RedisStorage.from_url(
        settings.redis_url,
        key_builder=DefaultKeyBuilder(with_bot_id=True, with_destiny=True),
    )
    dp = Dispatcher(storage=storage)

    # Outer middleware — runs for every update type
    dp.update.outer_middleware(AuthMiddleware())
    dp.update.outer_middleware(I18nMiddleware())

    # Inner middlewares — run after routing, for specific event types
    dp.message.middleware(ThrottlingMiddleware())
    dp.callback_query.middleware(ThrottlingMiddleware())

    # Register all handlers / routers
    register_all_handlers(dp)

    # Global error handler
    @dp.error()
    async def global_error_handler(event, exception: Exception) -> None:
        logger.error("unhandled_exception", exc_info=exception)

    return dp


async def create_bot_and_dispatcher() -> tuple[Bot, Dispatcher]:
    bot = await create_bot()
    dp = await create_dispatcher()
    return bot, dp
