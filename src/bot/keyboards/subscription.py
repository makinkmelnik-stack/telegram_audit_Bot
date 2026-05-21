"""
Keyboards for the subscription / payment flow.
"""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.services.payment_service import PLAN_PRICES, UPGRADEABLE_PLANS


def subscription_menu_keyboard(current_plan: str) -> InlineKeyboardMarkup:
    """Main subscription screen — shows available upgrades."""
    builder = InlineKeyboardBuilder()

    for plan in UPGRADEABLE_PLANS:
        p = PLAN_PRICES[plan]
        is_current = plan == current_plan
        label = (
            f"✅ {p['label']} ({p['price_rub']}/мес)"
            if is_current
            else f"{p['label']} — {p['price_rub']}/мес"
        )
        builder.button(
            text=label,
            callback_data=f"sub:plan:{plan}" if not is_current else "noop",
        )

    builder.adjust(1)
    return builder.as_markup()


def payment_method_keyboard(plan: str) -> InlineKeyboardMarkup:
    """Payment method selection for a given plan."""
    p = PLAN_PRICES[plan]
    builder = InlineKeyboardBuilder()

    if settings_yukassa_enabled():
        builder.button(
            text=f"💳 Карта / SberPay (YuKassa) — {p['price_rub']}",
            callback_data=f"sub:pay:{plan}:yukassa",
        )
    if settings_stripe_enabled():
        builder.button(
            text=f"🌍 Карта (Stripe) — {p['price_usd']}",
            callback_data=f"sub:pay:{plan}:stripe",
        )
    builder.button(
        text=f"⭐ Telegram Stars — {p['stars_amount']} звёзд",
        callback_data=f"sub:pay:{plan}:stars",
    )

    builder.adjust(1)
    builder.row()
    builder.button(text="🔙 Назад", callback_data="sub:menu")

    return builder.as_markup()


def payment_link_keyboard(url: str, plan: str) -> InlineKeyboardMarkup:
    """Sent after generating a YuKassa / Stripe payment link."""
    p = PLAN_PRICES[plan]
    builder = InlineKeyboardBuilder()
    builder.button(text=f"💳 Перейти к оплате {p['label']}", url=url)
    builder.button(text="🔙 Отмена", callback_data="sub:menu")
    builder.adjust(1)
    return builder.as_markup()


def back_to_sub_menu_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🔙 К подписке", callback_data="sub:menu")
    return builder.as_markup()


# ── Guards (checked at keyboard-build time so we don't show unavailable options) ──

def settings_yukassa_enabled() -> bool:
    from src.core.config import settings
    return bool(settings.yukassa_shop_id and settings.yukassa_secret_key)


def settings_stripe_enabled() -> bool:
    from src.core.config import settings
    return bool(settings.stripe_secret_key)
