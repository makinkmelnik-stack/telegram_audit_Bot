from dataclasses import dataclass
from typing import Any

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


@dataclass
class PageResult:
    items: list[Any]
    current_page: int
    total_pages: int
    total_items: int

    @property
    def has_prev(self) -> bool:
        return self.current_page > 1

    @property
    def has_next(self) -> bool:
        return self.current_page < self.total_pages

    @property
    def is_empty(self) -> bool:
        return self.total_items == 0

    @property
    def page_label(self) -> str:
        return f"{self.current_page}/{self.total_pages}"


class Paginator:
    def __init__(self, items: list[Any], page_size: int = 5):
        self.items = items
        self.page_size = page_size
        self.total = len(items)
        self.total_pages = max(1, (self.total + page_size - 1) // page_size)

    def get_page(self, page: int) -> PageResult:
        page = max(1, min(page, self.total_pages))
        start = (page - 1) * self.page_size
        end = start + self.page_size
        return PageResult(
            items=self.items[start:end],
            current_page=page,
            total_pages=self.total_pages,
            total_items=self.total,
        )

    def nav_keyboard(
        self,
        page: int,
        callback_prefix: str,
        back_callback: str | None = None,
    ) -> InlineKeyboardMarkup:
        result = self.get_page(page)
        builder = InlineKeyboardBuilder()

        nav_row = []
        if result.has_prev:
            nav_row.append(
                ("◀️", f"{callback_prefix}:{page - 1}")
            )

        nav_row.append((result.page_label, "noop"))

        if result.has_next:
            nav_row.append(
                ("▶️", f"{callback_prefix}:{page + 1}")
            )

        for text, cbd in nav_row:
            builder.button(text=text, callback_data=cbd)

        builder.adjust(len(nav_row))

        if back_callback:
            builder.row()
            builder.button(text="← Назад", callback_data=back_callback)

        return builder.as_markup()
