from aiogram.fsm.state import State, StatesGroup


class SubscriptionStates(StatesGroup):
    selecting_plan = State()
    waiting_for_payment = State()
