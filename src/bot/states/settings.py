from aiogram.fsm.state import State, StatesGroup


class SettingsStates(StatesGroup):
    changing_language = State()
