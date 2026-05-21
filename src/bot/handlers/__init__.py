from aiogram import Dispatcher, Router

from src.bot.handlers.help import router as help_router
from src.bot.handlers.menu import router as menu_router
from src.bot.handlers.reports import router as reports_router
from src.bot.handlers.settings import router as settings_router
from src.bot.handlers.start import router as start_router
from src.bot.handlers.stores import router as stores_router
from src.bot.handlers.subscription import router as subscription_router


def register_all_handlers(dp: Dispatcher) -> None:
    """Register all routers in the correct priority order.

    Order matters: more-specific routers must be registered before catch-all ones.
    """
    dp.include_router(start_router)
    dp.include_router(stores_router)
    dp.include_router(reports_router)      # Step 6
    dp.include_router(subscription_router) # Step 8
    dp.include_router(help_router)
    dp.include_router(settings_router)
    dp.include_router(menu_router)   # catch-all for ReplyKeyboard buttons — last
