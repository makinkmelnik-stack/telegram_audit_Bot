from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.bot.keyboards.main_menu import MenuText, back_keyboard

router = Router(name="help")

_HELP_MAIN = """\
ℹ️ <b>Помощь и FAQ</b>

<b>Быстрые ответы:</b>"""

_FAQ_ITEMS = [
    ("Как добавить магазин?", "faq_add_store"),
    ("Как запустить аудит?", "faq_run_audit"),
    ("Что означают ошибки?", "faq_errors"),
    ("Как настроить расписание?", "faq_schedule"),
    ("Тарифы и оплата", "faq_pricing"),
    ("Поддерживаемые платформы", "faq_platforms"),
]

_FAQ_ANSWERS = {
    "faq_add_store": """\
<b>Как добавить магазин?</b>

1. Нажмите <b>➕ Добавить магазин</b> в главном меню
2. Пришлите URL главной страницы магазина (например: https://myshop.ru)
3. Бот автоматически найдёт sitemap.xml и проверит доступность
4. Если sitemap не найден — попросит указать его вручную

<i>Подсказка: большинство магазинов имеют sitemap по адресу /sitemap.xml</i>""",

    "faq_run_audit": """\
<b>Как запустить аудит?</b>

1. Откройте раздел <b>🏪 Мои магазины</b>
2. Нажмите на нужный магазин
3. Нажмите <b>▶️ Запустить аудит</b>

Аудит занимает 2–15 минут в зависимости от размера каталога.
По завершении вы получите уведомление с отчётом.

<i>Прогресс отображается каждые 30% обработанных товаров.</i>""",

    "faq_errors": """\
<b>Типы ошибок и их значение:</b>

🖼 <b>Нет фото</b> — у товара отсутствует главное изображение. Критично для конверсии.

📝 <b>Короткое описание</b> — описание менее 100 символов. Негативно влияет на SEO и доверие покупателей.

💰 <b>Нет цены</b> — цена не указана или равна нулю.

🔁 <b>Дубль title</b> — несколько товаров имеют одинаковое название. Проблема для SEO.

🔗 <b>Битая ссылка</b> — изображение недоступно (ошибка 4xx/5xx).

🏷 <b>Нет мета-тегов</b> — отсутствует meta description или meta title.

📏 <b>Длина title</b> — название короче 10 или длиннее 70 символов (оптимально для SEO: 50–60).

🧩 <b>Нет schema.org</b> — отсутствует JSON-LD разметка для поисковиков.""",

    "faq_schedule": """\
<b>Расписание автоаудита</b>

Настройка доступна на тарифе <b>Pro</b> и выше.

<b>Варианты расписания:</b>
• Ежедневно (в указанное время)
• По дням недели
• Раз в N дней

При обнаружении новых ошибок бот пришлёт уведомление.
Если ошибок > 10% товаров — отчёт помечается как срочный 🔴.

Для настройки: откройте магазин → 🕒 Расписание.""",

    "faq_pricing": """\
<b>Тарифы и оплата</b>

📦 <b>Free</b> — бесплатно навсегда
• 1 магазин · до 500 товаров · 5 аудитов/мес

⚡️ <b>Pro</b> — $9/мес
• 10 магазинов · до 50 000 товаров · безлимит аудитов
• Расписание автоаудита

🏢 <b>Agency</b> — $29/мес
• 50 магазинов · до 500 000 товаров
• Командный доступ · белый лейбл

<b>Способы оплаты:</b> Telegram Stars · Stripe · ЮKassa

Управление подпиской: /subscription""",

    "faq_platforms": """\
<b>Поддерживаемые платформы</b>

✅ Tilda
✅ Shopify
✅ WooCommerce
✅ OpenCart
✅ InSales
✅ Bitrix (1С-Битрикс)
✅ Любая платформа с sitemap.xml

<b>Требования к сайту:</b>
• Публичный доступ к страницам товаров
• Наличие sitemap.xml (или возможность указать его вручную)
• Соблюдение robots.txt (бот уважает ограничения)""",
}


def _help_keyboard() -> object:
    builder = InlineKeyboardBuilder()
    for label, cbd in _FAQ_ITEMS:
        builder.button(text=label, callback_data=cbd)
    builder.adjust(1)
    return builder.as_markup()


@router.message(Command("help"))
@router.message(F.text == MenuText.HELP)
async def cmd_help(message: Message) -> None:
    await message.answer(
        _HELP_MAIN,
        reply_markup=_help_keyboard(),
    )


@router.callback_query(F.data.in_(set(_FAQ_ANSWERS.keys())))
async def cb_faq_item(callback: CallbackQuery) -> None:
    answer = _FAQ_ANSWERS.get(callback.data, "Раздел в разработке.")
    await callback.message.edit_text(
        answer,
        reply_markup=back_keyboard("back_to_help"),
    )
    await callback.answer()


@router.callback_query(F.data == "back_to_help")
async def cb_back_to_help(callback: CallbackQuery) -> None:
    await callback.message.edit_text(
        _HELP_MAIN,
        reply_markup=_help_keyboard(),
    )
    await callback.answer()
