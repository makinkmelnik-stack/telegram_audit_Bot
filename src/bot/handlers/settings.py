from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.bot.keyboards.main_menu import MenuText, back_keyboard
from src.db.models.user import User
from src.utils.text_formatting import bold, escape_html, role_badge

router = Router(name="settings")

_NOTIFICATION_TYPES = {
    "audit_completed": "✅ Аудит завершён",
    "audit_failed": "❌ Аудит не удался",
    "subscription_expiring": "💳 Подписка истекает",
}


def _settings_text(user: User) -> str:
    lang_display = {"ru": "🇷🇺 Русский", "en": "🇬🇧 English", "uk": "🇺🇦 Українська"}.get(
        user.language_code or "ru", "🇷🇺 Русский"
    )
    plan = role_badge(user.role)
    return (
        f"⚙️ <b>Настройки</b>\n\n"
        f"👤 Аккаунт: {escape_html(user.display_name)}\n"
        f"🆔 Telegram ID: <code>{user.telegram_id}</code>\n"
        f"📦 Тариф: {plan}\n"
        f"🌐 Язык: {lang_display}\n"
        f"🔔 Уведомления: включены\n"
    )


def _settings_keyboard() -> object:
    builder = InlineKeyboardBuilder()
    builder.button(text="🌐 Изменить язык", callback_data="settings:language")
    builder.button(text="🔔 Уведомления", callback_data="settings:notifications")
    builder.adjust(1)
    return builder.as_markup()


def _language_keyboard() -> object:
    builder = InlineKeyboardBuilder()
    builder.button(text="🇷🇺 Русский", callback_data="settings:lang:ru")
    builder.button(text="🇬🇧 English", callback_data="settings:lang:en")
    builder.button(text="🇺🇦 Українська", callback_data="settings:lang:uk")
    builder.adjust(1)
    builder.row()
    builder.button(text="← Назад", callback_data="settings:back")
    return builder.as_markup()


@router.message(Command("settings"))
@router.message(F.text == MenuText.SETTINGS)
async def cmd_settings(message: Message, user: User) -> None:
    await message.answer(
        _settings_text(user),
        reply_markup=_settings_keyboard(),
    )


@router.callback_query(F.data == "settings:language")
async def cb_settings_language(callback: CallbackQuery) -> None:
    await callback.message.edit_text(
        "🌐 <b>Выберите язык интерфейса:</b>\n\n"
        "<i>Обратите внимание: в текущей версии поддерживается только русский язык. "
        "Другие языки появятся в следующих обновлениях.</i>",
        reply_markup=_language_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("settings:lang:"))
async def cb_set_language(callback: CallbackQuery, user: User, session) -> None:
    lang = callback.data.split(":")[-1]
    supported = {"ru", "en", "uk"}
    if lang not in supported:
        await callback.answer("Неподдерживаемый язык.", show_alert=True)
        return

    from src.services.user_service import UserService

    svc = UserService(session)
    db_user = await svc.get_by_id(user.id)
    if db_user:
        db_user.language_code = lang

    lang_names = {"ru": "Русский 🇷🇺", "en": "English 🇬🇧", "uk": "Українська 🇺🇦"}
    await callback.answer(f"Язык изменён: {lang_names.get(lang, lang)}", show_alert=True)

    await callback.message.edit_text(
        _settings_text(db_user or user),
        reply_markup=_settings_keyboard(),
    )


@router.callback_query(F.data == "settings:notifications")
async def cb_settings_notifications(callback: CallbackQuery) -> None:
    text = (
        "🔔 <b>Уведомления</b>\n\n"
        "Вы получаете уведомления о:\n"
        "• ✅ Завершении аудита\n"
        "• ❌ Ошибках аудита\n"
        "• 💳 Истечении подписки\n\n"
        "<i>Управление отдельными типами уведомлений будет доступно в следующем обновлении.</i>"
    )
    await callback.message.edit_text(
        text,
        reply_markup=back_keyboard("settings:back"),
    )
    await callback.answer()


@router.callback_query(F.data == "settings:back")
async def cb_settings_back(callback: CallbackQuery, user: User) -> None:
    await callback.message.edit_text(
        _settings_text(user),
        reply_markup=_settings_keyboard(),
    )
    await callback.answer()
