"""
Unit tests for report text formatters in src/utils/report_formatter.py.
Pure string tests — no database, no network.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest


# ── Stub classes ──────────────────────────────────────────────────────────────

@dataclass
class _StubAudit:
    id: int = 1
    products_total: int = 100
    products_with_issues: int = 15
    issues_count: int = 27
    started_at: datetime | None = field(
        default_factory=lambda: datetime(2024, 6, 1, 10, 0, 0, tzinfo=timezone.utc)
    )
    finished_at: datetime | None = field(
        default_factory=lambda: datetime(2024, 6, 1, 10, 2, 30, tzinfo=timezone.utc)
    )

    @property
    def health_pct(self) -> float:
        if not self.products_total:
            return 100.0
        healthy = self.products_total - (self.products_with_issues or 0)
        return round(healthy / self.products_total * 100, 1)


# ── Imports ───────────────────────────────────────────────────────────────────

from src.utils.report_formatter import (
    format_audit_overview,
    format_audit_running,
    format_category_header,
    format_issue_detail,
    format_issue_row,
    format_no_audits,
)
from src.utils.text_formatting import (
    escape_html,
    format_health_bar,
    format_number,
    truncate,
)


# ── format_audit_overview ─────────────────────────────────────────────────────

def test_overview_contains_store_name():
    audit = _StubAudit()
    text = format_audit_overview("My Shop & Co", audit, {})
    # HTML-escaped store name
    assert "My Shop &amp; Co" in text


def test_overview_contains_audit_id():
    audit = _StubAudit(id=42)
    text = format_audit_overview("Shop", audit, {})
    assert "42" in text


def test_overview_shows_duration():
    audit = _StubAudit()
    text = format_audit_overview("Shop", audit, {})
    # 2m 30s duration
    assert "2м" in text
    assert "30с" in text


def test_overview_shows_health_bar():
    audit = _StubAudit(products_total=100, products_with_issues=10)
    text = format_audit_overview("Shop", audit, {})
    # 90% health
    assert "90.0%" in text


def test_overview_counts_by_type():
    audit = _StubAudit()
    counts = {"no_price": 5, "missing_image": 3, "missing_schema_org": 2}
    text = format_audit_overview("Shop", audit, counts)
    assert "Нет цены" in text
    assert "Нет фото" in text
    # Critical issues appear before info issues
    no_price_pos = text.index("Нет цены")
    schema_pos = text.index("Нет schema.org")
    assert no_price_pos < schema_pos


def test_overview_no_counts():
    audit = _StubAudit()
    text = format_audit_overview("Shop", audit, {})
    assert "По категориям" not in text


def test_overview_zero_products():
    audit = _StubAudit(products_total=0, products_with_issues=0, issues_count=0)
    text = format_audit_overview("Shop", audit, {})
    assert "0" in text


# ── format_category_header ────────────────────────────────────────────────────

def test_category_header_no_price():
    text = format_category_header("no_price", 12, 1, 3)
    assert "Нет цены" in text
    assert "12" in text
    assert "1" in text
    assert "3" in text


def test_category_header_severity_icon():
    text = format_category_header("missing_image", 5, 1, 1)
    assert "🔴" in text  # critical


def test_category_header_info():
    text = format_category_header("missing_schema_org", 2, 1, 1)
    assert "🔵" in text  # info


# ── format_issue_row ──────────────────────────────────────────────────────────

def test_issue_row_number_and_title():
    text = format_issue_row(1, "https://shop.com/p/1", "Cool Product", "No price set")
    assert "1." in text
    assert "Cool Product" in text
    assert "No price set" in text


def test_issue_row_url_stub_when_no_title():
    text = format_issue_row(3, "https://shop.com/product/widget", None, "Missing image")
    # Should show url stub when title is None
    assert "widget" in text
    assert "Missing image" in text


def test_issue_row_truncates_long_title():
    long_title = "А" * 100
    text = format_issue_row(1, "https://shop.com/p", long_title, "msg")
    # Truncated — should contain ellipsis
    assert "…" in text


def test_issue_row_html_escaping():
    text = format_issue_row(1, "https://shop.com/p", "Product <b>bold</b>", "Issue & fix")
    assert "<b>bold</b>" not in text  # raw HTML should be escaped
    assert "&amp;" in text


# ── format_issue_detail ───────────────────────────────────────────────────────

def test_issue_detail_contains_all_fields():
    text = format_issue_detail(
        itype="no_price",
        product_url="https://shop.com/product/123",
        product_title="Test Widget",
        message="Price is missing from this product",
        status="open",
    )
    assert "Нет цены" in text
    assert "Test Widget" in text
    assert "Price is missing" in text
    assert "🔓 Открыта" in text


def test_issue_detail_ignored_status():
    text = format_issue_detail("missing_image", "https://x.com/p", None, "No img", "ignored")
    assert "🙈 Игнорируется" in text


def test_issue_detail_fixed_status():
    text = format_issue_detail("missing_image", "https://x.com/p", None, "No img", "fixed")
    assert "✅ Исправлена" in text


def test_issue_detail_url_link():
    text = format_issue_detail("no_price", "https://shop.com/p/1", "T", "M", "open")
    assert "https://shop.com/p/1" in text


# ── format_no_audits ─────────────────────────────────────────────────────────

def test_no_audits_contains_store():
    text = format_no_audits("Мой магазин")
    assert "Мой магазин" in text
    assert "аудит" in text.lower()


def test_no_audits_escapes_html():
    text = format_no_audits("<b>bad</b>")
    assert "<b>bad</b>" not in text
    assert "&lt;b&gt;" in text


# ── format_audit_running ──────────────────────────────────────────────────────

def test_audit_running_message():
    text = format_audit_running("Shop One")
    assert "Shop One" in text
    assert "выполняется" in text.lower() or "⏳" in text


# ── Text utility helpers ──────────────────────────────────────────────────────

def test_escape_html_special_chars():
    assert escape_html("<script>") == "&lt;script&gt;"
    assert escape_html("A & B") == "A &amp; B"
    assert escape_html('say "hi"') == "say &quot;hi&quot;"


def test_escape_html_none():
    # escape_html(None) converts None to empty string (not the string "None")
    assert escape_html(None) == ""


def test_format_health_bar_full():
    bar = format_health_bar(100.0)
    assert "100.0%" in bar
    assert "░" not in bar


def test_format_health_bar_half():
    bar = format_health_bar(50.0)
    assert "50.0%" in bar
    assert "█" in bar
    assert "░" in bar


def test_format_number_thousands():
    assert format_number(1000) == "1 000"
    assert format_number(1_234_567) == "1 234 567"


def test_format_number_none():
    assert format_number(None) == "—"


def test_truncate_short():
    assert truncate("hello", 100) == "hello"


def test_truncate_long():
    result = truncate("А" * 200, 50)
    assert len(result) <= 50
    assert result.endswith("…")
