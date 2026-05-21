"""
Delta computation between two consecutive audits.

A "delta" answers: compared to the previous audit run, what changed?
  - new_issues  : problems that did not exist in the previous run
  - fixed_issues: problems that existed before but are gone now
  - unchanged   : problems that exist in both runs (not resolved)

Comparison key: (product_url, issue_type) — independent of issue.id so
issues that are re-created between runs are treated as "the same problem".
"""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models.issue import ISSUE_TYPE_LABELS, ISSUE_TYPE_SEVERITY, Issue
from src.db.models.product import Product
from src.utils.report_formatter import SEVERITY_ICON, SEVERITY_ORDER
from src.utils.text_formatting import escape_html, format_number


@dataclass
class AuditDelta:
    new_issues: int = 0
    fixed_issues: int = 0
    unchanged_issues: int = 0
    new_by_type: dict[str, int] = field(default_factory=dict)
    fixed_by_type: dict[str, int] = field(default_factory=dict)

    @property
    def has_changes(self) -> bool:
        return self.new_issues > 0 or self.fixed_issues > 0


# ── Public API ────────────────────────────────────────────────────────────────

async def compute_delta(
    session: AsyncSession,
    current_audit_id: int,
    previous_audit_id: int,
) -> AuditDelta:
    """
    Compare open issues between two audits and return a populated AuditDelta.
    """
    current_keys = await _get_issue_keys(session, current_audit_id)
    prev_keys = await _get_issue_keys(session, previous_audit_id)

    new_keys = current_keys - prev_keys
    fixed_keys = prev_keys - current_keys
    unchanged = current_keys & prev_keys

    def _by_type(keys: set[tuple[str, str]]) -> dict[str, int]:
        counts: dict[str, int] = {}
        for _url, itype in keys:
            counts[itype] = counts.get(itype, 0) + 1
        return counts

    return AuditDelta(
        new_issues=len(new_keys),
        fixed_issues=len(fixed_keys),
        unchanged_issues=len(unchanged),
        new_by_type=_by_type(new_keys),
        fixed_by_type=_by_type(fixed_keys),
    )


def format_delta_notification(
    store_name: str,
    audit_id: int,
    delta: AuditDelta,
    health_pct: float,
    products_total: int | None,
) -> str:
    """
    Build the scheduled-audit completion notification that includes delta info.
    """
    from src.utils.text_formatting import format_health_bar

    lines = [
        f"🔄 <b>Плановый аудит завершён</b> — {escape_html(store_name)}",
        "",
        f"❤️ Здоровье: <b>{format_health_bar(health_pct)}</b>",
        f"📦 Товаров: <b>{format_number(products_total)}</b>",
        "",
    ]

    if not delta.has_changes:
        lines.append("✅ Изменений нет. Состояние каталога не изменилось с прошлого аудита.")
    else:
        if delta.new_issues:
            lines.append(f"🆕 Новых проблем: <b>+{delta.new_issues}</b>")
            for itype, count in _sorted_by_severity(delta.new_by_type):
                label = ISSUE_TYPE_LABELS.get(itype, itype)
                sev = ISSUE_TYPE_SEVERITY.get(itype, "info")
                icon = SEVERITY_ICON[sev]
                lines.append(f"  {icon} {escape_html(label)}: {count}")

        if delta.fixed_issues:
            if delta.new_issues:
                lines.append("")
            lines.append(f"✅ Устранено проблем: <b>-{delta.fixed_issues}</b>")
            for itype, count in _sorted_by_severity(delta.fixed_by_type):
                label = ISSUE_TYPE_LABELS.get(itype, itype)
                lines.append(f"  ✔ {escape_html(label)}: {count}")

    lines += ["", "💡 Нажмите <b>📋 Последний отчёт</b> для подробностей."]
    return "\n".join(lines)


def format_first_audit_notification(
    store_name: str,
    audit_id: int,
    health_pct: float,
    products_total: int | None,
    issues_count: int | None,
) -> str:
    """Notification for first-ever audit (no previous to compare with)."""
    from src.utils.text_formatting import format_health_bar

    lines = [
        f"✅ <b>Первый аудит завершён</b> — {escape_html(store_name)}",
        "",
        f"❤️ Здоровье: <b>{format_health_bar(health_pct)}</b>",
        f"📦 Товаров проверено: <b>{format_number(products_total)}</b>",
        f"🐛 Проблем обнаружено: <b>{format_number(issues_count)}</b>",
        "",
        "💡 Нажмите <b>📋 Последний отчёт</b> для детального разбора.",
    ]
    return "\n".join(lines)


# ── Internal helpers ──────────────────────────────────────────────────────────

async def _get_issue_keys(
    session: AsyncSession,
    audit_id: int,
) -> set[tuple[str, str]]:
    """Return set of (product_url, issue_type) for all open issues in *audit_id*."""
    result = await session.execute(
        select(Product.url, Issue.type)
        .join(Product, Issue.product_id == Product.id)
        .where(Issue.audit_id == audit_id, Issue.status == "open")
    )
    return set(result.tuples().all())


def _sorted_by_severity(counts: dict[str, int]) -> list[tuple[str, int]]:
    """Return items sorted critical→warning→info, then alpha."""
    return sorted(
        counts.items(),
        key=lambda kv: (
            SEVERITY_ORDER.get(ISSUE_TYPE_SEVERITY.get(kv[0], "info"), 99),
            kv[0],
        ),
    )
