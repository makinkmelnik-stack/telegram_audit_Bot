from aiogram.filters import BaseFilter
from aiogram.types import Message, CallbackQuery

from src.db.models.user import User
from src.core.limits import get_limits


class CanAddStore(BaseFilter):
    """Pass only if the user has not yet reached their store limit."""

    async def __call__(self, event: Message | CallbackQuery, user: User, session) -> bool:
        from src.services.user_service import UserService

        svc = UserService(session)
        current_count = await svc.count_stores(user.id)
        limits = get_limits(user.role)
        return current_count < limits.max_stores


class CanRunAudit(BaseFilter):
    """Pass only if the user has not yet reached their monthly audit limit."""

    async def __call__(self, event: Message | CallbackQuery, user: User, session) -> bool:
        from src.services.user_service import UserService
        from src.core.limits import is_unlimited_audits

        if is_unlimited_audits(user.role):
            return True

        svc = UserService(session)
        used = await svc.count_audits_this_month(user.id)
        limits = get_limits(user.role)
        return used < limits.max_audits_per_month


class HasScheduleAccess(BaseFilter):
    """Pass only if the user's plan includes scheduling."""

    async def __call__(self, event: Message | CallbackQuery, user: User) -> bool:
        return get_limits(user.role).can_schedule
