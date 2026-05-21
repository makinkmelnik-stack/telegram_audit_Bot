"""
Audit service — DB-level operations for audits and issues.
Celery task-level orchestration lives in src/tasks/audit_task.py.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from src.db.models.audit import Audit
from src.db.models.issue import Issue


class AuditService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── Creation ──────────────────────────────────────────────────────────────

    async def create_pending(self, store_id: int, user_id: int) -> Audit:
        """
        Create an Audit row in 'pending' status and return it.
        The caller is responsible for committing / flushing so the row gets an ID.
        """
        audit = Audit(
            store_id=store_id,
            user_id=user_id,
            status="pending",
        )
        self.session.add(audit)
        await self.session.flush()   # assign PK immediately
        return audit

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_by_id(self, audit_id: int) -> Audit | None:
        result = await self.session.execute(
            select(Audit).where(Audit.id == audit_id)
        )
        return result.scalar_one_or_none()

    async def get_last_for_store(self, store_id: int) -> Audit | None:
        result = await self.session.execute(
            select(Audit)
            .where(Audit.store_id == store_id)
            .order_by(desc(Audit.started_at))
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_store_audits(
        self,
        store_id: int,
        limit: int = 10,
        offset: int = 0,
    ) -> list[Audit]:
        result = await self.session.execute(
            select(Audit)
            .where(Audit.store_id == store_id)
            .order_by(desc(Audit.started_at))
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def count_store_audits(self, store_id: int) -> int:
        result = await self.session.execute(
            select(func.count())
            .select_from(Audit)
            .where(Audit.store_id == store_id)
        )
        return result.scalar_one() or 0

    async def count_user_audits_this_month(self, user_id: int) -> int:
        """Count completed + running audits in the current calendar month."""
        now = datetime.now(timezone.utc)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        result = await self.session.execute(
            select(func.count())
            .select_from(Audit)
            .where(
                Audit.user_id == user_id,
                Audit.created_at >= month_start,
                Audit.status.in_(("pending", "running", "completed")),
            )
        )
        return result.scalar_one() or 0

    # ── Issue read ────────────────────────────────────────────────────────────

    async def get_issues(
        self,
        audit_id: int,
        *,
        issue_type: str | None = None,
        status: str = "open",
        limit: int = 20,
        offset: int = 0,
    ) -> list[Issue]:
        q = (
            select(Issue)
            .where(Issue.audit_id == audit_id, Issue.status == status)
            .order_by(Issue.id)
        )
        if issue_type:
            q = q.where(Issue.type == issue_type)
        q = q.limit(limit).offset(offset)
        result = await self.session.execute(q)
        return list(result.scalars().all())

    async def count_issues(
        self,
        audit_id: int,
        *,
        issue_type: str | None = None,
        status: str = "open",
    ) -> int:
        q = (
            select(func.count())
            .select_from(Issue)
            .where(Issue.audit_id == audit_id, Issue.status == status)
        )
        if issue_type:
            q = q.where(Issue.type == issue_type)
        result = await self.session.execute(q)
        return result.scalar_one() or 0

    async def count_by_type(self, audit_id: int) -> dict[str, int]:
        """Return {issue_type: count} for all open issues in this audit."""
        result = await self.session.execute(
            select(Issue.type, func.count())
            .where(Issue.audit_id == audit_id, Issue.status == "open")
            .group_by(Issue.type)
        )
        return {row[0]: row[1] for row in result.all()}

    # ── Issue mutation ────────────────────────────────────────────────────────

    async def set_issue_status(self, issue_id: int, status: str) -> bool:
        """Mark a single issue as 'ignored' or 'fixed'. Returns True if found."""
        issue = await self.session.get(Issue, issue_id)
        if issue is None:
            return False
        issue.status = status
        return True
