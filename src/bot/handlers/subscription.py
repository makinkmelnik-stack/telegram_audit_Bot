"""
Subscription handlers — /subscription command + payment flows.

Supported payment methods:
  1. YuKassa   — redirect to confirmation_url
  2. Stripe    — redirect to Checkout session URL
  3. Telegram Stars — native in-app invoice

Post-payment confirmation:
  • YuKassa & Stripe arrive via FastAPI webhooks (src/api/routers/webhooks.py)
  • Telegram Stars arrive via pre_checkout_query + successful_payment handlers here
"""
from __future__ import annotations

import structlog
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)
from sqlalchemy.ext.asyncio import AsyncSession

from src.bot.keyboards.main_menu import MenuText
from src.bot.keyboards.subscription import (
    back_to_sub_menu_keyboard,
    payment_link_keyboard,
    payment_method_keyboard,
    subscription_menu_keyboard,
)
from src.db.models.user import User
from src.services.payment_service import PLAN_PRICES, UPGRADEABLE_PLANS, YuKassaPayment, StripePayment
from src.services.subscription_service import SubscriptionService
from src.utils.text_formatting import bold, escape_html, role_badge

router = Router(name="subscription")
logger = structlog.get_logger(__name__)


# ── Entry points ──────────────────────────────────────────────────────────────

@router.message(Command("subscription"))
@router.message(F.text == MenuText.SUBSCRIPTION)
async def cmd_subscription(
    message: Message,
    user: User,
    session: AsyncSession,
) -> None:
    """Show current plan and upgrade options."""
    await _show_menu(message, user, session, send_new=True)


@router.callback_query(F.data == "sub:menu")
async def cb_sub_menu(
    callback: CallbackQuery,
    user: User,
    session: AsyncSession,
) -> None:
    await _show_menu(callback.message, user, session, send_new=False)
    await callback.answer()


# ── Plan selection ────────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("sub:plan:"))
async def cb_select_plan(
    callback: CallbackQuery,
    user: User,
) -> None:
    plan = callback.data.split(":")[2]

    if plan not in UPGRADEABLE_PLANS:
        await callback.answer("Неизвестный план.", show_alert=True)
        return

    if user.role == plan:
        await callback.answer("У вас уже активен этот план.", show_alert=True)
        return

    # Block downgrade (free users can upgrade; already Pro can only go Agency)
    p = PLAN_PRICES[plan]
    text = (
        f"{p['label']}\n\n"
        f"{escape_html(p['description'])}\n\n"
        f"<b>Стоимость:</b> {p['price_rub']} / мес  ·  {p['price_usd']} / mo\n\n"
        f"Выберите способ оплаты:"
    )
    await callback.message.edit_text(
        text,
        reply_markup=payment_method_keyboard(plan),
        parse_mode="HTML",
    )
    await callback.answer()


# ── Payment method dispatch ───────────────────────────────────────────────────

@router.callback_query(F.data.startswith("sub:pay:"))
async def cb_payment_method(
    callback: CallbackQuery,
    user: User,
) -> None:
    _, _, plan, provider = callback.data.split(":")

    if plan not in PLAN_PRICES:
        await callback.answer("Неизвестный план.", show_alert=True)
        return

    await callback.answer("⏳ Создаю счёт…")

    if provider == "yukassa":
        await _handle_yukassa(callback, user, plan)
    elif provider == "stripe":
        await _handle_stripe(callback, user, plan)
    elif provider == "stars":
        await _handle_stars(callback, user, plan)
    else:
        await callback.message.edit_text(
            "❌ Неизвестный провайдер оплаты.",
            reply_markup=back_to_sub_menu_keyboard(),
        )


# ── YuKassa ───────────────────────────────────────────────────────────────────

async def _handle_yukassa(callback: CallbackQuery, user: User, plan: str) -> None:
    try:
        payment_id, confirm_url = await YuKassaPayment.create(user.telegram_id, plan)
        p = PLAN_PRICES[plan]
        await callback.message.edit_text(
            f"💳 <b>Оплата через YuKassa</b>\n\n"
            f"План: {p['label']} — {p['price_rub']}/мес\n\n"
            f"После оплаты ваш план будет обновлён автоматически в течение нескольких минут.",
            reply_markup=payment_link_keyboard(confirm_url, plan),
            parse_mode="HTML",
        )
        logger.info("yukassa_payment_created", user_id=user.id, plan=plan, payment_id=payment_id)
    except Exception as exc:
        logger.warning("yukassa_create_error", user_id=user.id, error=str(exc))
        await callback.message.edit_text(
            "❌ Не удалось создать платёж YuKassa. Попробуйте другой способ или позже.",
            reply_markup=back_to_sub_menu_keyboard(),
            parse_mode="HTML",
        )


# ── Stripe ────────────────────────────────────────────────────────────────────

