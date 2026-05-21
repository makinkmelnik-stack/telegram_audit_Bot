"""
Catch-all handler for any unrecognised ReplyKeyboard text.
Specific button handlers live in their own routers (reports, stores, etc.)
and are registered before this one — so this fires only for unknown text.
"""
from aiogram import Router
from aiogram.types import Message

router = Router(name="menu")
