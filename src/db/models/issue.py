from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from src.db.models.audit import Audit
    from src.db.models.product import Product

ISSUE_TYPES = (
    "missing_image",
    "short_description",
    "no_price",
    "duplicate_title",
    "broken_image_link",
    "missing_meta",
    "title_length",
    "missing_schema_org",
)

ISSUE_SEVERITIES = ("critical", "warning", "info")
ISSUE_STATUSES = ("open", "ignored", "fixed")

ISSUE_TYPE_LABELS: dict[str, str] = {
    "missing_image": "🖼 Нет фото",
    "short_description": "📝 Короткое описание",
    "no_price": "💰 Нет цены",
    "duplicate_title": "🔁 Дубль title",
    "broken_image_link": "🔗 Битая ссылка на фото",
    "missing_meta": "🏷 Нет мета-тегов",
    "title_length": "📏 Длина title",
    "missing_schema_org": "🧩 Нет schema.org",
}

ISSUE_TYPE_SEVERITY: dict[str, str] = {
    "missing_image": "critical",
    "short_description": "warning",
    "no_price": "critical",
    "duplicate_title": "warning",
    "broken_image_link": "critical",
    "missing_meta": "warning",
    "title_length": "warning",
    "missing_schema_org": "info",
}


class Issue(Base, TimestampMixin):
    __tablename__ = "issues"
    __table_args__ = (
        Index("ix_issues_audit_type", "audit_id", "type"),
        Index("ix_issues_product_id", "product_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    audit_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("audits.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("products.id"), nullable=False
    )
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    message: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(16), default="open", server_default="open", nullable=False
    )

    audit: Mapped["Audit"] = relationship("Audit", back_populates="issues")
    product: Mapped["Product"] = relationship("Product")

    def __repr__(self) -> str:
        return f"<Issue id={self.id} type={self.type} status={self.status}>"

    @property
    def label(self) -> str:
        return ISSUE_TYPE_LABELS.get(self.type, self.type)
