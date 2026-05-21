from dataclasses import dataclass

from src.core.config import settings


@dataclass(frozen=True)
class TariffLimits:
    max_stores: int
    max_products: int
    max_audits_per_month: int  # 0 = unlimited
    can_schedule: bool
    can_export_csv: bool
    can_team_access: bool


TARIFF_LIMITS: dict[str, TariffLimits] = {
    "free": TariffLimits(
        max_stores=settings.free_plan_max_stores,
        max_products=settings.free_plan_max_products,
        max_audits_per_month=settings.free_plan_max_audits_per_month,
        can_schedule=False,
        can_export_csv=True,
        can_team_access=False,
    ),
    "pro": TariffLimits(
        max_stores=settings.pro_plan_max_stores,
        max_products=settings.pro_plan_max_products,
        max_audits_per_month=settings.pro_plan_max_audits_per_month,
        can_schedule=True,
        can_export_csv=True,
        can_team_access=False,
    ),
    "agency": TariffLimits(
        max_stores=settings.agency_plan_max_stores,
        max_products=settings.agency_plan_max_products,
        max_audits_per_month=settings.agency_plan_max_audits_per_month,
        can_schedule=True,
        can_export_csv=True,
        can_team_access=True,
    ),
    "admin": TariffLimits(
        max_stores=9999,
        max_products=9_999_999,
        max_audits_per_month=0,
        can_schedule=True,
        can_export_csv=True,
        can_team_access=True,
    ),
}

PLAN_PRICES: dict[str, dict[str, float]] = {
    "pro": {"usd": 9.00, "rub": 890.00},
    "agency": {"usd": 29.00, "rub": 2890.00},
}


def get_limits(role: str) -> TariffLimits:
    return TARIFF_LIMITS.get(role, TARIFF_LIMITS["free"])


def is_unlimited_audits(role: str) -> bool:
    return get_limits(role).max_audits_per_month == 0
