"""
FastAPI application.

In production this is the entry point — the Telegram webhook fires here.
In development, run src/bot/main.py (polling) instead.
"""
import logging
from contextlib import asynccontextmanager

import structlog
from aiogram.types import Update
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from src.core.config import settings

# ── Sentry (optional) ────────────────────────────────────────────────────────
if settings.sentry_dsn:
    try:
        import sentry_sdk  # type: ignore[import]
        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            environment=settings.app_env,
            traces_sample_rate=0.1,
            profiles_sample_rate=0.0,
        )
    except ImportError:
        pass  # sentry-sdk not installed; silently skip

structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)
logging.basicConfig(level=getattr(logging, settings.log_level))
logger = structlog.get_logger(__name__)

_bot = None
_dp = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _bot, _dp

    from src.bot.setup import create_bot_and_dispatcher
    from aiogram.types import BotCommand

    _bot, _dp = await create_bot_and_dispatcher()

    commands = [
        BotCommand(command="start", description="Запустить бота"),
        BotCommand(command="menu", description="Главное меню"),
        BotCommand(command="stores", description="Мои магазины"),
        BotCommand(command="help", description="Помощь и FAQ"),
        BotCommand(command="settings", description="Настройки"),
        BotCommand(command="subscription", description="Управление подпиской"),
    ]
    await _bot.set_my_commands(commands)

    if settings.app_env == "production" and settings.webhook_url:
        await _bot.set_webhook(
            url=settings.webhook_url,
            secret_token=settings.telegram_webhook_secret or None,
            allowed_updates=_dp.resolve_used_update_types(),
            drop_pending_updates=True,
        )
        logger.info("webhook_set", url=settings.webhook_url)
    else:
        logger.info("webhook_skipped", reason="not_production_or_no_url")

    logger.info("api_started", env=settings.app_env)
    yield

    if _bot:
        await _bot.session.close()
    logger.info("api_stopped")


app = FastAPI(
    title="ShopAuditBot API",
    version="1.0.0",
    docs_url="/api/docs" if settings.debug else None,
    redoc_url=None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.debug else [settings.webhook_base_url],
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
)

# ── Routers ──────────────────────────────────────────────────────────────────

from src.api.routers.auth import router as auth_router          # noqa: E402
from src.api.routers.admin import router as admin_router        # noqa: E402
from src.api.routers.webhooks import router as webhooks_router  # noqa: E402

app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(webhooks_router)


# ── Telegram Webhook ─────────────────────────────────────────────────────────


@app.post("/api/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(None),
) -> dict:
    if settings.telegram_webhook_secret:
        if x_telegram_bot_api_secret_token != settings.telegram_webhook_secret:
            raise HTTPException(status_code=403, detail="Invalid webhook secret")

    data = await request.json()
    update = Update.model_validate(data)
    await _dp.feed_update(_bot, update)
    return {"ok": True}


# ── Health ───────────────────────────────────────────────────────────────────


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok", "env": settings.app_env}
