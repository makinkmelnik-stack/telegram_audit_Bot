from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from src.db.models.audit_rule import ISSUE_TYPE_LABELS
from src.db.models.store import Store


# ── Store list ────────────────────────────────────────────────────────────────

def stores_list_keyboard(
    stores: list[Store],
    page: int = 1,
    page_size: int = 8,
) -> InlineKeyboardMarkup:
    total = len(stores)
    total_pages = max(1, (total + page_size - 1) // page_size)
    page = max(1, min(page, total_pages))
    start = (page - 1) * page_size
    page_stores = stores[start : start + page_size]

    keyboard: list[list[InlineKeyboardButton]] = []

    for store in page_stores:
        keyboard.append([
            InlineKeyboardButton(
                text=f"🏪 {store.name}",
                callback_data=f"store:{store.id}",
            )
        ])

    if total_pages > 1:
        nav_row: list[InlineKeyboardButton] = []
        if page > 1:
            nav_row.append(
                InlineKeyboardButton(text="◀️", callback_data=f"stores_page:{page - 1}")
            )
        nav_row.append(
            InlineKeyboardButton(text=f"{page}/{total_pages}", callback_data="noop")
        )
        if page < total_pages:
            nav_row.append(
                InlineKeyboardButton(text="▶️", callback_data=f"stores_page:{page + 1}")
            )
        keyboard.append(nav_row)

    keyboard.append([
        InlineKeyboardButton(text="➕ Добавить магазин", callback_data="add_store")
    ])

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


# ── Store screen ──────────────────────────────────────────────────────────────

def store_screen_keyboard(store_id: int, has_audits: bool = False) -> InlineKeyboardMarkup:
    keyboard: list[list[InlineKeyboardButton]] = [
        [InlineKeyboardButton(
            text="▶️ Запустить аудит",
            callback_data=f"store_audit:{store_id}",
        )],
    ]

    if has_audits:
        keyboard.append([InlineKeyboardButton(
            text="📋 Последний отчёт",
            callback_data=f"store_report:{store_id}",
        )])

    keyboard.extend([
        [InlineKeyboardButton(
            text="⚙️ Правила проверок",
            callback_data=f"store_rules:{store_id}",
        )],
        [InlineKeyboardButton(
            text="🕒 Расписание",
            callback_data=f"store_schedule:{store_id}",
        )],
        [
            InlineKeyboardButton(
                text="✏️ Переименовать",
                callback_data=f"store_rename:{store_id}",
            ),
            InlineKeyboardButton(
                text="🗑 Удалить",
                callback_data=f"store_delete:{store_id}",
            ),
        ],
        [InlineKeyboardButton(
            text="← К списку магазинов",
            callback_data="stores_back",
        )],
    ])

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


# ── Audit rules ───────────────────────────────────────────────────────────────

def audit_rules_keyboard(
    store_id: int,
    rules: dict,
) -> InlineKeyboardMarkup:
    """
    rules: dict[str, AuditRule] — one entry per rule_type.
    Missing entry means rule uses default (enabled).
    """
    keyboard: list[list[InlineKeyboardButton]] = []

    for rule_type, label in ISSUE_TYPE_LABELS.items():
        rule = rules.get(rule_type)
        enabled = rule.is_enabled if rule is not None else True
        icon = "✅" if enabled else "❌"
        keyboard.append([InlineKeyboardButton(
            text=f"{icon} {label}",
            callback_data=f"store_rule_toggle:{store_id}:{rule_type}",
        )])

    keyboard.append([InlineKeyboardButton(
        text="← Назад",
        callback_data=f"store:{store_id}",
    )])

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


# ── Schedule ──────────────────────────────────────────────────────────────────

_SCHEDULE_OPTIONS = [
    ("manual", "🖐 Вручную"),
    ("daily", "📅 Ежедневно"),
    ("weekly", "📅 Еженедельно"),
]


def schedule_keyboard(store_id: int, current: str = "manual") -> InlineKeyboardMarkup:
    row: list[InlineKeyboardButton] = []
    for value, label in _SCHEDULE_OPTIONS:
        prefix = "✅ " if value == current else ""
        row.append(InlineKeyboardButton(
            text=f"{prefix}{label}",
            callback_data=f"store_schedule_set:{store_id}:{value}",
        ))

    return InlineKeyboardMarkup(inline_keyboard=[
        row,
        [InlineKeyboardButton(text="← Назад", callback_data=f"store:{store_id}")],
    ])


# ── Confirmation keyboards ────────────────────────────────────────────────────

def sitemap_found_keyboard() -> InlineKeyboardMarkup:
    """Shown when sitemap is auto-detected."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Добавить магазин", callback_data="sitemap_confirm")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_add_store")],
    ])


def sitemap_not_found_keyboard() -> InlineKeyboardMarkup:
    """Shown when sitemap cannot be found automatically."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="📤 Указать sitemap вручную",
            callback_data="sitemap_provide",
        )],
        [InlineKeyboardButton(
            text="➕ Добавить без sitemap",
            callback_data="sitemap_confirm",
        )],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_add_store")],
    ])


def delete_confirm_keyboard(store_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="🗑 Да, удалить",
                callback_data=f"store_delete_confirm:{store_id}",
            ),
            InlineKeyboardButton(
                text="❌ Отмена",
                callback_data=f"store:{store_id}",
            ),
        ]
    ])


def cancel_keyboard() -> InlineKeyboardMarkup:
    """Generic cancel-only keyboard for FSM text-input states."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_add_store")]
    ])


def cancel_rename_keyboard(store_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="❌ Отмена",
            callback_data=f"store:{store_id}",
        )]
    ])
