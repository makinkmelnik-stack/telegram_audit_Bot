from aiogram.filters import BaseFilter
from aiogram.types import Message, CallbackQuery

from src.db.models.user import User


class IsAdmin(BaseFilter):
    """Pass only if the authenticated user has role='admin'."""

    async def __call__(self, event: Message | CallbackQuery, user: User) -> bool:
        return user.role == "admin"
