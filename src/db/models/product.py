from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import Base

if TYPE_CHECKING:
    from src.db.models.store import Store


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("store_id", "url", name="uq_products_store_url"),
        Index("ix_products_store_id", "store_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    store_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False
    )
    url: Mapped[str] = mapped_column(String(512), nullable=False)
    sku: Mapped[str | None] = mapped_column(String(128))
    title: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    price: Mapped[float | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str | None] = mapped_column(String(8))
    # JSON array of image URLs: ["https://...", ...]
    images: Mapped[dict | None] = mapped_column(JSONB)
    meta_title: Mapped[str | None] = mapped_column(String(256))
    meta_description: Mapped[str | None] = mapped_column(Text)
    has_schema_org: Mapped[bool | None] = mapped_column(Boolean)
    # MD5/SHA1 hash of raw HTML to detect changes between audits
    raw_html_hash: Mapped[str | None] = mapped_column(String(64))
    last_parsed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    store: Mapped["Store"] = relationship("Store", back_populates="products")

    def __repr__(self) -> str:
        return f"<Product id={self.id} url={self.url}>"

    @property
    def image_urls(self) -> list[str]:
        if isinstance(self.images, list):
            return self.images
        return []
