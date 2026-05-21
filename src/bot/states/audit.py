from aiogram.fsm.state import State, StatesGroup


class AuditStates(StatesGroup):
    confirming_start = State()
