"""
Report handlers — Step 6.

Flow:
  store_report:{store_id}  →  overview
  rp_ov:{store_id}         →  overview (back button target)
  rp_cat:{…}               →  paginated issue list per type
  rp_iss:{…}               →  single issue detail
  rp_st:{…}                →  mark fixed / ignore / reopen
  rp_exp:{…}               →  send CSV file
"""
from __future__ import annotations

import structlog
from aiogram import Bot, F, Router
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from src.bot.keyboards.reports import (
    ReportCategoryCB,
    ReportExportCB,
    ReportIssueCB,
    ReportOverviewCB,
    ReportStatusCB,
    report_category_keyboard,
    report_issue_keyboard,
    report_overview_keyboard,
)
from src.bot.keyboards.main_menu import MenuText
from src.db.models.audit import Audit
from src.db.models.issue import Issue
from src.db.models.product import Product
from src.db.models.store import Store
from src.db.models.user import User
from src.services.audit_service import AuditService
from src.services.store_service import StoreService
from src.utils.csv_export import csv_filename, generate_audit_csv
from src.utils.report_formatter import (
    format_audit_overview,
    format_audit_running,
    format_category_header,
    format_issue_detail,
    format_issue_row,
    format_no_audits,
)

router = Router(name="reports")
logger = structlog.get_logger(__name__)

_PAGE_SIZE = 5


# ── Entry point from store screen ─────────────────────────────────────────────

@router.callback_query(F.data.startswith("store_report:"))
async def cb_store_report_entry(
    callback: CallbackQuery,
    user: User,
    session: AsyncSession,
) -> None:
    """Triggered by '📋 Последний отчёт' button on the store screen."""
    try:
        store_id = int(callback.data.split(":")[1])
    except (IndexError, ValueError):
        await callback.answer("Неверный запрос.", show_alert=True)
        return
    await _show_overview(callback, user, session, store_id)


# ── Entry point from ReplyKeyboard '📋 Последний отчёт' ─────────────────────

@router.message(F.text == MenuText.LAST_REPORT)
async def msg_last_report(
    message: Message,
    user: User,
    session: AsyncSession,
) -> None:
    """Triggered by the '📋 Последний отчёт' main-menu button."""
    svc = StoreService(session)
    store = await svc.get_last_active_store(user.id)

    if store is None:
        await message.answer(
            "📊 <b>Последний отчёт</b>\n\n"
            "У вас нет добавленных магазинов.\n"
            "Используйте <b>➕ Добавить магазин</b>.",
            parse_mode="HTML",
        )
        return

    await _show_overview_message(message, user, session, store.id)


# ── Overview (callback) ───────────────────────────────────────────────────────

@router.callback_query(ReportOverviewCB.filter())
async def cb_report_overview(
    callback: CallbackQuery,
    callback_data: ReportOverviewCB,
    user: User,
    session: AsyncSession,
) -> None:
    await _show_overview(callback, user, session, callback_data.store_id)


# ── Category list ─────────────────────────────────────────────────────────────

