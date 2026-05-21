"""
Celery Beat task: dispatch auto-scheduled store audits.

Runs every 15 minutes. For each active store with a non-manual schedule,
checks whether an audit is due and fires run_audit_task if so.

Schedule logic:
  daily   → 23 h 30 min have elapsed since last completed audit
  weekly  → 6 d 23 h have elapsed since last completed audit
  custom  → cron expression (schedule_cron) has fired since last audit
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import structlog
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from src.db.models.audit import Audit
from src.db.models.store import Store
from src.db.session import AsyncSessionFactory
from src.services.audit_service import AuditService
from src.tasks.celery_app import celery_app

logger = structlog.get_logger(__name__)

# Grace period so two consecutive Beat ticks don't trigger duplicate audits
_DAILY_THRESHOLD  = timedelta(hours=23, minutes=30)
_WEEKLY_THRESHOLD = timedelta(days=6, hours=23)


# ── Celery task ───────────────────────────────────────────────────────────────

@celery_app.task(
    name="tasks.dispatch_scheduled_audits",
    max_retries=0,
)
def dispatch_scheduled_audits() -> dict:
    """
    Periodic task registered in Celery Beat.
    Returns {'dispatched': N} for monitoring / logging.
    """
    return asyncio.run(_dispatch())


# ── Async implementation ──────────────────────────────────────────────────────

async def _dispatch() -> dict:
    dispatched = 0
    now = datetime.now(timezone.utc)

    async with AsyncSessionFactory() as session:
        # Load all candidate stores in one query
        result = await session.execute(
            select(Store)
            .options(joinedload(Store.user))
            .where(
                Store.is_active.is_(True),
                Store.audit_schedule != "manual",
                Store.sitemap_url.is_not(None),
            )
        )
        stores = list(result.unique().scalars().all())
        logger.debug("scheduler_candidates", count=len(stores))

        audit_svc = AuditService(session)

        for store in stores:
            try:
                # Skip if an audit is already in progress for this store
                if await _has_running_audit(session, store.id):
                    logger.debug("scheduler_skip_running", store_id=store.id)
                    continue

                last_audit = await audit_svc.get_last_for_store(store.id)

                if not _is_due(store, last_audit, now):
                    continue

                # Create pending audit row, then dispatch
                audit = await audit_svc.create_pending(
                    store_id=store.id,
                    user_id=store.user_id,
                )
                await session.commit()

                from src.tasks.audit_task import run_audit_task

                run_audit_task.delay(
                    audit_id=audit.id,
                    user_telegram_id=store.user.telegram_id,
                    is_scheduled=True,
                )

                dispatched += 1
                logger.info(
                    "scheduled_audit_dispatched",
                    store_id=store.id,
                    store_name=store.name,
                    audit_id=audit.id,
                    schedule=store.audit_schedule,
                )

            except Exception as exc:
                logger.warning(
                    "scheduler_store_error",
                    store_id=store.id,
                    error=str(exc),
                )

    logger.info("scheduler_cycle_done", dispatched=dispatched)
    return {"dispatched": dispatched}


# ── Schedule helpers ──────────────────────────────────────────────────────────

def _is_due(store: Store, last_audit: Audit | None, now: datetime) -> bool:
    """
    Return True if *store* is due for a new audit based on its schedule setting.
    """
    if store.audit_schedule == "manual":
        return False

    # Never successfully completed → trigger immediately
    if last_audit is None or last_audit.finished_at is None:
        return True

    finished = last_audit.finished_at
    if finished.tzinfo is None:
        finished = finished.replace(tzinfo=timezone.utc)

    elapsed = now - finished

    if store.audit_schedule == "daily":
        return elapsed >= _DAILY_THRESHOLD

    if store.audit_schedule == "weekly":
        return elapsed >= _WEEKLY_THRESHOLD

    if store.audit_schedule == "custom" and store.schedule_cron:
        return _cron_fired_since(store.schedule_cron, finished, now)

    return False


def _cron_fired_since(cron_expr: str, since: datetime, now: datetime) -> bool:
    """
    Return True if *cron_expr* would have fired at least once
    in the half-open interval (since, now].
    """
    try:
        from croniter import croniter as CronIter  # type: ignore[import]

        # croniter works with naive datetimes; convert if needed
        since_naive = since.replace(tzinfo=None) if since.tzinfo else since
        now_naive   = now.replace(tzinfo=None)   if now.tzinfo   else now

        cron = CronIter(cron_expr, since_naive)
        next_fire: datetime = cron.get_next(datetime)
        return next_fire <= now_naive

    except Exception as exc:
        logger.warning("cron_check_error", expr=cron_expr, error=str(exc))
        # Fallback: treat unknown cron as daily
        return (now - since) >= _DAILY_THRESHOLD


async def _has_running_audit(session, store_id: int) -> bool:
    """True if a pending or running audit already exists for this store."""
    result = await session.execute(
        select(Audit.id)
        .where(
            Audit.store_id == store_id,
            Audit.status.in_(("pending", "running")),
        )
        .limit(1)
    )
    return result.scalar_one_or_none() is not None
