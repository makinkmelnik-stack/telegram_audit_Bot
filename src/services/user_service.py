from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models.audit import Audit
from src.db.models.subscription import Subscription
from src.db.models.user import User


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── Fetch ─────────────────────────────────────────────────────────────

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        result = await self.session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        return result.scalar_one_or_none()

    async def get_by_id(self, user_id: int) -> User | None:
        result = await self.session.execute(
            select(User).where(User.id == user_id)
        )
        return result.scalar_one_or_none()

    # ── Create / Update ───────────────────────────────────────────────────

    async def get_or_create(
        self,
        telegram_id: int,
        username: str | None = None,
        first_name: str | None = None,
        language_code: str | None = None,
    ) -> tuple[User, bool]:
        """Return (user, is_new). Updates mutable fields on every call."""
        user = await self.get_by_telegram_id(telegram_id)

        if user:
            changed = False
            if username is not None and user.username != username:
                user.username = username
                changed = True
            if first_name is not None and user.first_name != first_name:
                user.first_name = first_name
                changed = True
            if changed:
                await self.session.flush()
            return user, False

        user = User(
            telegram_id=telegram_id,
            username=username,
            first_name=first_name,
            language_code=language_code or "ru",
        )
        self.session.add(user)
        await self.session.flush()
        await self.session.refresh(user)
        return user, True

    async def update_role(self, user_id: int, role: str) -> None:
        user = await self.get_by_id(user_id)
        if user:
            user.role = role
            await self.session.flush()

    async def ban(self, user_id: int) -> None:
        user = await self.get_by_id(user_id)
        if user:
            user.is_banned = True
            await self.session.flush()

    async def unban(self, user_id: int) -> None:
        user = await self.get_by_id(user_id)
        if user:
            user.is_banned = False
            await self.session.flush()

    # ── Subscription ──────────────────────────────────────────────────────

    async def get_active_subscription(self, user_id: int) -> Subscription | None:
        now = datetime.now(timezone.utc)
        result = await self.session.execute(
            select(Subscription)
            .where(
                Subscription.user_id == user_id,
                Subscription.status == "active",
                Subscription.period_end > now,
            )
            .order_by(Subscription.period_end.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    # ── Limits ────────────────────────────────────────────────────────────

    async def count_audits_this_month(self, user_id: int) -> int:
        """Count completed+running audits in the current calendar month."""
        now = datetime.now(timezone.utc)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        result = await self.session.execute(
            select(func.count())
            .select_from(Audit)
            .where(
                Audit.user_id == user_id,
                Audit.status.in_(["running", "completed"]),
                Audit.created_at >= month_start,
            )
        )
        return result.scalar_one() or 0

    async def count_stores(self, user_id: int) -> int:
        from src.db.models.store import Store

        result = await self.session.execute(
            select(func.count())
            .select_from(Store)
            .where(Store.user_id == user_id, Store.is_active == True)  # noqa: E712
        )
        return result.scalar_one() or 0
