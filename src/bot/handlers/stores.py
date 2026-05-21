"""
Store management handlers.

FSM flows covered:
  AddStoreStates  : URL input → sitemap detection → confirm → save
  EditStoreStates : new name input → save
"""
import structlog
from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from src.bot.keyboards.main_menu import MenuText, main_menu_keyboard
from src.bot.keyboards.stores import (
    audit_rules_keyboard,
    cancel_keyboard,
    cancel_rename_keyboard,
    delete_confirm_keyboard,
    schedule_keyboard,
    sitemap_found_keyboard,
    sitemap_not_found_keyboard,
    store_screen_keyboard,
    stores_list_keyboard,
)
from src.bot.states.store import AddStoreStates, EditStoreStates
from src.core.limits import get_limits
from src.db.models.user import User
from src.services.audit_service import AuditService
from src.services.store_service import StoreService
from src.services.url_validator import validate_sitemap_url, validate_store_url
from src.utils.text_formatting import escape_html, format_number, role_badge

router = Router(name="stores")
logger = structlog.get_logger(__name__)

# Menu button texts that should cancel FSM if sent while in a state
_MENU_TEXTS = {
    MenuText.STORES,
    MenuText.ADD_STORE,
    MenuText.LAST_REPORT,
    MenuText.SETTINGS,
    MenuText.SUBSCRIPTION,
    MenuText.HELP,
}

_SCHEDULE_NAMES = {
    "manual": "Вручную",
    "daily": "Ежедневно",
    "weekly": "Еженедельно",
}


def _stores_list_text(stores: list, limits) -> str:
    """Unified header text for the stores list screen."""
    if not stores:
        return (
            "🏪 <b>Мои магазины</b>\n\n"
            "У вас пока нет добавленных магазинов.\n"
            "Добавьте первый магазин, чтобы начать аудит:"
        )
    return (
        f"🏪 <b>Мои магазины</b>\n\n"
        f"Добавлено: <b>{len(stores)}</b> / {limits.max_stores}"
    )


# ─────────────────────────────────────────────────────────────────────────────
# Noop (pagination counter button)
# ─────────────────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery) -> None:
    await callback.answer()


# ─────────────────────────────────────────────────────────────────────────────
# Stores list
# ─────────────────────────────────────────────────────────────────────────────

@router.message(Command("stores"))
@router.message(F.text == MenuText.STORES)
async def cmd_stores(
    message: Message,
    user: User,
    session,
    state: FSMContext,
) -> None:
    await state.clear()

    svc = StoreService(session)
    stores = await svc.get_user_stores(user.id)
    limits = get_limits(user.role)

    await message.answer(
        _stores_list_text(stores, limits),
        reply_markup=stores_list_keyboard(stores, page=1),
    )


@router.callback_query(F.data == "stores_back")
async def cb_stores_back(callback: CallbackQuery, user: User, session) -> None:
    svc = StoreService(session)
    stores = await svc.get_user_stores(user.id)
    limits = get_limits(user.role)

    await callback.message.edit_text(
        _stores_list_text(stores, limits),
        reply_markup=stores_list_keyboard(stores, page=1),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("stores_page:"))
async def cb_stores_page(callback: CallbackQuery, user: User, session) -> None:
    try:
        page = int(callback.data.split(":")[1])
    except (IndexError, ValueError):
        await callback.answer()
        return

    svc = StoreService(session)
    stores = await svc.get_user_stores(user.id)
    limits = get_limits(user.role)

    await callback.message.edit_text(
        _stores_list_text(stores, limits),
        reply_markup=stores_list_keyboard(stores, page=page),
    )
    await callback.answer()


# ─────────────────────────────────────────────────────────────────────────────
# Add store FSM
# ─────────────────────────────────────────────────────────────────────────────

