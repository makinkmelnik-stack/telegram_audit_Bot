"""
Payment provider integrations.

YuKassaPayment and StripePayment are thin async wrappers around
their respective synchronous SDKs (run in thread pool via asyncio.to_thread).
TelegramStars is handled entirely in the bot handler — no service needed.
"""
from __future__ import annotations

import asyncio
import uuid
from typing import TYPE_CHECKING

import structlog

from src.core.config import settings

logger = structlog.get_logger(__name__)

# Redirect / cancel URL after payment — configurable via PAYMENT_RETURN_URL env var.
# Falls back to the bot's Telegram link.
_PAYMENT_RETURN_URL: str = (
    getattr(settings, "payment_return_url", None)
    or "https://t.me/ShopAuditBot"
)

# ── Plan catalogue ────────────────────────────────────────────────────────────

PLAN_PRICES: dict[str, dict] = {
    "pro": {
        "label":           "⚡ Pro",
        "description":     "10 магазинов, безлимитные аудиты, расписание",
        "yukassa_amount":  "990.00",
        "stripe_amount":   1000,           # cents  → $10.00
        "stripe_currency": "usd",
        "stars_amount":    500,
        "price_rub":       "990 ₽",
        "price_usd":       "$10",
    },
    "agency": {
        "label":           "🏢 Agency",
        "description":     "50 магазинов, командный доступ, приоритетная поддержка",
        "yukassa_amount":  "2990.00",
        "stripe_amount":   3000,           # cents  → $30.00
        "stripe_currency": "usd",
        "stars_amount":    1500,
        "price_rub":       "2 990 ₽",
        "price_usd":       "$30",
    },
}

UPGRADEABLE_PLANS = ["pro", "agency"]


# ── YuKassa ───────────────────────────────────────────────────────────────────

class YuKassaPayment:
    """
    Creates a redirect-mode YuKassa payment.
    Returns (payment_id, confirmation_url).
    """

    @staticmethod
    async def create(user_telegram_id: int, plan: str) -> tuple[str, str]:
        prices = PLAN_PRICES[plan]

        def _sync_create() -> tuple[str, str]:
            from yookassa import Configuration, Payment  # type: ignore[import]

            Configuration.account_id = settings.yukassa_shop_id
            Configuration.secret_key = settings.yukassa_secret_key

            idempotency_key = str(uuid.uuid4())
            payment = Payment.create(
                {
                    "amount": {
                        "value": prices["yukassa_amount"],
                        "currency": "RUB",
                    },
                    "confirmation": {
                        "type": "redirect",
                        "return_url": _PAYMENT_RETURN_URL,
                    },
                    "capture": True,
                    "description": (
                        f"ShopAuditBot {prices['label']} — 30 дней"
                    ),
                    "metadata": {
                        "user_telegram_id": str(user_telegram_id),
                        "plan": plan,
                    },
                },
                idempotency_key,
            )
            return payment.id, payment.confirmation.confirmation_url

        return await asyncio.to_thread(_sync_create)


# ── Stripe ────────────────────────────────────────────────────────────────────

class StripePayment:
    """
    Creates a Stripe Checkout Session.
    Returns (session_id, checkout_url).
    """

    @staticmethod
    async def create_checkout(user_telegram_id: int, plan: str) -> tuple[str, str]:
        prices = PLAN_PRICES[plan]

        def _sync_create() -> tuple[str, str]:
            import stripe  # type: ignore[import]

            stripe.api_key = settings.stripe_secret_key

            session = stripe.checkout.Session.create(
                payment_method_types=["card"],
                line_items=[
                    {
                        "price_data": {
                            "currency": prices["stripe_currency"],
                            "unit_amount": prices["stripe_amount"],
                            "product_data": {
                                "name": f"ShopAuditBot {prices['label']}",
                                "description": prices["description"],
                            },
                        },
                        "quantity": 1,
                    }
                ],
                mode="payment",
                success_url=_PAYMENT_RETURN_URL,
                cancel_url=_PAYMENT_RETURN_URL,
                metadata={
                    "user_telegram_id": str(user_telegram_id),
                    "plan": plan,
                },
            )
            return session.id, session.url

        return await asyncio.to_thread(_sync_create)


# ── Helpers ───────────────────────────────────────────────────────────────────

def plan_info_text(plan: str, current_plan: str) -> str:
    """Return a short human-readable plan description for the UI."""
    p = PLAN_PRICES.get(plan, {})
    label = p.get("label", plan.capitalize())
    desc  = p.get("description", "")
    rub   = p.get("price_rub", "—")
    usd   = p.get("price_usd", "—")
    active = " ✅ (текущий)" if plan == current_plan else ""
    return f"{label}{active}\n{desc}\n{rub} / мес  ·  {usd} / mo"
