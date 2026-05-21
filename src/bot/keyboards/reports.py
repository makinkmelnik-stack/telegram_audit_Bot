"""
Keyboards for the report flow.

Callback data classes use aiogram CallbackData for compact, type-safe encoding.
All serialised strings fit within Telegram's 64-byte callback_data limit.
"""
from __future__ import annotations

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.db.models.issue import ISSUE_TYPE_LABELS, ISSUE_TYPE_SEVERITY
from src.utils.report_formatter import _SEVERITY_ICON, _sorted_issue_types

# ── Callback data classes ─────────────────────────────────────────────────────

class ReportOverviewCB(CallbackData, prefix="rp_ov"):
    store_id: int


class ReportCategoryCB(CallbackData, prefix="rp_cat"):
    audit_id: int
    itype: str      # one of ISSUE_TYPES
    page: int


class ReportIssueCB(CallbackData, prefix="rp_iss"):
    issue_id: int
    audit_id: int
    itype: str
    page: int       # the category page to return to


class ReportStatusCB(CallbackData, prefix="rp_st"):
    issue_id: int
    new_status: str  # "fixed" | "ignored"
    audit_id: int
    itype: str
    page: int


class ReportExportCB(CallbackData, prefix="rp_exp"):
    audit_id: int
    store_id: int


# ── Keyboard builders ─────────────────────────────────────────────────────────

def report_overview_keyboard(
    store_id: int,
    audit_id: int,
    counts_by_type: dict[str, int],
) -> InlineKeyboardMarkup:
    """
    Overview keyboard: one button per issue category (with count),
    plus export and back buttons.
    """
    builder = InlineKeyboardBuilder()

    # Category buttons — sorted by severity
    for itype in _sorted_issue_types(counts_by_type):
        count = counts_by_type.get(itype, 0)
        if count == 0:
            continue
        label = ISSUE_TYPE_LABELS.get(itype, itype)
        sev = ISSUE_TYPE_SEVERITY.get(itype, "info")
        icon = _SEVERITY_ICON[sev]
        builder.button(
            text=f"{icon} {label} ({count})",
            callback_data=ReportCategoryCB(audit_id=audit_id, itype=itype, page=1),
        )

    builder.adjust(1)  # one per row for readability

    # Export button
    if counts_by_type:
        builder.row()
        builder.button(
            text="📤 Экспорт CSV",
            callback_data=ReportExportCB(audit_id=audit_id, store_id=store_id),
        )

    # Back to store
    builder.row()
    builder.button(text="🔙 К магазину", callback_data=f"store:{store_id}")

    return builder.as_markup()


def report_category_keyboard(
    audit_id: int,
    itype: str,
    issues: list,           # list of Issue (with product loaded)
    page: int,
    total_pages: int,
    has_prev: bool,
    has_next: bool,
    store_id: int,
) -> InlineKeyboardMarkup:
    """
    Category keyboard: one button per issue item on the page + pagination + back.
    """
    builder = InlineKeyboardBuilder()

    # Issue item buttons
    offset = (page - 1) * 5
    for i, issue in enumerate(issues, start=1):
        product = issue.product
        display = ""
        if product and product.title:
            from src.utils.text_formatting import truncate
            display = truncate(product.title, 40)
        elif product:
            from src.utils.report_formatter import _url_stub
            display = _url_stub(product.url)
        else:
            display = f"Товар #{issue.product_id}"

        builder.button(
            text=f"{offset + i}. {display}",
            callback_data=ReportIssueCB(
                issue_id=issue.id,
                audit_id=audit_id,
                itype=itype,
                page=page,
            ),
        )
    builder.adjust(1)

    # Pagination row
    nav: list[tuple[str, str]] = []
    if has_prev:
        nav.append(("◀️", ReportCategoryCB(audit_id=audit_id, itype=itype, page=page - 1).pack()))
    nav.append((f"{page}/{total_pages}", "noop"))
    if has_next:
        nav.append(("▶️", ReportCategoryCB(audit_id=audit_id, itype=itype, page=page + 1).pack()))

    if total_pages > 1:
        builder.row()
        for text, cbd in nav:
            builder.button(text=text, callback_data=cbd)
        builder.adjust(*([1] * len(issues)), len(nav))

    # Back to overview
    builder.row()
    builder.button(
        text="🔙 К отчёту",
        callback_data=ReportOverviewCB(store_id=store_id),
    )

    return builder.as_markup()


def report_issue_keyboard(
    issue_id: int,
    audit_id: int,
    itype: str,
    page: int,
    current_status: str,
) -> InlineKeyboardMarkup:
    """
    Issue detail keyboard: mark-fixed / ignore buttons + back.
    """
    builder = InlineKeyboardBuilder()

    if current_status != "fixed":
        builder.button(
            text="✅ Пометить исправленным",
            callback_data=ReportStatusCB(
                issue_id=issue_id,
                new_status="fixed",
                audit_id=audit_id,
                itype=itype,
                page=page,
            ),
        )
    if current_status != "ignored":
        builder.button(
            text="🙈 Игнорировать",
            callback_data=ReportStatusCB(
                issue_id=issue_id,
                new_status="ignored",
                audit_id=audit_id,
                itype=itype,
                page=page,
            ),
        )
    if current_status in ("fixed", "ignored"):
        builder.button(
            text="🔓 Открыть снова",
            callback_data=ReportStatusCB(
                issue_id=issue_id,
                new_status="open",
                audit_id=audit_id,
                itype=itype,
                page=page,
            ),
        )

    builder.adjust(1)
    builder.row()
    builder.button(
        text="🔙 Назад к списку",
        callback_data=ReportCategoryCB(audit_id=audit_id, itype=itype, page=page),
    )

    return builder.as_markup()
