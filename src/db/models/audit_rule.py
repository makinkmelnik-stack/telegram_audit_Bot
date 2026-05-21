from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import Base

if TYPE_CHECKING:
    from src.db.models.store import Store

DEFAULT_RULE_CONFIG: dict[str, dict] = {
    "missing_image": {},
    "short_description": {"min_length": 100},
    "no_price": {},
    "duplicate_title": {},
    "broken_image_link": {},
    "missing_meta": {},
    "title_length": {"min_length": 10, "max_length": 70},
    "missing_schema_org": {},
}


class AuditRule(Base):
    __tablename__ = "audit_rules"
    __table_args__ = (
        UniqueConstraint("store_id", "rule_type", name="uq_audit_rules_store_rule"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    store_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False
    )
    rule_type: Mapped[str] = mapped_column(String(64), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # JSON config, e.g. {"min_description_length": 150}
    config: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")

    store: Mapped["Store"] = relationship("Store", back_populates="audit_rules")

    def __repr__(self) -> str:
        return f"<AuditRule store={self.store_id} type={self.rule_type} enabled={self.is_enabled}>"
