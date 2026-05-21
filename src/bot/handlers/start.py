import structlog
from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from src.bot.keyboards.main_menu import main_menu_keyboard, start_inline_keyboard
from src.core.limits import PLAN_PRICES, get_limits
from src.db.models.user import User
from src.services.user_service import UserService
from src.utils.text_formatting import bold, escape_html, role_badge

router = Router(name="start")
logger = structlog.get_logger(__name__)

_WELCOME_NEW = """\
👋 Привет, {name}!

<b>ShopAuditBot</b> — автоматический аудит товарных карточек вашего интернет-магазина прямо в Telegram.

🔍 <b>Что проверяю:</b>
• Отсутствие фото и описаний
• Нулевые цены и дубли товаров
• Битые ссылки на изображения
• Отсутствие SEO-тегов и schema.org разметки

⏱ Аудит <b>500 товаров</b> — менее 10 минут
📱 Работаю без доступа к админке магазина

📦 Ваш тариф: <b>Free</b> · 1 магазин · 500 товаров · 5 аудитов/мес

Добавьте свой первый магазин, чтобы начать ↓"""

_WELCOME_BACK = "👋 С возвращением, <b>{name}</b>! Выберите раздел:"

_HOW_IT_WORKS = """\
<b>Как работает ShopAuditBot</b>

1️⃣ Добавьте URL вашего магазина
2️⃣ Бот находит все товары через sitemap.xml
3️⃣ Проверяет каждую карточку по 8 критериям
4️⃣ Присылает структурированный отчёт с прямыми ссылками

<b>Проверяемые критерии:</b>
🖼 Нет фото — товар не продаёт себя без изображения
📝 Короткое описание — менее 100 символов
💰 Нет цены или цена = 0
🔁 Дубли title среди товаров
🔗 Битые ссылки на изображения (4xx / 5xx)
🏷 Нет meta description / meta title
📏 title короче 10 или длиннее 70 символов
🧩 Нет schema.org / JSON-LD разметки

<b>Поддерживаемые платформы:</b>
Tilda · Shopify · WooCommerce · OpenCart · InSales · Bitrix"""


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    user: User,
    is_new_user: bool,
    session,
    state: FSMContext,
) -> None:
    # Clear any lingering FSM state
    await state.clear()

    name = escape_html(user.display_name)

    if is_new_user:
        await message.answer(
            _WELCOME_NEW.format(name=name),
            reply_markup=start_inline_keyboard(),
        )
    else:
        svc = UserService(session)
        stores_count = await svc.count_stores(user.id)

        if stores_count == 0:
            await message.answer(
                _WELCOME_NEW.format(name=name),
                reply_markup=start_inline_keyboard(),
            )
        else:
            await message.answer(
                _WELCOME_BACK.format(name=name),
                reply_markup=main_menu_keyboard(),
            )

    logger.info("cmd_start", user_id=user.id, is_new=is_new_user)


@router.message(Command("menu"))
async def cmd_menu(message: Message, user: User) -> None:
    name = escape_html(user.display_name)
    await message.answer(
        f"👋 {name}, выберите раздел:",
        reply_markup=main_menu_keyboard(),
    )


@router.callback_query(F.data == "how_it_works")
async def cb_how_it_works(callback: CallbackQuery) -> None:
    from src.bot.keyboards.main_menu import back_keyboard

    await callback.message.edit_text(
        _HOW_IT_WORKS,
        reply_markup=back_keyboard("back_to_start"),
    )
    await callback.answer()


@router.callback_query(F.data == "back_to_start")
async def cb_back_to_start(callback: CallbackQuery, user: User, session) -> None:
    svc = UserService(session)
    stores_count = await svc.count_stores(user.id)
    name = escape_html(user.display_name)

    if stores_count == 0:
        await callback.message.edit_text(
            _WELCOME_NEW.format(name=name),
            reply_markup=start_inline_keyboard(),
        )
    else:
        await callback.message.delete()
        await callback.message.answer(
            _WELCOME_BACK.format(name=name),
            reply_markup=main_menu_keyboard(),
        )
    await callback.answer()