@router.message(F.text == MenuText.ADD_STORE)
@router.callback_query(F.data == "add_store")
async def start_add_store(
    event: Message | CallbackQuery,
    user: User,
    session,
    state: FSMContext,
) -> None:
    limits = get_limits(user.role)
    svc = StoreService(session)
    current_count = await svc.count_user_stores(user.id)

    if current_count >= limits.max_stores:
        plan = role_badge(user.role)
        limit_text = (
            f"❌ <b>Лимит магазинов достигнут</b>\n\n"
            f"На тарифе {plan} доступно "
            f"<b>{limits.max_stores}</b> "
            f"{'магазин' if limits.max_stores == 1 else 'магазинов'}.\n\n"
            "Перейдите на Pro или Agency для добавления большего числа магазинов.\n"
            "/subscription"
        )
        if isinstance(event, CallbackQuery):
            await event.answer(limit_text[:200], show_alert=True)
        else:
            await event.answer(limit_text)
        return

    await state.set_state(AddStoreStates.waiting_for_url)

    prompt = (
        "➕ <b>Добавить магазин</b>\n\n"
        "Пришлите URL главной страницы вашего магазина.\n\n"
        "<b>Примеры:</b>\n"
        "• <code>https://myshop.ru</code>\n"
        "• <code>https://store.myshopify.com</code>\n"
        "• <code>https://myshop.tilda.ws</code>\n\n"
        "Бот автоматически найдёт sitemap.xml и проверит доступность."
    )

    if isinstance(event, CallbackQuery):
        await event.message.answer(prompt)
        await event.answer()
    else:
        await event.answer(prompt)


@router.message(
    StateFilter(AddStoreStates.waiting_for_url),
)
async def process_store_url(
    message: Message,
    state: FSMContext,
) -> None:
    text = message.text.strip() if message.text else ""

    # Allow user to escape FSM via menu buttons or commands
    if text in _MENU_TEXTS:
        await state.clear()
        await message.answer(
            "Добавление магазина отменено.",
            reply_markup=main_menu_keyboard(),
        )
        return

    if not text:
        await message.answer("Пришлите URL сайта текстовым сообщением.")
        return

    check_msg = await message.answer("🔍 Проверяю доступность сайта…")
    result = await validate_store_url(text)

    if not result.success:
        await check_msg.edit_text(
            f"{result.error}\n\n"
            "Попробуйте ещё раз или нажмите /menu для выхода."
        )
        return

    # Persist validated data for the confirm callback
    await state.update_data(
        validated_url=result.normalized_url,
        domain=result.domain,
        sitemap_url=result.sitemap_url,
    )

    if result.sitemap_url:
        await check_msg.edit_text(
            f"✅ <b>Сайт доступен!</b>\n\n"
            f"🌐 URL: <code>{escape_html(result.normalized_url)}</code>\n"
            f"🗺 Sitemap: <code>{escape_html(result.sitemap_url)}</code>\n\n"
            "Добавить этот магазин?",
            reply_markup=sitemap_found_keyboard(),
        )
    else:
        await check_msg.edit_text(
            f"✅ <b>Сайт доступен!</b>\n\n"
            f"🌐 URL: <code>{escape_html(result.normalized_url)}</code>\n\n"
            "⚠️ <b>Sitemap.xml не найден автоматически.</b>\n\n"
            "Sitemap необходим для сканирования товаров. "
            "Укажите его вручную или добавьте магазин без него.",
            reply_markup=sitemap_not_found_keyboard(),
        )


@router.callback_query(
    F.data == "sitemap_provide",
    StateFilter(AddStoreStates.waiting_for_url),
)
async def cb_sitemap_provide(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddStoreStates.waiting_for_sitemap)
    await callback.message.edit_text(
        "🗺 <b>Укажите URL sitemap.xml</b>\n\n"
        "Пришлите адрес файла sitemap вашего магазина.\n\n"
        "<b>Обычные адреса:</b>\n"
        "• <code>https://myshop.ru/sitemap.xml</code>\n"
        "• <code>https://myshop.ru/sitemap_index.xml</code>",
        reply_markup=cancel_keyboard(),
    )
    await callback.answer()


