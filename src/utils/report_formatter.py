"""
Text formatters for audit report messages.
All functions return HTML-safe strings for Telegram HTML parse mode.
"""
from __future__ import annotations

from datetime import datetime, timezone

from src.db.models.audit import Audit
from src.db.models.issue import ISSUE_TYPE_LABELS, ISSUE_TYPE_SEVERITY
from src.utils.text_formatting import (
    escape_html,
    format_health_bar,
    format_number,
    truncate,
    url_link,
)

# Severity → emoji prefix for category buttons (public — used by delta_report too)
SEVERITY_ICON: dict[str, str] = {
    "critical": "🔴",
    "warning":  "🟡",
    "info":     "🔵",
}

# Order issues by severity (critical first) (public — used by delta_report too)
SEVERITY_ORDER: dict[str, int] = {"critical": 0, "warning": 1, "info": 2}

# Backward-compat private aliases (kept so any future internal users aren't broken)
_SEVERITY_ICON = SEVERITY_ICON
_SEVERITY_ORDER = SEVERITY_ORDER


def format_audit_overview(
    store_name: str,
    audit: Audit,
    counts_by_type: dict[str, int],
) -> str:
    """Full overview message for a completed audit."""
    lines: list[str] = [
        f"📊 <b>Аудит #{audit.id}</b> — {escape_html(store_name)}",
        "",
    ]

    # Date & duration
    if audit.finished_at:
        date_str = audit.finished_at.astimezone(timezone.utc).strftime("%d.%m.%Y %H:%M UTC")
        lines.append(f"🗓 Завершён: {date_str}")
    if audit.started_at and audit.finished_at:
        secs = int((audit.finished_at - audit.started_at).total_seconds())
        mins, s = divmod(secs, 60)
        dur = f"{mins}м {s}с" if mins else f"{s}с"
        lines.append(f"⏱ Длительность: {dur}")

    lines.append("")

    # Health bar
    pct = audit.health_pct
    bar = format_health_bar(pct)
    lines.append(f"❤️ Здоровье каталога: <b>{bar}</b>")
    lines.append("")

    # Counts
    lines.append(f"📦 Товаров проверено: <b>{format_number(audit.products_total)}</b>")
    lines.append(f"⚠️ Товаров с проблемами: <b>{format_number(audit.products_with_issues)}</b>")
    lines.append(f"🐛 Всего проблем: <b>{format_number(audit.issues_count)}</b>")

    if counts_by_type:
        lines.append("")
        lines.append("<b>── По категориям ──</b>")
        for itype in _sorted_issue_types(counts_by_type):
            count = counts_by_type[itype]
            label = ISSUE_TYPE_LABELS.get(itype, itype)
            sev = ISSUE_TYPE_SEVERITY.get(itype, "info")
            icon = SEVERITY_ICON[sev]
            lines.append(f"  {icon} {label}: <b>{count}</b>")

    return "\n".join(lines)


def format_category_header(
    itype: str,
    total: int,
    page: int,
    total_pages: int,
) -> str:
    """Header for the category issue list."""
    label = ISSUE_TYPE_LABELS.get(itype, itype)
    sev = ISSUE_TYPE_SEVERITY.get(itype, "info")
    icon = SEVERITY_ICON[sev]
    return (
        f"{icon} <b>{escape_html(label)}</b> — {total} проблем\n"
        f"Страница {page} из {total_pages}\n"
    )


def format_issue_row(n: int, product_url: str, product_title: str | None, message: str) -> str:
    """Single issue row inside a category list (short form)."""
    display = truncate(product_title or _url_stub(product_url), 55)
    return f"<b>{n}.</b> {escape_html(display)}\n    <i>{escape_html(truncate(message, 80))}</i>"


def format_issue_detail(
    itype: str,
    product_url: str,
    product_title: str | None,
    message: str,
    status: str,
) -> str:
    """Full issue detail screen."""
    label = ISSUE_TYPE_LABELS.get(itype, itype)
    sev = ISSUE_TYPE_SEVERITY.get(itype, "info")
    icon = SEVERITY_ICON[sev]

    title_line = escape_html(truncate(product_title or "—", 100))
    status_label = {"open": "🔓 Открыта", "ignored": "🙈 Игнорируется", "fixed": "✅ Исправлена"}.get(status, status)

    lines = [
        f"{icon} <b>{escape_html(label)}</b>",
        "━━━━━━━━━━━━━━━━━",
        f"📦 <b>Товар:</b> {title_line}",
        f"🔗 <b>URL:</b> {url_link(_url_stub(product_url), product_url)}",
        "━━━━━━━━━━━━━━━━━",
        f"<i>{escape_html(message)}</i>",
        "",
        f"Статус: {status_label}",
    ]
    return "\n".join(lines)


def format_no_audits(store_name: str) -> str:
    return (
        f"📊 <b>Отчёт</b> — {escape_html(store_name)}\n\n"
        "Для этого магазина ещё не проводился аудит.\n"
        "Нажмите <b>▶️ Запустить аудит</b> в карточке магазина."
    )


def format_audit_running(store_name: str) -> str:
    return (
        f"📊 <b>Отчёт</b> — {escape_html(store_name)}\n\n"
        "⏳ Аудит сейчас выполняется. Вы получите уведомление, когда он завершится."
    )


# ── Helpers ───────────────────────────────────────────────────────────────────

def _sorted_issue_types(counts: dict[str, int]) -> list[str]:
    """Sort issue types: critical first, then warning, then info; alpha within tier."""
    return sorted(
        counts.keys(),
        key=lambda t: (SEVERITY_ORDER.get(ISSUE_TYPE_SEVERITY.get(t, "info"), 99), t),
    )


def _url_stub(url: str) -> str:
    """'https://shop.ru/product/iphone-15' → 'shop.ru/…/iphone-15'"""
    try:
        from urllib.parse import urlparse
        p = urlparse(url)
        path = p.path.rstrip("/")
        stub = path.split("/")[-1] if "/" in path else path
        return f"{p.netloc}/…/{stub}" if stub else p.netloc
    except Exception:
        return truncate(url, 40)
