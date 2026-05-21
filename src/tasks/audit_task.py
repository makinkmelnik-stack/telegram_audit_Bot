"""
Celery audit task.

Pipeline per invocation:
  1. Load store + audit rules from DB
  2. Mark audit record as "running"
  3. Fetch product URLs from sitemap
  4. Crawl + extract products (progress notifications every 30 %)
  5. Upsert products to DB
  6. Run AuditEngine on parsed products
  7. Bulk-insert issues to DB
  8. Update audit record (status=completed, counts)
  9. Update store.products_count
 10. Compute delta vs previous audit (if any)
 11. Send Telegram summary to the user

Failures at any step mark the audit as "failed" and notify the user.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import structlog
from aiogram import Bot
from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.audit.engine import AuditEngine
from src.core.config import settings
from src.db.models.audit import Audit
from src.db.models.audit_rule import AuditRule
from src.db.models.issue import ISSUE_TYPE_SEVERITY, Issue
from src.db.models.product import Product
from src.db.models.store import Store
from src.db.session import AsyncSessionFactory
from src.parser.crawler import CrawlerConfig
from src.parser.extractors.base import ParsedProduct
from src.parser.runner import ParseRun, parse_store_products
from src.tasks.celery_app import celery_app

logger = structlog.get_logger(__name__)

# ── Task registration ─────────────────────────────────────────────────────────

@celery_app.task(
    bind=True,
    name="tasks.run_audit",
    max_retries=0,          # no automatic retries — notify user on failure
    acks_late=True,
)
def run_audit_task(
    self,
    audit_id: int,
    user_telegram_id: int,
    is_scheduled: bool = False,
) -> dict:
    """
    Entry point called from both the bot handler (manual) and the scheduler.

    Args:
        audit_id:         ID of the pre-created Audit row (status="pending").
        user_telegram_id: Telegram user ID for progress/result notifications.
        is_scheduled:     True when triggered by Celery Beat; enables delta report.
    """
    return asyncio.run(_run_audit(audit_id, user_telegram_id, is_scheduled=is_scheduled))


# ── Async implementation ──────────────────────────────────────────────────────

async def _run_audit(
    audit_id: int,
    user_telegram_id: int,
    *,
    is_scheduled: bool = False,
) -> dict:
    bot = Bot(token=settings.bot_token)
    log = logger.bind(audit_id=audit_id, user=user_telegram_id, scheduled=is_scheduled)

    # Initialise before the try so exception handlers can safely reference it
    audit = None

    async with AsyncSessionFactory() as session:
        try:
            # ── 1. Load audit + store ─────────────────────────────────────
            audit = await _get_audit(session, audit_id)
            if audit is None:
                log.error("audit_not_found")
                return {"status": "error", "reason": "audit not found"}

            store = audit.store
            log = log.bind(store_id=store.id, store_url=store.url)

            if not store.sitemap_url:
                await _fail_audit(
                    session, audit, "Sitemap URL не указан для магазина"
                )
                await _notify(
                    bot,
                    user_telegram_id,
                    f"❌ Аудит #{audit_id} не удалось запустить: sitemap не найден.\n"
                    f"Пожалуйста, укажите sitemap для магазина <b>{store.name}</b>.",
                )
                return {"status": "failed", "reason": "no sitemap"}

            # ── 2. Mark as running ────────────────────────────────────────
            audit.status = "running"
            audit.started_at = datetime.now(timezone.utc)
            await session.flush()
            log.info("audit_started")

            await _notify(
                bot,
                user_telegram_id,
                f"🔍 Начинаю аудит магазина <b>{store.name}</b>…\n"
                f"Читаю sitemap…",
            )

            # ── 3. Load audit rules ───────────────────────────────────────
            rules = await _load_rules(session, store.id)

            # ── 4. Crawl + extract ────────────────────────────────────────
            progress_cb = _make_progress_cb(bot, user_telegram_id)
            crawler_cfg = CrawlerConfig(
                rate_limit=settings.parser_rate_limit,
                request_timeout=float(settings.parser_timeout),
            )

            parse_run: ParseRun = await parse_store_products(
                store.sitemap_url,
                crawler_config=crawler_cfg,
                progress_cb=progress_cb,
            )

            if not parse_run.products and parse_run.error_count > 0:
                await _fail_audit(
                    session,
                    audit,
                    f"Не удалось получить ни одной страницы. "
                    f"Ошибок: {parse_run.error_count}",
                )
                await _notify(
                    bot,
                    user_telegram_id,
                    f"❌ Аудит <b>{store.name}</b> провалился: не удалось получить "
                    f"страницы товаров. Проверьте доступность sitemap.",
                )
                return {"status": "failed", "reason": "no pages crawled"}

            log.info("audit_crawl_done", products=parse_run.ok_count)

            # ── 5. Upsert products to DB ──────────────────────────────────
            url_to_id = await _upsert_products(
                session, store.id, parse_run.products
            )
            await session.flush()

            # ── 6. Run audit engine ───────────────────────────────────────
            engine = AuditEngine(rules)
            issues = await engine.run(parse_run.products)
            log.info("audit_engine_done", issues=len(issues))

            # ── 7. Save issues ────────────────────────────────────────────
            saved_issues = await _save_issues(session, audit_id, issues, url_to_id)

            # ── 8. Update audit record ────────────────────────────────────
            products_with_issues = len({i.product_url for i in issues if i.product_url in url_to_id})
            audit.status = "completed"
            audit.finished_at = datetime.now(timezone.utc)
            audit.products_total = parse_run.ok_count
            audit.products_with_issues = products_with_issues
            audit.issues_count = saved_issues

            # ── 9. Update store.products_count ────────────────────────────
            await session.execute(
                update(Store)
                .where(Store.id == store.id)
                .values(products_count=parse_run.ok_count)
            )

            await session.commit()
            log.info("audit_completed", issues=saved_issues)

            # ── 10. Delta vs previous audit ───────────────────────────────
            notification_text = await _build_notification(
                session=session,
                store_name=store.name,
                audit=audit,
                parse_run=parse_run,
                is_scheduled=is_scheduled,
            )

            # ── 11. Notify user ───────────────────────────────────────────
            await _notify(bot, user_telegram_id, notification_text)

            return {"status": "completed", "audit_id": audit_id, "issues": saved_issues}

        except SoftTimeLimitExceeded:
            log.warning("audit_time_limit")
            if audit is not None:
                await _fail_audit(session, audit, "Превышен лимит времени выполнения")
                await session.commit()
            await _notify(
                bot,
                user_telegram_id,
                "⏱ Аудит прерван: превышен лимит времени.",
            )
            return {"status": "failed", "reason": "time limit"}

        except Exception as exc:
            log.exception("audit_unexpected_error", error=str(exc))
            if audit is not None:
                try:
                    await _fail_audit(session, audit, str(exc)[:500])
                    await session.commit()
                except Exception as cleanup_exc:
                    log.warning("audit_fail_cleanup_error", error=str(cleanup_exc))
            await _notify(
                bot,
                user_telegram_id,
                f"❌ Аудит завершился с ошибкой:\n<code>{str(exc)[:200]}</code>",
            )
            return {"status": "failed", "reason": str(exc)}

        finally:
            await bot.session.close()


# ── DB helpers ────────────────────────────────────────────────────────────────

async def _get_audit(session: AsyncSession, audit_id: int) -> Audit | None:
    result = await session.execute(
        select(Audit).where(Audit.id == audit_id).with_for_update()
    )
    audit = result.scalar_one_or_none()
    if audit:
        # Eagerly load the store relationship
        await session.refresh(audit, ["store"])
    return audit


async def _load_rules(session: AsyncSession, store_id: int) -> dict[str, AuditRule]:
    result = await session.execute(
        select(AuditRule).where(AuditRule.store_id == store_id)
    )
    return {r.rule_type: r for r in result.scalars().all()}


async def _upsert_products(
    session: AsyncSession,
    store_id: int,
    products: list[ParsedProduct],
) -> dict[str, int]:
    """
    Bulk-upsert products (INSERT … ON CONFLICT DO UPDATE … RETURNING id, url).
    Returns mapping {url: product_id} only for the rows we just upserted.
    Processes in batches of 500 to avoid oversized statements.

    Using RETURNING avoids a separate full-table scan (previously fetched *all*
    products for the store, which could be 50 000+ rows).
    """
    BATCH = 500
    now = datetime.now(timezone.utc)
    url_to_id: dict[str, int] = {}

    for i in range(0, len(products), BATCH):
        batch = products[i : i + BATCH]
        rows = [
            {
                "store_id": store_id,
                "url": p.url,
                "title": p.title,
                "description": p.description,
                "price": p.price,
                "currency": p.currency,
                "images": p.images or [],
                "sku": p.sku,
                "meta_title": p.meta_title,
                "meta_description": p.meta_description,
                "has_schema_org": p.has_schema_org,
                "raw_html_hash": p.raw_html_hash,
                "last_parsed_at": now,
            }
            for p in batch
        ]
        stmt = pg_insert(Product).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_products_store_url",
            set_={
                "title": stmt.excluded.title,
                "description": stmt.excluded.description,
                "price": stmt.excluded.price,
                "currency": stmt.excluded.currency,
                "images": stmt.excluded.images,
                "sku": stmt.excluded.sku,
                "meta_title": stmt.excluded.meta_title,
                "meta_description": stmt.excluded.meta_description,
                "has_schema_org": stmt.excluded.has_schema_org,
                "raw_html_hash": stmt.excluded.raw_html_hash,
                "last_parsed_at": stmt.excluded.last_parsed_at,
            },
        ).returning(Product.id, Product.url)
        result = await session.execute(stmt)
        for row in result:
            url_to_id[row.url] = row.id

    return url_to_id


async def _save_issues(
    session: AsyncSession,
    audit_id: int,
    issues: list,  # list[AuditIssue]
    url_to_id: dict[str, int],
) -> int:
    """Bulk-insert issues; skips issues for unknown product URLs. Returns saved count."""
    rows = []
    for issue in issues:
        product_id = url_to_id.get(issue.product_url)
        if product_id is None:
            continue  # URL not in DB (e.g. crawl error)
        rows.append(
            {
                "audit_id": audit_id,
                "product_id": product_id,
                "type": issue.issue_type,
                "severity": ISSUE_TYPE_SEVERITY.get(issue.issue_type, "info"),
                "message": issue.message,
                "status": "open",
            }
        )

    if rows:
        BATCH = 1000
        for i in range(0, len(rows), BATCH):
            await session.execute(pg_insert(Issue).values(rows[i : i + BATCH]))

    return len(rows)


async def _fail_audit(
    session: AsyncSession,
    audit: Audit,
    reason: str,
) -> None:
    audit.status = "failed"
    audit.finished_at = datetime.now(timezone.utc)
    audit.error_message = reason


# ── Telegram helpers ──────────────────────────────────────────────────────────

async def _notify(bot: Bot, user_telegram_id: int, text: str) -> None:
    try:
        await bot.send_message(
            chat_id=user_telegram_id,
            text=text,
            parse_mode="HTML",
        )
    except Exception as exc:
        logger.warning("audit_notify_failed", user=user_telegram_id, error=str(exc))


def _make_progress_cb(bot: Bot, user_telegram_id: int):
    """
    Returns an async progress callback.
    Sends a Telegram message at ~30 %, ~60 %, ~90 % completion milestones.
    """
    last_milestone: list[int] = [0]

    async def cb(done: int, total: int) -> None:
        if total == 0:
            return
        pct = int(done / total * 100)
        # Notify at 30, 60, 90 %
        milestone = (pct // 30) * 30
        if milestone > last_milestone[0] and milestone > 0:
            last_milestone[0] = milestone
            await _notify(
                bot,
                user_telegram_id,
                f"⏳ Сканирую страницы… {pct}% ({done}/{total})",
            )

    return cb


async def _build_notification(
    session: AsyncSession,
    store_name: str,
    audit: Audit,
    parse_run: ParseRun,
    *,
    is_scheduled: bool,
) -> str:
    """
    Build the post-audit notification text.

    For scheduled audits: compute delta against previous completed audit.
    For manual audits: classic full summary.
    """
    from src.utils.delta_report import (
        AuditDelta,
        compute_delta,
        format_delta_notification,
        format_first_audit_notification,
    )

    # Try to find the previous completed audit for delta computation
    previous_audit: Audit | None = None
    if is_scheduled:
        result = await session.execute(
            select(Audit)
            .where(
                Audit.store_id == audit.store_id,
                Audit.id != audit.id,
                Audit.status == "completed",
            )
            .order_by(Audit.finished_at.desc())
            .limit(1)
        )
        previous_audit = result.scalar_one_or_none()

    if is_scheduled and previous_audit is not None:
        # Compute and format delta notification
        try:
            delta = await compute_delta(session, audit.id, previous_audit.id)
            return format_delta_notification(
                store_name=store_name,
                audit_id=audit.id,
                delta=delta,
                health_pct=audit.health_pct,
                products_total=audit.products_total,
            )
        except Exception as exc:
            logger.warning("delta_compute_error", audit_id=audit.id, error=str(exc))
            # Fall through to standard summary

    if is_scheduled and previous_audit is None:
        # First-ever scheduled audit — no previous to compare
        return format_first_audit_notification(
            store_name=store_name,
            audit_id=audit.id,
            health_pct=audit.health_pct,
            products_total=audit.products_total,
            issues_count=audit.issues_count,
        )

    # Manual audit — standard detailed summary
    return _build_manual_summary(store_name, audit, parse_run)


def _build_manual_summary(store_name: str, audit: Audit, parse_run: ParseRun) -> str:
    """Classic full-stats notification for manually triggered audits."""
    from src.utils.text_formatting import format_health_bar, format_number

    duration = ""
    if audit.started_at and audit.finished_at:
        secs = int((audit.finished_at - audit.started_at).total_seconds())
        mins, s = divmod(secs, 60)
        duration = f"{mins}м {s}с" if mins else f"{s}с"

    bar = format_health_bar(audit.health_pct)
    lines = [
        f"✅ Аудит <b>{store_name}</b> завершён!",
        "",
        f"❤️ Здоровье каталога: <b>{bar}</b>",
        f"📦 Товаров проверено: <b>{format_number(parse_run.ok_count)}</b>",
        f"⚠️ Товаров с проблемами: <b>{format_number(audit.products_with_issues)}</b>",
        f"🐛 Всего проблем: <b>{format_number(audit.issues_count)}</b>",
    ]

    if parse_run.error_count:
        lines.append(f"🔴 Ошибок загрузки: {parse_run.error_count}")
    if parse_run.skipped_robots:
        lines.append(f"🤖 Пропущено (robots.txt): {parse_run.skipped_robots}")
    if duration:
        lines.append(f"⏱ Время: {duration}")

    lines += ["", "💡 Нажмите <b>📋 Последний отчёт</b> для детального разбора."]
    return "\n".join(lines)
