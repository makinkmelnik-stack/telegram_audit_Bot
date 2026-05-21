"""
Sitemap reader: supports urlset, sitemapindex, and gzipped sitemaps.
Returns a flat list of product/page URLs (loc values) up to MAX_URLS cap.
"""
from __future__ import annotations

import gzip
import io
from typing import TYPE_CHECKING

import httpx
import structlog
from lxml import etree

if TYPE_CHECKING:
    pass

logger = structlog.get_logger(__name__)

# XML namespaces used in sitemap files
_NS = {
    "sm": "http://www.sitemaps.org/schemas/sitemap/0.9",
    "image": "http://www.google.com/schemas/sitemap-image/1.1",
}

# Safety caps
MAX_URLS: int = 50_000          # hard limit on returned product URLs
MAX_INDEX_DEPTH: int = 3        # max recursion for sitemap indexes
MAX_CHILD_SITEMAPS: int = 100   # max child sitemaps per index


# ── Public API ────────────────────────────────────────────────────────────────

async def fetch_urls_from_sitemap(
    sitemap_url: str,
    client: httpx.AsyncClient,
    *,
    max_urls: int = MAX_URLS,
) -> list[str]:
    """
    Fetch all <loc> URLs from a sitemap (or sitemap index).
    Returns deduplicated list, capped at *max_urls*.
    Silently ignores network/parse errors on individual child sitemaps.
    """
    seen: set[str] = set()
    urls: list[str] = []

    await _collect(
        sitemap_url,
        client,
        depth=0,
        seen=seen,
        urls=urls,
        max_urls=max_urls,
    )

    logger.info("sitemap_fetched", url=sitemap_url, total_urls=len(urls))
    return urls


# ── Internal helpers ──────────────────────────────────────────────────────────

async def _collect(
    url: str,
    client: httpx.AsyncClient,
    *,
    depth: int,
    seen: set[str],
    urls: list[str],
    max_urls: int,
) -> None:
    """Recursively collect URLs, respecting depth and cap limits."""
    if depth > MAX_INDEX_DEPTH:
        logger.debug("sitemap_max_depth", url=url)
        return
    if len(urls) >= max_urls:
        return

    raw = await _download(url, client)
    if raw is None:
        return

    root = _parse_xml(raw, url)
    if root is None:
        return

    tag = _local_name(root.tag)

    if tag == "sitemapindex":
        await _process_index(root, url, client, depth=depth, seen=seen, urls=urls, max_urls=max_urls)
    elif tag == "urlset":
        _process_urlset(root, seen=seen, urls=urls, max_urls=max_urls)
    else:
        logger.debug("sitemap_unknown_root", tag=tag, url=url)


async def _process_index(
    root: etree._Element,
    base_url: str,
    client: httpx.AsyncClient,
    *,
    depth: int,
    seen: set[str],
    urls: list[str],
    max_urls: int,
) -> None:
    """Process <sitemapindex> — fetch and recurse into child sitemaps."""
    child_urls: list[str] = []

    for sitemap_el in root:
        if _local_name(sitemap_el.tag) != "sitemap":
            continue
        loc = _loc_text(sitemap_el)
        if loc and loc not in seen:
            child_urls.append(loc)
        if len(child_urls) >= MAX_CHILD_SITEMAPS:
            break

    logger.debug("sitemap_index_found", children=len(child_urls), parent=base_url)

    for child_url in child_urls:
        if len(urls) >= max_urls:
            break
        seen.add(child_url)
        await _collect(
            child_url,
            client,
            depth=depth + 1,
            seen=seen,
            urls=urls,
            max_urls=max_urls,
        )


def _process_urlset(
    root: etree._Element,
    *,
    seen: set[str],
    urls: list[str],
    max_urls: int,
) -> None:
    """Process <urlset> — extract all <loc> values."""
    for url_el in root:
        if _local_name(url_el.tag) != "url":
            continue
        loc = _loc_text(url_el)
        if loc and loc not in seen:
            seen.add(loc)
            urls.append(loc)
            if len(urls) >= max_urls:
                return


async def _download(url: str, client: httpx.AsyncClient) -> bytes | None:
    """Download raw bytes from *url*, handling gzip transparently."""
    try:
        resp = await client.get(url, timeout=30.0, follow_redirects=True)
        if resp.status_code != 200:
            logger.debug("sitemap_bad_status", url=url, status=resp.status_code)
            return None
        content = resp.content
    except Exception as exc:
        logger.debug("sitemap_download_error", url=url, error=str(exc))
        return None

    # Decompress if needed (server may not set Content-Encoding)
    if url.endswith(".gz") or _is_gzip(content):
        try:
            content = gzip.decompress(content)
        except Exception as exc:
            logger.debug("sitemap_gzip_error", url=url, error=str(exc))
            return None

    return content


def _parse_xml(data: bytes, url: str) -> etree._Element | None:
    """Parse raw XML bytes, returning the root element or None on error."""
    try:
        return etree.fromstring(data, parser=etree.XMLParser(recover=True))
    except Exception as exc:
        logger.debug("sitemap_xml_parse_error", url=url, error=str(exc))
        return None


def _local_name(tag: str) -> str:
    """Strip namespace from an lxml tag like '{http://...}urlset' → 'urlset'."""
    if tag.startswith("{"):
        return tag.split("}", 1)[1]
    return tag


def _loc_text(element: etree._Element) -> str | None:
    """Return stripped text of first <loc> child, or None."""
    for child in element:
        if _local_name(child.tag) == "loc":
            text = (child.text or "").strip()
            return text if text.startswith("http") else None
    return None


def _is_gzip(data: bytes) -> bool:
    """Detect gzip magic bytes."""
    return len(data) >= 2 and data[0] == 0x1F and data[1] == 0x8B