@router.message(StateFilter(AddStoreStates.waiting_for_sitemap))
async def process_manual_sitemap(message: Message, state: FSMContext) -> None:
    text = message.text.strip() if message.text else ""

    if text in _MENU_TEXTS:
        await state.clear()
        await message.answer("Добавление магазина отменено.", reply_markup=main_menu_keyboard())
        return

    if not text:
        await message.answer("Пришлите URL sitemap.xml текстовым сообщением.")
        return

    check_msg = await message.answer("🔍 Проверяю sitemap…")
    is_valid, error, normalized = await validate_sitemap_url(text)

    if not is_valid:
        await check_msg.edit_text(
            f"{error}\n\nПопробуйте ещё раз или нажмите /menu для выхода."
        )
        return

    await state.update_data(sitemap_url=normalized)
    data = await state.get_data()

    await check_msg.edit_text(
        f"✅ <b>Sitemap доступен!</b>\n\n"
        f"🌐 URL: <code>{escape_html(data.get('validated_url', ''))}</code>\n"
        f"🗺 Sitemap: <code>{escape_html(normalized or '')}</code>\n\n"
        "Добавить этот магазин?",
        reply_markup=sitemap_found_keyboard(),
    )


@router.callback_query(
    F.data == "sitemap_confirm",
    StateFilter(AddStoreStates.waiting_for_url, AddStoreStates.waiting_for_sitemap),
)
async def cb_sitemap_confirm(
    callback: CallbackQuery,
    user: User,
    state: FSMContext,
    session,
) -> None:
    data = await state.get_data()
    validated_url: str = data.get("validated_url", "")
    domain: str = data.get("domain", "Unknown")
    sitemap_url: str | None = data.get("sitemap_url")

    await state.clear()

    svc = StoreService(session)
    store = await svc.create_store(
        user_id=user.id,
        url=validated_url,
        sitemap_url=sitemap_url,
        name=domain,
    )

    sitemap_line = (
        f"\n🗺 Sitemap: <code>{escape_html(sitemap_url)}</code>"
        if sitemap_url
        else "\n⚠️ Sitemap не указан"
    )

    await callback.message.edit_text(
        f"✅ <b>Магазин добавлен!</b>\n\n"
        f"🏪 {escape_html(store.name)}\n"
        f"🌐 <code>{escape_html(store.url)}</code>"
        f"{sitemap_line}\n\n"
        "Запустите первый аудит, чтобы проверить каталог 👇",
        reply_markup=store_screen_keyboard(store.id, has_audits=False),
    )
    await callback.answer("✅ Магазин добавлен!")
    logger.info("store_created", user_id=user.id, store_id=store.id, domain=domain)


