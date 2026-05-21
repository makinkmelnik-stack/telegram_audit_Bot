"""
Shared data structures for the parser layer.
ParsedProduct is the in-memory representation produced by the crawler;
it is later persisted to the `products` table by the audit task.
"""
from dataclasses import dataclass, field


@dataclass
class ParsedProduct:
    url: str

    title: str | None = None
    description: str | None = None
    price: float | None = None
    currency: str | None = None
    images: list[str] = field(default_factory=list)
    sku: str | None = None

    meta_title: str | None = None
    meta_description: str | None = None

    has_schema_org: bool = False
    breadcrumbs: list[str] = field(default_factory=list)

    # MD5 hex digest of the raw HTML — used to detect changes between audits
    raw_html_hash: str | None = None

    # HTTP status of the page fetch
    http_status: int | None = None

    @property
    def has_images(self) -> bool:
        return bool(self.images)

    @property
    def description_length(self) -> int:
        return len(self.description) if self.description else 0

    @property
    def title_length(self) -> int:
        return len(self.title) if self.title else 0

    @property
    def has_price(self) -> bool:
        return self.price is not None and self.price > 0


@dataclass
class FetchResult:
    url: str
    html: str | None
    status_code: int | None
    error: str | None
    skipped_robots: bool = False

    @property
    def ok(self) -> bool:
        return self.html is not None and not self.skipped_robots
