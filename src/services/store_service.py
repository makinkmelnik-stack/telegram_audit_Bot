"""
Store service — full implementation (Step 3).
"""
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models.audit import Audit
from src.db.models.audit_rule import DEFAULT_RULE_CONFIG, AuditRule
from src.db.models.store import Store


class StoreService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_user_stores(self, user_id: int) -> list[Store]:
        result = await self.session.execute(
            select(Store)
            .where(Store.user_id == user_id, Store.is_active.is_(True))
            .order_by(Store.created_at.asc())
        )
        return list(result.scalars().all())

    async def get_by_id(self, store_id: int, user_id: int) -> Store | None:
        result = await self.session.execute(
            select(Store).where(
                Store.id == store_id,
                Store.user_id == user_id,
                Store.is_active == True,  # noqa: E712
            )
        )
        return result.scalar_one_or_none()

    async def get_last_active_store(self, user_id: int) -> Store | None:
        result = await self.session.execute(
            select(Store)
            .where(Store.user_id == user_id, Store.is_active.is_(True))
            .order_by(Store.updated_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def count_user_stores(self, user_id: int) -> int:
        result = await self.session.execute(
            select(func.count())
            .select_from(Store)
            .where(Store.user_id == user_id, Store.is_active.is_(True))
        )
        return result.scalar_one() or 0

    # ── Write ─────────────────────────────────────────────────────────────────

    async def create_store(
        self,
        user_id: int,
        url: str,
        sitemap_url: str | None,
        name: str,
    ) -> Store:
        store = Store(
            user_id=user_id,
            name=name,
            url=url,
            sitemap_url=sitemap_url,
        )
        self.session.add(store)
        await self.session.flush()
        await self.session.refresh(store)
        await self._init_default_audit_rules(store.id)
        return store

    async def rename_store(self, store_id: int, user_id: int, new_name: str) -> None:
        store = await self.get_by_id(store_id, user_id)
        if store:
            store.name = new_name
            await self.session.flush()

    async def delete_store(self, store_id: int, user_id: int) -> None:
        """Hard delete — cascade removes products, audits, issues, rules."""
        store = await self.get_by_id(store_id, user_id)
        if store:
            await self.session.delete(store)
            await self.session.flush()

    async def update_products_count(self, store_id: int, count: int) -> None:
        await self.session.execute(
            update(Store).where(Store.id == store_id).values(products_count=count)
        )
        await self.session.flush()

    async def set_schedule(self, store_id: int, schedule: str) -> None:
        await self.session.execute(
            update(Store).where(Store.id == store_id).values(audit_schedule=schedule)
        )
        await self.session.flush()

    async def update_sitemap_url(self, store_id: int, sitemap_url: str) -> None:
        await self.session.execute(
            update(Store).where(Store.id == store_id).values(sitemap_url=sitemap_url)
        )
        await self.session.flush()

    # ── Audit rules ───────────────────────────────────────────────────────────

    async def get_audit_rules_dict(self, store_id: int) -> dict[str, AuditRule]:
        """Return {rule_type: AuditRule} for all rules of a store."""
        result = await self.session.execute(
            select(AuditRule).where(AuditRule.store_id == store_id)
        )
        rules = result.scalars().all()
        return {r.rule_type: r for r in rules}

    async def toggle_audit_rule(self, store_id: int, rule_type: str) -> bool:
        """Toggle a rule's enabled state. Returns the new state."""
        result = await self.session.execute(
            select(AuditRule).where(
                AuditRule.store_id == store_id,
                AuditRule.rule_type == rule_type,
            )
        )
        rule = result.scalar_one_or_none()
        if rule is None:
            # Create rule in disabled state (invert of default True)
            rule = AuditRule(
                store_id=store_id,
                rule_type=rule_type,
                is_enabled=False,
                config=DEFAULT_RULE_CONFIG.get(rule_type, {}),
            )
            self.session.add(rule)
        else:
            rule.is_enabled = not rule.is_enabled
        await self.session.flush()
        return rule.is_enabled

    async def _init_default_audit_rules(self, store_id: int) -> None:
        """Create default AuditRule entries for all 8 check types."""
        for rule_type, config in DEFAULT_RULE_CONFIG.items():
            rule = AuditRule(
                store_id=store_id,
                rule_type=rule_type,
                is_enabled=True,
                config=config,
            )
            self.session.add(rule)
        await self.session.flush()

    # ── Audit summary ─────────────────────────────────────────────────────────

    async def get_last_audit_summary(self, store_id: int) -> Audit | None:
        """Return the most recent completed audit for a store, or None."""
        result = await self.session.execute(
            select(Audit)
            .where(Audit.store_id == store_id, Audit.status == "completed")
            .order_by(Audit.started_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()