@router.callback_query(F.data == "cancel_add_store")
async def cb_cancel_add_store(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("❌ Добавление магазина отменено.")
    await callback.answer()


# ─────────────────────────────────────────────────────────────────────────────
# Store screen
# ─────────────────────────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("store:"))
async def show_store(callback: CallbackQuery, user: User, session) -> None:
    try:
        store_id = int(callback.data.split(":")[1])
    except (IndexError, ValueError):
        await callback.answer("Неверный запрос.", show_alert=True)
        return

    svc = StoreService(session)
    store = await svc.get_by_id(store_id, user.id)

    if not store:
        await callback.answer("❌ Магазин не найден.", show_alert=True)
        return

    last_audit = await svc.get_last_audit_summary(store_id)

    lines = [
        f"🏪 <b>{escape_html(store.name)}</b>",
        f"🌐 {escape_html(store.url)}",
        "",
    ]

    # Products count
    if store.products_count:
        lines.append(f"📦 Товаров: <b>{format_number(store.products_count)}</b>")
    else:
        lines.append("📦 Товаров: —")

    # Last audit info
    if last_audit:
        date_str = (
            last_audit.started_at.strftime("%d.%m.%Y %H:%M")
            if last_audit.started_at
            else "—"
        )
        lines.append(f"🕐 Последний аудит: {date_str}")

        with_issues = last_audit.products_with_issues or 0
        total = last_audit.products_total or 1
        issues_pct = with_issues / total * 100

        if last_audit.issues_count:
            urgency = "🔴" if issues_pct > 10 else "⚠️"
            lines.append(f"{urgency} Ошибок: {last_audit.issues_count}")
        else:
            lines.append("✅ Ошибок не найдено")
    else:
        lines.append("🕐 Аудитов ещё не было")

    # Schedule
    if store.audit_schedule != "manual":
        sched = _SCHEDULE_NAMES.get(store.audit_schedule, store.audit_schedule)
        lines.append(f"🕒 Расписание: {sched}")

    await callback.message.edit_text(
        "\n".join(lines),
        reply_markup=store_screen_keyboard(store.id, has_audits=last_audit is not None),
    )
    await callback.answer()


# ─────────────────────────────────────────────────────────────────────────────
# Rename store
# ─────────────────────────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("store_rename:"))
async def cb_store_rename_start(
    callback: CallbackQuery,
    user: User,
    session,
    state: FSMContext,
) -> None:
    try:
        store_id = int(callback.data.split(":")[1])
    except (IndexError, ValueError):
        await callback.answer()
        return

    svc = StoreService(session)
    store = await svc.get_by_id(store_id, user.id)

    if not store:
        await callback.answer("❌ Магазин не найден.", show_alert=True)
        return

    await state.set_state(EditStoreStates.waiting_for_new_name)
    await state.update_data(rename_store_id=store_id)

    await callback.message.answer(
        f"✏️ <b>Переименование магазина</b>\n\n"
        f"Текущее имя: <b>{escape_html(store.name)}</b>\n\n"
        "Пришлите новое имя (до 128 символов):",
        reply_markup=cancel_rename_keyboard(store_id),
    )
    await callback.answer()


@router.message(StateFilter(EditStoreStates.waiting_for_new_name))
async def process_store_rename(
    message: Message,
    user: User,
    state: FSMContext,
    session,
) -> None:
    new_name = message.text.strip() if message.text else ""

    if new_name in _MENU_TEXTS:
        await state.clear()
        await message.answer("Переименование отменено.", reply_markup=main_menu_keyboard())
        return

    if not new_name:
        await message.answer("Пришлите новое имя текстовым сообщением.")
        return

    if len(new_name) > 128:
        await message.answer("❌ Имя слишком длинное. Максимум 128 символов.")
        return

    data = await state.get_data()
    store_id: int | None = data.get("rename_store_id")

    if not store_id:
        await state.clear()
        await message.answer("❌ Ошибка сессии. Попробуйте снова.")
        return

    svc = StoreService(session)
    await svc.rename_store(store_id, user.id, new_name)
    await session.commit()
    await state.clear()

    await message.answer(
        f"✅ Магазин переименован в <b>{escape_html(new_name)}</b>.",
        reply_markup=store_screen_keyboard(store_id),
    )
    logger.info("store_renamed", user_id=user.id, store_id=store_id, new_name=new_name)


# ─────────────────────────────────────────────────────────────────────────────
# Delete store
# ─────────────────────────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("store_delete:"))
async def cb_store_delete_start(
    callback: CallbackQuery,
    user: User,
    session,
) -> None:
    try:
        store_id = int(callback.data.split(":")[1])
    except (IndexError, ValueError):
        await callback.answer()
        return

    svc = StoreService(session)
    store = await svc.get_by_id(store_id, user.id)

    if not store:
        await callback.answer("❌ Магазин не найден.", show_alert=True)
        return

    await callback.message.edit_text(
        f"🗑 <b>Удаление магазина</b>\n\n"
        f"Вы уверены, что хотите удалить <b>{escape_html(store.name)}</b>?\n\n"
        "⚠️ Все данные об аудитах и товарах будут удалены безвозвратно.",
        reply_markup=delete_confirm_keyboard(store_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("store_delete_confirm:"))
async def cb_store_delete_execute(
    callback: CallbackQuery,
    user: User,
    session,
) -> None:
    try:
        store_id = int(callback.data.split(":")[1])
    except (IndexError, ValueError):
        await callback.answer()
        return

    svc = StoreService(session)
    store = await svc.get_by_id(store_id, user.id)

    if not store:
        await callback.answer("❌ Магазин не найден.", show_alert=True)
        return

    store_name = store.name
    await svc.delete_store(store_id, user.id)
    logger.info("store_deleted", user_id=user.id, store_id=store_id)

    # Show result then updated list
    await callback.message.edit_text(
        f"✅ Магазин <b>{escape_html(store_name)}</b> удалён."
    )
    await callback.answer("✅ Удалено")

    stores = await svc.get_user_stores(user.id)
    limits = get_limits(user.role)
    await callback.message.answer(
        _stores_list_text(stores, limits),
        reply_markup=stores_list_keyboard(stores, page=1),
    )


# ─────────────────────────────────────────────────────────────────────────────
# Audit rules
# ─────────────────────────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("store_rules:"))
async def cb_audit_rules(callback: CallbackQuery, user: User, session) -> None:
    try:
        store_id = int(callback.data.split(":")[1])
    except (IndexError, ValueError):
        await callback.answer()
        return

    svc = StoreService(session)
    store = await svc.get_by_id(store_id, user.id)

    if not store:
        await callback.answer("❌ Магазин не найден.", show_alert=True)
        return

    rules = await svc.get_audit_rules_dict(store_id)

    await callback.message.edit_text(
        f"⚙️ <b>Правила проверок</b>\n"
        f"Магазин: {escape_html(store.name)}\n\n"
        "Нажмите на проверку, чтобы включить или отключить её:",
        reply_markup=audit_rules_keyboard(store_id, rules),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("store_rule_toggle:"))
async def cb_toggle_rule(callback: CallbackQuery, user: User, session) -> None:
    parts = callback.data.split(":")
    try:
        store_id = int(parts[1])
        rule_type = parts[2]
    except (IndexError, ValueError):
        await callback.answer()
        return

    svc = StoreService(session)
    store = await svc.get_by_id(store_id, user.id)

    if not store:
        await callback.answer("❌ Магазин не найден.", show_alert=True)
        return

    new_state = await svc.toggle_audit_rule(store_id, rule_type)
    await session.commit()
    rules = await svc.get_audit_rules_dict(store_id)

    state_label = "включена ✅" if new_state else "отключена ❌"
    await callback.answer(f"Проверка {state_label}")

    await callback.message.edit_text(
        f"⚙️ <b>Правила проверок</b>\n"
        f"Магазин: {escape_html(store.name)}\n\n"
        "Нажмите на проверку, чтобы включить или отключить её:",
        reply_markup=audit_rules_keyboard(store_id, rules),
    )


# ─────────────────────────────────────────────────────────────────────────────
# Schedule
# ─────────────────────────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("store_schedule:"))
async def cb_store_schedule(callback: CallbackQuery, user: User, session) -> None:
    try:
        store_id = int(callback.data.split(":")[1])
    except (IndexError, ValueError):
        await callback.answer()
        return

    svc = StoreService(session)
    store = await svc.get_by_id(store_id, user.id)

    if not store:
        await callback.answer("❌ Магазин не найден.", show_alert=True)
        return

    limits = get_limits(user.role)
    if not limits.can_schedule:
        await callback.answer(
            "⚡️ Расписание доступно на тарифе Pro и выше.\n"
            "Используйте /subscription для апгрейда.",
            show_alert=True,
        )
        return

    current_name = _SCHEDULE_NAMES.get(store.audit_schedule, store.audit_schedule)

    await callback.message.edit_text(
        f"🕒 <b>Расписание аудита</b>\n"
        f"Магазин: {escape_html(store.name)}\n\n"
        f"Текущее расписание: <b>{current_name}</b>\n\n"
        "При обнаружении новых ошибок бот пришлёт уведомление.\n"
        "Если ошибок >10% товаров — отчёт помечается как срочный 🔴",
        reply_markup=schedule_keyboard(store_id, store.audit_schedule),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("store_schedule_set:"))
async def cb_set_schedule(callback: CallbackQuery, user: User, session) -> None:
    parts = callback.data.split(":")
    try:
        store_id = int(parts[1])
        schedule = parts[2]
    except (IndexError, ValueError):
        await callback.answer()
        return

    allowed = {"manual", "daily", "weekly"}
    if schedule not in allowed:
        await callback.answer("Неверное расписание.", show_alert=True)
        return

    svc = StoreService(session)
    store = await svc.get_by_id(store_id, user.id)

    if not store:
        await callback.answer("❌ Магазин не найден.", show_alert=True)
        return

    await svc.set_schedule(store_id, schedule)
    await session.commit()
    name = _SCHEDULE_NAMES.get(schedule, schedule)
    await callback.answer(f"✅ Расписание: {name}")

    await callback.message.edit_text(
        f"🕒 <b>Расписание аудита</b>\n"
        f"Магазин: {escape_html(store.name)}\n\n"
        f"Текущее расписание: <b>{name}</b>",
        reply_markup=schedule_keyboard(store_id, schedule),
    )


# ─────────────────────────────────────────────────────────────────────────────
# Audit dispatch (Step 5)
# ─────────────────────────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("store_audit:"))
async def cb_run_audit(
    callback: CallbackQuery,
    user: User,
    session: AsyncSession,
) -> None:
    """Create a pending Audit row and dispatch the Celery task."""
    from src.tasks.audit_task import run_audit_task

    store_id = int(callback.data.split(":")[1])

    # Tariff check
    audit_svc = AuditService(session)
    audits_this_month = await audit_svc.count_user_audits_this_month(user.id)
    limits = get_limits(user.role)
    if limits.max_audits_per_month and audits_this_month >= limits.max_audits_per_month:
        await callback.answer(
            f"⛔ Лимит аудитов на этот месяц исчерпан "
            f"({limits.max_audits_per_month} аудитов).\n"
            "Перейдите на Pro для безлимитных аудитов.",
            show_alert=True,
        )
        return

    # Verify store belongs to user
    store_svc = StoreService(session)
    store = await store_svc.get_by_id(store_id, user.id)
    if store is None:
        await callback.answer("Магазин не найден.", show_alert=True)
        return

    if not store.sitemap_url:
        await callback.answer(
            "❌ Для этого магазина не указан sitemap.\n"
            "Добавьте sitemap URL в настройках магазина.",
            show_alert=True,
        )
        return

    # Create pending audit row
    audit = await audit_svc.create_pending(store_id=store_id, user_id=user.id)
    await session.commit()

    # Dispatch Celery task (non-blocking)
    run_audit_task.delay(
        audit_id=audit.id,
        user_telegram_id=callback.from_user.id,
    )

    logger.info(
        "audit_dispatched",
        audit_id=audit.id,
        store_id=store_id,
        user_id=user.id,
    )

    await callback.answer()
    await callback.message.answer(
        f"🚀 Аудит магазина <b>{escape_html(store.name)}</b> поставлен в очередь!\n"
        "Вы получите уведомление, когда он завершится.",
        parse_mode="HTML",
    )


# store_report:{store_id} callbacks are handled by src/bot/handlers/reports.py
