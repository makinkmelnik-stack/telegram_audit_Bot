from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

# MVP: only Russian. Structure prepared for future expansion.
# To add a language: create a translations dict and load by `lang` key.
SUPPORTED_LANGUAGES = {"ru", "en", "uk"}
DEFAULT_LANGUAGE = "ru"


class I18nMiddleware(BaseMiddleware):
    """
    Injects `lang` into handler data based on the authenticated user's
    language_code. Falls back to DEFAULT_LANGUAGE if not supported.
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("user")
        lang = DEFAULT_LANGUAGE

        if user is not None:
            code = (user.language_code or DEFAULT_LANGUAGE).lower()
            # Normalize: "uk" and "ua" both map to Ukrainian (post-MVP)
            if code == "ua":
                code = "uk"
            if code in SUPPORTED_LANGUAGES:
                lang = code

        data["lang"] = lang
        return await handler(event, data)
