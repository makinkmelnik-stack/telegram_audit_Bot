from functools import lru_cache
from typing import Literal

from pydantic import computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── App ──────────────────────────────────────────────────────────────
    app_env: Literal["development", "production"] = "development"
    debug: bool = True
    log_level: str = "INFO"
    sentry_dsn: str = ""

    # ── Telegram ─────────────────────────────────────────────────────────
    bot_token: str
    telegram_webhook_secret: str = ""
    webhook_base_url: str = ""

    @computed_field
    @property
    def webhook_url(self) -> str:
        if self.webhook_base_url:
            return f"{self.webhook_base_url}/api/telegram/webhook"
        return ""

    # ── PostgreSQL ───────────────────────────────────────────────────────
    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_db: str = "shopauditbot"
    postgres_user: str = "shopauditbot"
    postgres_password: str = "shopauditbot_dev"

    @computed_field
    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @computed_field
    @property
    def database_url_sync(self) -> str:
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    # ── Redis ────────────────────────────────────────────────────────────
    redis_host: str = "redis"
    redis_port: int = 6379
    redis_password: str = ""
    redis_db: int = 0

    @computed_field
    @property
    def redis_url(self) -> str:
        auth = f":{self.redis_password}@" if self.redis_password else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_db}"

    @computed_field
    @property
    def celery_broker_url(self) -> str:
        return self.redis_url

    @computed_field
    @property
    def celery_result_backend(self) -> str:
        auth = f":{self.redis_password}@" if self.redis_password else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/1"

    # ── JWT ──────────────────────────────────────────────────────────────
    jwt_secret_key: str = "change-this-secret-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    # ── Admin ────────────────────────────────────────────────────────────
    admin_username: str = "admin"
    admin_password: str = "admin"

    # ── Payments ─────────────────────────────────────────────────────────
    yukassa_shop_id: str = ""
    yukassa_secret_key: str = ""
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    tg_stars_provider_token: str = ""

    # ── Parser ───────────────────────────────────────────────────────────
    parser_rate_limit: float = 1.0  # requests per second per domain
    parser_timeout: int = 10  # seconds per URL

    # ── Tariff limits ────────────────────────────────────────────────────
    free_plan_max_products: int = 500
    free_plan_max_stores: int = 1
    free_plan_max_audits_per_month: int = 5

    pro_plan_max_products: int = 50_000
    pro_plan_max_stores: int = 10
    pro_plan_max_audits_per_month: int = 0  # 0 = unlimited

    agency_plan_max_products: int = 500_000
    agency_plan_max_stores: int = 50
    agency_plan_max_audits_per_month: int = 0  # 0 = unlimited

    # ── Report UX ────────────────────────────────────────────────────────
    report_items_per_page: int = 5
    # Threshold for marking a report as urgent (% of products with issues)
    urgent_issues_threshold_pct: float = 10.0

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper = v.upper()
        if upper not in allowed:
            raise ValueError(f"log_level must be one of {allowed}")
        return upper


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
