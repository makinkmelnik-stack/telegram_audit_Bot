from aiogram.fsm.state import State, StatesGroup


class AddStoreStates(StatesGroup):
    waiting_for_url = State()
    waiting_for_sitemap = State()  # when auto-detection fails


class EditStoreStates(StatesGroup):
    waiting_for_new_name = State()
