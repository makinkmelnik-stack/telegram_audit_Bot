"""
Broken image link check.

For every unique image URL collected across all products, issues an HTTP HEAD
request (falls back to GET on 405). Images returning 4xx/5xx or network errors
are flagged as broken.

A single shared AsyncClient is used for the entire batch to maximise
connection reuse, bounded by MAX_CONCURRENT semaphore.
"""
from __future__ import annotations

import asyncio
from collections import defaultdict

import httpx
import structlog

from src.audit.checks.base import AuditIssue, BaseCheck
from src.parser.extractors.base import ParsedProduct

logger = structlog.get_logger(__name__)

_MAX_CONCURRENT = 20
_TIMEOUT = 10.0
_MAX_IMG_URL_PREVIEW = 120


class BrokenImageLinkCheck(BaseCheck):
    """HEAD-check every image URL; flag those that return 4xx/5xx or time out."""

    issue_type = "broken_image_link"

    async def run(self, products: list[ParsedProduct]) -> list[AuditIssue]:
        # Build map: image_url → list of product URLs that use it
        img_to_products: dict[str, list[str]] = defaultdict(list)
        for p in products:
            for img_url in p.images:
                if img_url.startswith("http"):
                    img_to_products[img_url].append(p.url)

        if not img_to_products:
            return []

        broken_urls = await _check_image_urls(list(img_to_products.keys()))

        # One issue per product (even if multiple broken images — avoid spam)
        issues: list[AuditIssue] = []
        reported_products: set[str] = set()
        for broken_url in broken_urls:
            for product_url in img_to_products[broken_url]:
                if product_url not in reported_products:
                    reported_products.add(product_url)
                    preview = broken_url[:_MAX_IMG_URL_PREVIEW]
                    issues.append(
                        self._issue(
                            product_url,
                            f"Битая ссылка на изображение: {preview}",
                        )
                    )

        return issues


# ── Internal helpers ──────────────────────────────────────────────────────────

async def _check_image_urls(urls: list[str]) -> list[str]:
    """Return subset of *urls* that are broken (non-200 or network error)."""
    semaphore = asyncio.Semaphore(_MAX_CONCURRENT)
    broken: list[str] = []
    lock = asyncio.Lock()

    async with httpx.AsyncClient(
        timeout=_TIMEOUT,
        follow_redirects=True,
        headers={"User-Agent": "Mozilla/5.0 (compatible; ShopAuditBot/1.0)"},
    ) as client:

        async def _probe(url: str) -> None:
            async with semaphore:
                try:
                    resp = await client.head(url)
                    if resp.status_code == 405:
                        # Server does not allow HEAD; retry with GET (range 0-0)
                        resp = await client.get(
                            url,
                            headers={"Range": "bytes=0-0"},
                        )
                    if resp.status_code >= 400:
                        async with lock:
                            broken.append(url)
                except Exception as exc:
                    logger.debug("broken_image_probe_error", url=url, error=str(exc))
                    async with lock:
                        broken.append(url)

        await asyncio.gather(*[_probe(u) for u in urls], return_exceptions=True)

    logger.debug("broken_image_check_done", total=len(urls), broken=len(broken))
    return broken
