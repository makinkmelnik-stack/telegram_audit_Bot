from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from src.db.models.audit import Audit
    from src.db.models.audit_rule import AuditRule
    from src.db.models.product import Product
    from src.db.models.user import User


class Store(Base, TimestampMixin):
    __tablename__ = "stores"
    __table_args__ = (Index("ix_stores_user_id", "user_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    url: Mapped[str] = mapped_column(String(512), nullable=False)
    sitemap_url: Mapped[str | None] = mapped_column(String(512))
    # daily | weekly | manual | custom
    audit_schedule: Mapped[str] = mapped_column(
        String(32), default="manual", server_default="manual"
    )
    # cron expression for custom schedule, e.g. "0 3 * * 1"
    schedule_cron: Mapped[str | None] = mapped_column(String(64))
    products_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    user: Mapped["User"] = relationship("User", back_populates="stores")
    products: Mapped[list["Product"]] = relationship(
        "Product", back_populates="store", cascade="all, delete-orphan"
    )
    audits: Mapped[list["Audit"]] = relationship(
        "Audit", back_populates="store", cascade="all, delete-orphan"
    )
    audit_rules: Mapped[list["AuditRule"]] = relationship(
        "AuditRule", back_populates="store", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Store id={self.id} url={self.url}>"
