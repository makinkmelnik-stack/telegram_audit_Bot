"""
Payment provider webhooks.

  POST /api/webhooks/yukassa  — YuKassa payment.succeeded event
  POST /api/webhooks/stripe   — Stripe checkout.session.completed event

Both routes call SubscriptionService.activate_plan() on success, then
send a Telegram notification to the user.
"""
from __future__ import annotations

import structlog
from aiogram import Bot
from fastapi import APIRouter, Header, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.db.session import AsyncSessionFactory
from src.services.payment_service import PLAN_PRICES
from src.services.subscription_service import SubscriptionService

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


# ── YuKassa ───────────────────────────────────────────────────────────────────

@router.post("/yukassa")
async def yukassa_webhook(request: Request) -> dict:
    """
    Receives JSON callbacks from YuKassa.
    YuKassa uses IP whitelisting for security (185.71.76.0/27, 185.71.77.0/27,
    77.75.153.0/25, 77.75.156.11, 77.75.156.35). We also check the event type.
    """
    try:
        body: dict = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    event_type = body.get("event", "")
    logger.info("yukassa_webhook", event=event_type)

    if event_type != "payment.succeeded":
        # Acknowledge non-payment events without processing
        return {"status": "ignored"}

    payment_obj: dict = body.get("object", {})
    if payment_obj.get("status") != "succeeded":
        return {"status": "not_succeeded"}

    metadata: dict = payment_obj.get("metadata", {})
    user_telegram_id_str = metadata.get("user_telegram_id", "")
    plan = metadata.get("plan", "")
    payment_id: str = payment_obj.get("id", "")

    if not user_telegram_id_str or not plan or not payment_id:
        logger.warning("yukassa_missing_metadata", metadata=metadata)
        return {"status": "missing_metadata"}

    try:
        user_telegram_id = int(user_telegram_id_str)
    except ValueError:
        logger.warning("yukassa_bad_user_id", value=user_telegram_id_str)
        return {"status": "bad_user_id"}

    amount_obj: dict = payment_obj.get("amount", {})
    amount = float(amount_obj.get("value", 0))
    currency = amount_obj.get("currency", "RUB")

    async with AsyncSessionFactory() as session:
        svc = SubscriptionService(session)
        user = await svc.activate_plan(
            user_telegram_id=user_telegram_id,
            plan=plan,
            amount=amount,
            currency=currency,
            provider="yukassa",
            provider_payment_id=payment_id,
        )
        await session.commit()

    if user:
        await _notify_user(user_telegram_id, plan, "YuKassa")
        logger.info("yukassa_activated", telegram_id=user_telegram_id, plan=plan)
    else:
        logger.warning("yukassa_user_not_found", telegram_id=user_telegram_id)

    return {"status": "ok"}


# ── Stripe ────────────────────────────────────────────────────────────────────

@router.post("/stripe")
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(None, alias="stripe-signature"),
) -> dict:
    """
    Receives signed Stripe webhook events.
    Validates the payload with stripe.Webhook.construct_event().
    """
    payload = await request.body()

    try:
        import stripe as stripe_sdk  # type: ignore[import]

        event = stripe_sdk.Webhook.construct_event(
            payload,
            stripe_signature or "",
            settings.stripe_webhook_secret,
        )
    except stripe_sdk.error.SignatureVerificationError:
        logger.warning("stripe_invalid_signature")
        raise HTTPException(status_code=400, detail="Invalid signature")
    except Exception as exc:
        logger.warning("stripe_webhook_parse_error", error=str(exc))
        raise HTTPException(status_code=400, detail="Webhook parse error")

    event_type: str = event.get("type", "")
    logger.info("stripe_webhook", event=event_type)

    if event_type != "checkout.session.completed":
        return {"status": "ignored"}

    session_obj: dict = event["data"]["object"]
    metadata: dict = session_obj.get("metadata", {})

    user_telegram_id_str = metadata.get("user_telegram_id", "")
    plan = metadata.get("plan", "")
    session_id: str = session_obj.get("id", "")

    if not user_telegram_id_str or not plan:
        logger.warning("stripe_missing_metadata", metadata=metadata)
        return {"status": "missing_metadata"}

    try:
        user_telegram_id = int(user_telegram_id_str)
    except ValueError:
        return {"status": "bad_user_id"}

    # Amount in cents
    amount_total = session_obj.get("amount_total", 0) / 100
    currency = session_obj.get("currency", "usd").upper()

    async with AsyncSessionFactory() as session:
        svc = SubscriptionService(session)
        user = await svc.activate_plan(
            user_telegram_id=user_telegram_id,
            plan=plan,
            amount=float(amount_total),
            currency=currency,
            provider="stripe",
            provider_payment_id=session_id,
        )
        await session.commit()

    if user:
        await _notify_user(user_telegram_id, plan, "Stripe")
        logger.info("stripe_activated", telegram_id=user_telegram_id, plan=plan)
    else:
        logger.warning("stripe_user_not_found", telegram_id=user_telegram_id)

    return {"status": "ok"}


# ── Shared helpers ────────────────────────────────────────────────────────────

async def _notify_user(user_telegram_id: int, plan: str, provider_name: str) -> None:
    """Send a Telegram confirmation message after successful payment."""
    p = PLAN_PRICES.get(plan, {})
    label = p.get("label", plan.capitalize())
    text = (
        f"🎉 <b>Оплата прошла успешно!</b>\n\n"
        f"Провайдер: {provider_name}\n"
        f"Ваш план: <b>{label}</b>\n"
        f"Доступ активирован на 31 день.\n\n"
        f"Спасибо за подписку! 🚀"
    )
    bot = Bot(token=settings.bot_token)
    try:
        await bot.send_message(
            chat_id=user_telegram_id,
            text=text,
            parse_mode="HTML",
        )
    except Exception as exc:
        logger.warning("webhook_notify_failed", user=user_telegram_id, error=str(exc))
    finally:
        await bot.session.close()  # always close, even if send_message raises