async def _handle_stripe(callback: CallbackQuery, user: User, plan: str) -> None:
    try:
        session_id, checkout_url = await StripePayment.create_checkout(user.telegram_id, plan)
        p = PLAN_PRICES[plan]
        await callback.message.edit_text(
            f"🌍 <b>Оплата через Stripe</b>\n\n"
            f"План: {p['label']} — {p['price_usd']}/mo\n\n"
            f"Оплачивайте картой любого банка мира.\n"
            f"После оплаты план обновится автоматически.",
            reply_markup=payment_link_keyboard(checkout_url, plan),
            parse_mode="HTML",
        )
        logger.info("stripe_checkout_created", user_id=user.id, plan=plan, session_id=session_id)
    except Exception as exc:
        logger.warning("stripe_create_error", user_id=user.id, error=str(exc))
        await callback.message.edit_text(
            "❌ Не удалось создать Stripe Checkout. Попробуйте другой способ или позже.",
            reply_markup=back_to_sub_menu_keyboard(),
            parse_mode="HTML",
        )


# ── Telegram Stars ────────────────────────────────────────────────────────────

async def _handle_stars(callback: CallbackQuery, user: User, plan: str) -> None:
    p = PLAN_PRICES[plan]
    stars = int(p["stars_amount"])

    # Close current inline message first
    await callback.message.delete()

    await callback.message.answer_invoice(
        title=f"ShopAuditBot {p['label']}",
        description=f"{p['description']}. Доступ на 31 день.",
        payload=f"stars:{plan}:{user.telegram_id}",
        currency="XTR",
        prices=[LabeledPrice(label=f"{p['label']} — 31 день", amount=stars)],
        # provider_token is empty for Telegram Stars
        provider_token="",
    )
    logger.info("stars_invoice_sent", user_id=user.id, plan=plan, stars=stars)


# ── Telegram Stars: pre-checkout + confirmation ───────────────────────────────

@router.pre_checkout_query()
async def pre_checkout_handler(query: PreCheckoutQuery) -> None:
    """Telegram calls this before charging Stars — we must answer within 10 s."""
    payload = query.invoice_payload
    if not payload.startswith("stars:"):
        await query.answer(ok=False, error_message="Неверный платёж.")
        return
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def successful_payment_handler(
    message: Message,
    session: AsyncSession,
) -> None:
    """Called after Telegram Stars payment is confirmed by Telegram."""
    sp = message.successful_payment
    payload = sp.invoice_payload  # "stars:{plan}:{user_telegram_id}"

    try:
        _, plan, user_telegram_id_str = payload.split(":")
        user_telegram_id = int(user_telegram_id_str)
    except ValueError:
        logger.warning("stars_bad_payload", payload=payload)
        await message.answer("❌ Ошибка обработки платежа. Обратитесь в поддержку.")
        return

    svc = SubscriptionService(session)
    user = await svc.activate_plan(
        user_telegram_id=user_telegram_id,
        plan=plan,
        amount=float(sp.total_amount),
        currency=sp.currency,
        provider="telegram_stars",
        provider_payment_id=sp.telegram_payment_charge_id,
    )
    await session.commit()

    if user:
        p = PLAN_PRICES.get(plan, {})
        await message.answer(
            f"⭐ <b>Оплата прошла успешно!</b>\n\n"
            f"Ваш план: <b>{p.get('label', plan)}</b>\n"
            f"Доступ активирован на 31 день. Спасибо!",
            parse_mode="HTML",
        )
        logger.info("stars_payment_activated", user_id=user.id, plan=plan)
    else:
        await message.answer("❌ Не удалось активировать подписку. Обратитесь в поддержку.")


# ── Shared helpers ────────────────────────────────────────────────────────────

async def _show_menu(
    message: Message,
    user: User,
    session: AsyncSession,
    *,
    send_new: bool,
) -> None:
    svc = SubscriptionService(session)
    active_sub = await svc.get_active(user.id)

    role_label = role_badge(user.role)
    plan_line = f"Текущий план: <b>{role_label}</b>"

    if active_sub and active_sub.period_end:
        end_str = active_sub.period_end.strftime("%d.%m.%Y")
        plan_line += f"\nАктивен до: <b>{end_str}</b>"

    if user.role == "agency":
        # Maximum plan — nothing to upgrade to
        upgrade_block = "\n\n🏆 У вас максимальный план!"
    else:
        upgrade_block = "\n\nВыберите план для обновления:"

    text = (
        "💳 <b>Управление подпиской</b>\n\n"
        + plan_line
        + upgrade_block
    )

    kb = subscription_menu_keyboard(user.role)

    if send_new:
        await message.answer(text, reply_markup=kb, parse_mode="HTML")
    else:
        await message.edit_text(text, reply_markup=kb, parse_mode="HTML")
