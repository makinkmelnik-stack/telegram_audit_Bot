from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from src.db.models.issue import Issue
    from src.db.models.store import Store
    from src.db.models.user import User

# pending → running → completed | failed
AUDIT_STATUSES = ("pending", "running", "completed", "failed")


class Audit(Base, TimestampMixin):
    __tablename__ = "audits"
    __table_args__ = (Index("ix_audits_store_started", "store_id", "started_at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    store_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(16), default="pending", server_default="pending", nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    products_total: Mapped[int | None] = mapped_column(Integer)
    products_with_issues: Mapped[int | None] = mapped_column(Integer)
    issues_count: Mapped[int | None] = mapped_column(Integer)
    error_message: Mapped[str | None] = mapped_column(Text)

    store: Mapped["Store"] = relationship("Store", back_populates="audits")
    user: Mapped["User"] = relationship("User")
    issues: Mapped[list["Issue"]] = relationship(
        "Issue", back_populates="audit", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Audit id={self.id} store_id={self.store_id} status={self.status}>"

    @property
    def health_pct(self) -> float:
        if not self.products_total:
            return 100.0
        healthy = self.products_total - (self.products_with_issues or 0)
        return round(healthy / self.products_total * 100, 1)
