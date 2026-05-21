"""
Parser orchestrator.

Wires together:
  sitemap  →  crawler  →  extractor  →  list[ParsedProduct]

Designed to be called from Celery tasks (Step 5).
Does NOT touch the database — persistence is the caller's responsibility.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Awaitable, Callable

import structlog

from src.parser.crawler import CrawlerConfig, ProductCrawler
from src.parser.extractors.base import ParsedProduct
from src.parser.extractors.product import extract_product
from src.parser.sitemap import fetch_urls_from_sitemap

logger = structlog.get_logger(__name__)

# Maximum pages to crawl per run (safety guard for huge sites)
_DEFAULT_MAX_PAGES = 50_000

# Progress callback type:  async (done: int, total: int) -> None
ProgressCallback = Callable[[int, int], Awaitable[None]]


# ── Result container ──────────────────────────────────────────────────────────

@dataclass
class ParseRun:
    """Complete result of one parse run for a store."""
    products: list[ParsedProduct] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)           # (url, reason) formatted
    skipped_robots: int = 0
    total_urls: int = 0

    @property
    def ok_count(self) -> int:
        return len(self.products)

    @property
    def error_count(self) -> int:
        return len(self.errors)

    @property
    def success_rate(self) -> float:
        if self.total_urls == 0:
            return 0.0
        return self.ok_count / self.total_urls


# ── Main entry point ──────────────────────────────────────────────────────────

async def parse_store_products(
    sitemap_url: str,
    *,
    crawler_config: CrawlerConfig | None = None,
    max_pages: int = _DEFAULT_MAX_PAGES,
    progress_cb: ProgressCallback | None = None,
) -> ParseRun:
    """
    Full parse pipeline for a store:

    1. Fetch all product URLs from *sitemap_url*
    2. Crawl each URL (async, rate-limited, robots-aware)
    3. Extract structured data from each HTML response
    4. Return ParseRun with products + error list

    *progress_cb* — called after every fetched page with (done, total).
    Set to None to disable progress reporting.
    """
    run = ParseRun()
    cfg = crawler_config or CrawlerConfig()

    # ── Step 1: collect URLs ──────────────────────────────────────────────
    logger.info("parse_run_start", sitemap=sitemap_url)

    import httpx
    async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as probe_client:
        all_urls = await fetch_urls_from_sitemap(
            sitemap_url,
            probe_client,
            max_urls=max_pages,
        )

    if not all_urls:
        logger.warning("parse_run_no_urls", sitemap=sitemap_url)
        run.errors.append(f"sitemap returned 0 URLs: {sitemap_url}")
        return run

    # Cap to max_pages (sitemap module already caps, but guard again)
    all_urls = all_urls[:max_pages]
    run.total_urls = len(all_urls)
    logger.info("parse_run_urls_collected", count=run.total_urls)

    # ── Step 2 + 3: crawl + extract ───────────────────────────────────────
    async with ProductCrawler(cfg) as crawler:
        fetch_results = await crawler.fetch_many(
            all_urls,
            progress_cb=progress_cb,
        )

    for result in fetch_results:
        if result.skipped_robots:
            run.skipped_robots += 1
            continue

        if not result.ok:
            reason = result.error or f"HTTP {result.status_code}"
            run.errors.append(f"{result.url} → {reason}")
            continue

        # Extract structured product data
        try:
            assert result.html is not None
            product = extract_product(result.html, result.url)
            product.http_status = result.status_code
            run.products.append(product)
        except Exception as exc:
            logger.warning("parse_extract_error", url=result.url, error=str(exc))
            run.errors.append(f"{result.url} → extract error: {exc}")

    logger.info(
        "parse_run_done",
        sitemap=sitemap_url,
        total=run.total_urls,
        ok=run.ok_count,
        errors=run.error_count,
        skipped_robots=run.skipped_robots,
    )
    return run


# ── Convenience wrapper for single URL ───────────────────────────────────────

async def fetch_product_urls(
    sitemap_url: str,
    *,
    max_urls: int = _DEFAULT_MAX_PAGES,
) -> list[str]:
    """
    Return raw product URLs from a sitemap without crawling them.
    Useful for counting products before starting a full audit.
    """
    import httpx
    async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as client:
        return await fetch_urls_from_sitemap(sitemap_url, client, max_urls=max_urls)