@router.callback_query(ReportCategoryCB.filter())
async def cb_report_category(
    callback: CallbackQuery,
    callback_data: ReportCategoryCB,
    user: User,
    session: AsyncSession,
) -> None:
    audit_id = callback_data.audit_id
    itype = callback_data.itype
    page = max(1, callback_data.page)

    # Verify audit belongs to user
    audit = await _get_user_audit(session, audit_id, user.id)
    if audit is None:
        await callback.answer("Аудит не найден.", show_alert=True)
        return

    audit_svc = AuditService(session)
    total = await audit_svc.count_issues(audit_id, issue_type=itype)
    total_pages = max(1, (total + _PAGE_SIZE - 1) // _PAGE_SIZE)
    page = min(page, total_pages)
    offset = (page - 1) * _PAGE_SIZE

    issues = await _get_issues_with_products(session, audit_id, itype, _PAGE_SIZE, offset)

    rows: list[str] = [format_category_header(itype, total, page, total_pages)]
    for i, issue in enumerate(issues, start=offset + 1):
        product = issue.product
        rows.append(
            format_issue_row(
                n=i,
                product_url=product.url if product else "",
                product_title=product.title if product else None,
                message=issue.message or "",
            )
        )

    text = "\n\n".join(rows)

    kb = report_category_keyboard(
        audit_id=audit_id,
        itype=itype,
        issues=issues,
        page=page,
        total_pages=total_pages,
        has_prev=page > 1,
        has_next=page < total_pages,
        store_id=audit.store_id,
    )

    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


# ── Issue detail ──────────────────────────────────────────────────────────────

@router.callback_query(ReportIssueCB.filter())
async def cb_report_issue(
    callback: CallbackQuery,
    callback_data: ReportIssueCB,
    user: User,
    session: AsyncSession,
) -> None:
    issue_id = callback_data.issue_id
    audit_id = callback_data.audit_id
    itype = callback_data.itype
    page = callback_data.page

    result = await session.execute(
        select(Issue)
        .options(joinedload(Issue.product))
        .where(Issue.id == issue_id)
    )
    issue = result.unique().scalar_one_or_none()

    if issue is None:
        await callback.answer("Проблема не найдена.", show_alert=True)
        return

    # Security: confirm audit belongs to user
    audit = await _get_user_audit(session, audit_id, user.id)
    if audit is None:
        await callback.answer("Доступ запрещён.", show_alert=True)
        return

    product: Product | None = issue.product
    text = format_issue_detail(
        itype=issue.type,
        product_url=product.url if product else "",
        product_title=product.title if product else None,
        message=issue.message or "",
        status=issue.status,
    )

    kb = report_issue_keyboard(
        issue_id=issue_id,
        audit_id=audit_id,
        itype=itype,
        page=page,
        current_status=issue.status,
    )

    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


# ── Set issue status ──────────────────────────────────────────────────────────

@router.callback_query(ReportStatusCB.filter())
async def cb_report_set_status(
    callback: CallbackQuery,
    callback_data: ReportStatusCB,
    user: User,
    session: AsyncSession,
) -> None:
    issue_id = callback_data.issue_id
    new_status = callback_data.new_status
    audit_id = callback_data.audit_id
    itype = callback_data.itype
    page = callback_data.page

    # Security check
    audit = await _get_user_audit(session, audit_id, user.id)
    if audit is None:
        await callback.answer("Доступ запрещён.", show_alert=True)
        return

    audit_svc = AuditService(session)
    found = await audit_svc.set_issue_status(issue_id, new_status)
    if not found:
        await callback.answer("Проблема не найдена.", show_alert=True)
        return

    await session.commit()

    status_labels = {
        "fixed": "✅ Помечено как исправленное",
        "ignored": "🙈 Проблема проигнорирована",
        "open": "🔓 Статус сброшен",
    }
    await callback.answer(status_labels.get(new_status, "Статус обновлён"))

    # Refresh issue detail view
    result = await session.execute(
        select(Issue)
        .options(joinedload(Issue.product))
        .where(Issue.id == issue_id)
    )
    issue = result.unique().scalar_one_or_none()
    if issue is None:
        return

    product = issue.product
    text = format_issue_detail(
        itype=issue.type,
        product_url=product.url if product else "",
        product_title=product.title if product else None,
        message=issue.message or "",
        status=issue.status,
    )
    kb = report_issue_keyboard(
        issue_id=issue_id,
        audit_id=audit_id,
        itype=itype,
        page=page,
        current_status=issue.status,
    )
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")


# ── CSV export ────────────────────────────────────────────────────────────────

@router.callback_query(ReportExportCB.filter())
async def cb_report_export(
    callback: CallbackQuery,
    callback_data: ReportExportCB,
    user: User,
    session: AsyncSession,
    bot: Bot,
) -> None:
    audit_id = callback_data.audit_id
    store_id = callback_data.store_id

    # Security check
    audit = await _get_user_audit(session, audit_id, user.id)
    if audit is None:
        await callback.answer("Аудит не найден.", show_alert=True)
        return

    await callback.answer("⏳ Генерирую CSV…")

    store = await session.get(Store, store_id)
    store_name = store.name if store else f"store_{store_id}"

    try:
        csv_bytes = await generate_audit_csv(session, audit_id, store_name)
        filename = csv_filename(store_name, audit_id)

        await bot.send_document(
            chat_id=callback.from_user.id,
            document=BufferedInputFile(csv_bytes, filename=filename),
            caption=(
                f"📤 Экспорт аудита #{audit_id}\n"
                f"Магазин: <b>{store_name}</b>\n"
                f"Только открытые проблемы."
            ),
            parse_mode="HTML",
        )
    except Exception as exc:
        logger.warning("csv_export_error", audit_id=audit_id, error=str(exc))
        await callback.message.answer(
            "❌ Не удалось сгенерировать CSV. Попробуйте позже."
        )


# ── Shared helpers ────────────────────────────────────────────────────────────

async def _load_overview_data(
    session: AsyncSession,
    user_id: int,
    store_id: int,
) -> tuple | None:
    """
    Shared data-loading for both overview entry points (callback and message).

    Returns (store, text, keyboard) on success, or None if the store is not found.
    When the store exists but has no audit or an in-progress audit, the returned
    text/keyboard reflect that state correctly.
    """
    store_svc = StoreService(session)
    store = await store_svc.get_by_id(store_id, user_id)
    if store is None:
        return None

    audit_svc = AuditService(session)
    audit = await audit_svc.get_last_for_store(store_id)

    if audit is None:
        return store, format_no_audits(store.name), _back_to_store_kb(store_id)

    if audit.status in ("pending", "running"):
        return store, format_audit_running(store.name), _back_to_store_kb(store_id)

    counts = await audit_svc.count_by_type(audit.id)
    text = format_audit_overview(store.name, audit, counts)
    kb = report_overview_keyboard(store_id, audit.id, counts)
    return store, text, kb


async def _show_overview(
    callback: CallbackQuery,
    user: User,
    session: AsyncSession,
    store_id: int,
) -> None:
    """Load latest audit for store and render overview, editing current message."""
    result = await _load_overview_data(session, user.id, store_id)
    if result is None:
        await callback.answer("Магазин не найден.", show_alert=True)
        return
    _store, text, kb = result
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    await callback.answer()


async def _show_overview_message(
    message: Message,
    user: User,
    session: AsyncSession,
    store_id: int,
) -> None:
    """Same as _show_overview but sends a new message (used for ReplyKeyboard entry)."""
    result = await _load_overview_data(session, user.id, store_id)
    if result is None:
        await message.answer("Магазин не найден.")
        return
    _store, text, kb = result
    await message.answer(text, reply_markup=kb, parse_mode="HTML")


async def _get_user_audit(
    session: AsyncSession,
    audit_id: int,
    user_id: int,
) -> Audit | None:
    """Load audit only if it belongs to this user."""
    result = await session.execute(
        select(Audit).where(Audit.id == audit_id, Audit.user_id == user_id)
    )
    return result.scalar_one_or_none()


async def _get_issues_with_products(
    session: AsyncSession,
    audit_id: int,
    itype: str,
    limit: int,
    offset: int,
) -> list[Issue]:
    result = await session.execute(
        select(Issue)
        .options(joinedload(Issue.product))
        .where(Issue.audit_id == audit_id, Issue.type == itype, Issue.status == "open")
        .order_by(Issue.id)
        .limit(limit)
        .offset(offset)
    )
    return list(result.unique().scalars().all())


def _back_to_store_kb(store_id: int):
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    builder = InlineKeyboardBuilder()
    builder.button(text="🔙 К магазину", callback_data=f"store:{store_id}")
    return builder.as_markup()
