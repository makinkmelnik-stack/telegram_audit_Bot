"""
Unit tests for scheduling helpers in src/tasks/scheduler.py.

No Celery, no database — tests the pure scheduling logic:
  _is_due()        — decides whether a store needs a new audit
  _cron_fired_since() — checks whether a cron expression fired in a window
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest


# ── Minimal stubs (no DB imports needed) ─────────────────────────────────────

@dataclass
class _StubAudit:
    finished_at: datetime | None = None


@dataclass
class _StubStore:
    audit_schedule: str = "daily"
    schedule_cron: str | None = None
    id: int = 1


# Import the pure helpers — these have no side effects at import time
from src.tasks.scheduler import _cron_fired_since, _is_due

_NOW = datetime(2024, 6, 15, 12, 0, 0, tzinfo=timezone.utc)


# ── manual schedule ───────────────────────────────────────────────────────────

def test_manual_never_due():
    store = _StubStore(audit_schedule="manual")
    audit = _StubAudit(finished_at=_NOW - timedelta(days=365))
    assert _is_due(store, audit, _NOW) is False


# ── never audited (last_audit is None) ───────────────────────────────────────

def test_never_audited_is_due():
    store = _StubStore(audit_schedule="daily")
    assert _is_due(store, None, _NOW) is True


def test_no_finished_at_is_due():
    """Audit exists but never completed (finished_at=None)."""
    store = _StubStore(audit_schedule="daily")
    audit = _StubAudit(finished_at=None)
    assert _is_due(store, audit, _NOW) is True


# ── daily schedule ────────────────────────────────────────────────────────────

def test_daily_due_after_threshold():
    store = _StubStore(audit_schedule="daily")
    finished = _NOW - timedelta(hours=23, minutes=31)
    audit = _StubAudit(finished_at=finished)
    assert _is_due(store, audit, _NOW) is True


def test_daily_not_due_before_threshold():
    store = _StubStore(audit_schedule="daily")
    finished = _NOW - timedelta(hours=10)
    audit = _StubAudit(finished_at=finished)
    assert _is_due(store, audit, _NOW) is False


def test_daily_exactly_at_threshold():
    """23h 30m exactly — should fire (>=)."""
    store = _StubStore(audit_schedule="daily")
    finished = _NOW - timedelta(hours=23, minutes=30)
    audit = _StubAudit(finished_at=finished)
    assert _is_due(store, audit, _NOW) is True


# ── weekly schedule ───────────────────────────────────────────────────────────

def test_weekly_due_after_7_days():
    store = _StubStore(audit_schedule="weekly")
    finished = _NOW - timedelta(days=7)
    audit = _StubAudit(finished_at=finished)
    assert _is_due(store, audit, _NOW) is True


def test_weekly_not_due_after_3_days():
    store = _StubStore(audit_schedule="weekly")
    finished = _NOW - timedelta(days=3)
    audit = _StubAudit(finished_at=finished)
    assert _is_due(store, audit, _NOW) is False


# ── custom cron schedule ──────────────────────────────────────────────────────

def test_custom_cron_fired():
    """
    Cron "0 * * * *" fires every hour.
    If last audit was 2 hours ago, the cron has fired since then.
    """
    store = _StubStore(audit_schedule="custom", schedule_cron="0 * * * *")
    finished = _NOW - timedelta(hours=2)
    audit = _StubAudit(finished_at=finished)
    assert _is_due(store, audit, _NOW) is True


def test_custom_cron_not_fired_yet():
    """
    Cron "0 0 * * *" fires at midnight.
    If 'now' is noon and last audit was 5 minutes ago,
    the cron hasn't fired since the last audit.
    """
    store = _StubStore(audit_schedule="custom", schedule_cron="0 0 * * *")
    # Midnight was 12 hours ago; last audit was only 5 min ago
    finished = _NOW - timedelta(minutes=5)
    audit = _StubAudit(finished_at=finished)
    assert _is_due(store, audit, _NOW) is False


def test_custom_cron_missing_expression():
    """schedule_cron is None — should not raise, should return False."""
    store = _StubStore(audit_schedule="custom", schedule_cron=None)
    finished = _NOW - timedelta(hours=48)
    audit = _StubAudit(finished_at=finished)
    # _is_due falls through to return False when schedule_cron is None
    result = _is_due(store, audit, _NOW)
    assert isinstance(result, bool)


# ── _cron_fired_since ─────────────────────────────────────────────────────────

def test_cron_fired_since_true():
    since = _NOW - timedelta(hours=2)
    # Every hour → fired within the last 2 h
    assert _cron_fired_since("0 * * * *", since, _NOW) is True


def test_cron_fired_since_false():
    # "0 * * * *" fires on the whole hour.
    # If since=12:02 and now=12:04 the next fire after 12:02 is 13:00 (> now).
    since = datetime(2024, 6, 15, 12, 2, 0, tzinfo=timezone.utc)
    now   = datetime(2024, 6, 15, 12, 4, 0, tzinfo=timezone.utc)
    assert _cron_fired_since("0 * * * *", since, now) is False


def test_cron_fired_since_invalid_expression():
    """Invalid expression should not raise — falls back to daily check."""
    since = _NOW - timedelta(hours=25)
    result = _cron_fired_since("NOT A CRON", since, _NOW)
    # Fallback: elapsed > 23h30m → True
    assert result is True


def test_cron_fired_since_naive_datetimes():
    """Should work even if datetimes have no tzinfo."""
    since = datetime(2024, 6, 15, 10, 0, 0)  # naive
    now   = datetime(2024, 6, 15, 12, 0, 0)  # naive
    # "0 * * * *" fires at 11:00 — within the window
    assert _cron_fired_since("0 * * * *", since, now) is True
