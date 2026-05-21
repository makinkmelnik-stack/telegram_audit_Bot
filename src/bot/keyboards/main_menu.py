from aiogram.types import (
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder


class MenuText:
    """Button text constants — used both in keyboard construction and handler filters."""

    STORES = "🏪 Мои магазины"
    ADD_STORE = "➕ Добавить магазин"
    LAST_REPORT = "📊 Последний отчёт"
    SETTINGS = "⚙️ Настройки"
    SUBSCRIPTION = "💎 Тариф"
    HELP = "ℹ️ Помощь"


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    """Persistent reply keyboard shown at the bottom of the screen."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=MenuText.STORES),
                KeyboardButton(text=MenuText.ADD_STORE),
            ],
            [
                KeyboardButton(text=MenuText.LAST_REPORT),
            ],
            [
                KeyboardButton(text=MenuText.SETTINGS),
                KeyboardButton(text=MenuText.SUBSCRIPTION),
                KeyboardButton(text=MenuText.HELP),
            ],
        ],
        resize_keyboard=True,
        persistent=True,
        input_field_placeholder="Выберите раздел…",
    )


def start_inline_keyboard() -> InlineKeyboardMarkup:
    """Shown to new users under the welcome message."""
    builder = InlineKeyboardBuilder()
    builder.button(text="➕ Добавить магазин", callback_data="add_store")
    builder.button(text="ℹ️ Как это работает", callback_data="how_it_works")
    builder.adjust(1)
    return builder.as_markup()


def back_keyboard(callback_data: str = "menu") -> InlineKeyboardMarkup:
    """Single '← Назад' button."""
    builder = InlineKeyboardBuilder()
    builder.button(text="← Назад", callback_data=callback_data)
    return builder.as_markup()


def confirm_keyboard(
    yes_callback: str,
    no_callback: str,
    yes_text: str = "✅ Да",
    no_text: str = "❌ Нет",
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=yes_text, callback_data=yes_callback)
    builder.button(text=no_text, callback_data=no_callback)
    builder.adjust(2)
    return builder.as_markup()
