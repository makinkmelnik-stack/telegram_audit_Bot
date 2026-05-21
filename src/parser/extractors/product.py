"""
Main product HTML extractor.

Priority chain per field:
  schema.org JSON-LD  >  OpenGraph  >  HTML meta  >  HTML body elements
"""
import hashlib
import re
from urllib.parse import urljoin, urlparse

from selectolax.parser import HTMLParser, Node

from src.parser.extractors.base import ParsedProduct
from src.parser.extractors.opengraph import extract_opengraph
from src.parser.extractors.schema_org import (
    extract_images_from_product,
    extract_json_ld,
    extract_price_from_product,
    find_breadcrumbs,
    find_product,
)

# CSS selectors for price elements — ordered by reliability
_PRICE_SELECTORS = [
    "[itemprop='price']",
    ".price-current",
    ".price__current",
    ".current-price",
    ".product-price__current",
    ".regular-price",
    ".product__price",
    ".offer-price",
    ".price",
    "[class*='price'][class*='sale']",
    "[class*='price'][class*='current']",
    "[class*='price']",
]

# Galleries to scan for product images
_GALLERY_SELECTORS = [
    ".product-gallery img",
    ".product-images img",
    ".product-photo img",
    ".product__media img",
    ".gallery img",
    ".swiper-slide img",
    ".carousel-item img",
    "[class*='product'][class*='image'] img",
    "[class*='product'][class*='photo'] img",
    ".woocommerce-product-gallery img",
    ".product-single__photo img",
]

# Breadcrumb container selectors
_BREADCRUMB_SELECTORS = [
    "[aria-label='breadcrumb'] a",
    "[aria-label='Breadcrumb'] a",
    ".breadcrumb a",
    ".breadcrumbs a",
    ".breadcrumb li",
    ".breadcrumbs li",
    "[class*='breadcrumb'] a",
    "[itemtype*='BreadcrumbList'] [itemprop='name']",
]

_CLEAN_PRICE_RE = re.compile(r"[^\d.,]")


def extract_product(html: str, url: str) -> ParsedProduct:
    """Extract all available product fields from a raw HTML string."""
    tree = HTMLParser(html)
    schemas = extract_json_ld(html)
    product_schema = find_product(schemas)
    og = extract_opengraph(html)

    has_schema_org = product_schema is not None

    # ── Title ─────────────────────────────────────────────────────────────
    title = (
        _str(product_schema, "name") if product_schema else None
    ) or og.get("title") or _meta(tree, "title") or _tag_text(tree, "h1") or _tag_text(tree, "title")

    # ── Description ───────────────────────────────────────────────────────
    description = (
        _str(product_schema, "description") if product_schema else None
    ) or og.get("description") or _meta(tree, "description")

    # ── Price ─────────────────────────────────────────────────────────────
    if product_schema:
        price, currency = extract_price_from_product(product_schema)
    else:
        price, currency = None, None

    if price is None:
        price, currency = _price_from_html(tree)

    # ── Images ────────────────────────────────────────────────────────────
    images: list[str] = []

    if product_schema:
        images = extract_images_from_product(product_schema)

    if not images:
        og_image = og.get("image")
        if og_image:
            images = [og_image]

    if not images:
        images = _images_from_html(tree, url)

    # ── SKU ───────────────────────────────────────────────────────────────
    sku = (
        (product_schema.get("sku") or product_schema.get("mpn") if product_schema else None)
        or _node_attr(tree, "[itemprop='sku']", "content")
        or _node_attr(tree, "[data-sku]", "data-sku")
        or _node_attr(tree, "[data-product-id]", "data-product-id")
        or _node_attr(tree, "[data-id]", "data-id")
    )

    # ── Meta ──────────────────────────────────────────────────────────────
    meta_title = _meta(tree, "title") or _tag_text(tree, "title")
    meta_description = _meta(tree, "description") or og.get("description")

    # ── Breadcrumbs ───────────────────────────────────────────────────────
    breadcrumbs = find_breadcrumbs(schemas) or _breadcrumbs_from_html(tree)

    return ParsedProduct(
        url=url,
        title=_clean(title),
        description=_clean(description),
        price=price,
        currency=currency,
        images=images[:10],
        sku=_clean(sku),
        meta_title=_clean(meta_title),
        meta_description=_clean(meta_description),
        has_schema_org=has_schema_org,
        breadcrumbs=[b for b in breadcrumbs if b][:5],
        raw_html_hash=hashlib.md5(html.encode("utf-8", errors="replace")).hexdigest(),
    )


# ── Helpers ───────────────────────────────────────────────────────────────────

def _str(d: dict, key: str) -> str | None:
    v = d.get(key)
    return str(v).strip() if v else None


def _tag_text(tree: HTMLParser, tag: str) -> str | None:
    node = tree.css_first(tag)
    if node is None:
        return None
    text = node.text(strip=True)
    return text if text else None


def _meta(tree: HTMLParser, name: str) -> str | None:
    """Get <meta name="{name}" content="..."> or <meta property="{name}">."""
    for selector in (
        f"meta[name='{name}']",
        f'meta[name="{name}"]',
        f"meta[property='{name}']",
    ):
        node = tree.css_first(selector)
        if node:
            content = node.attributes.get("content", "").strip()
            if content:
                return content
    return None


def _node_attr(tree: HTMLParser, selector: str, attr: str) -> str | None:
    node = tree.css_first(selector)
    if node is None:
        return None
    v = node.attributes.get(attr, "").strip()
    return v if v else None


def _clean(text: str | None) -> str | None:
    if not text:
        return None
    cleaned = " ".join(text.split())
    return cleaned if cleaned else None


def _price_from_html(tree: HTMLParser) -> tuple[float | None, str | None]:
    """Extract price from common HTML price element patterns."""
    for selector in _PRICE_SELECTORS:
        node = tree.css_first(selector)
        if node is None:
            continue

        # Prefer structured content attribute (microdata)
        raw = node.attributes.get("content") or node.text(strip=True)
        if not raw:
            continue

        parsed = _parse_price_string(raw)
        if parsed is not None:
            return parsed, None

    return None, None


def _parse_price_string(raw: str) -> float | None:
    """Convert a raw price string like '1 234,56 ₽' to a float."""
    # Strip non-numeric except digits, comma, dot
    cleaned = _CLEAN_PRICE_RE.sub("", raw.strip())
    if not cleaned:
        return None

    # "1.234,56" European format → 1234.56
    if "," in cleaned and "." in cleaned:
        if cleaned.index(".") < cleaned.index(","):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        # Could be decimal "1234,56" or thousand "1,234"
        parts = cleaned.split(",")
        if len(parts) == 2 and len(parts[1]) <= 2:
            cleaned = cleaned.replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")

    try:
        price = float(cleaned)
        if 0 < price < 100_000_000:
            return price
    except ValueError:
        pass
    return None


def _images_from_html(tree: HTMLParser, base_url: str) -> list[str]:
    """Extract product images via gallery CSS patterns."""
    # itemprop="image" first
    for node in tree.css("[itemprop='image']"):
        src = node.attributes.get("src") or node.attributes.get("content")
        if src and not src.startswith("data:"):
            return [_abs(src, base_url)]

    # Gallery selectors
    for selector in _GALLERY_SELECTORS:
        nodes = tree.css(selector)
        if not nodes:
            continue
        found: list[str] = []
        for node in nodes[:8]:
            src = (
                node.attributes.get("src")
                or node.attributes.get("data-src")
                or node.attributes.get("data-lazy-src")
                or node.attributes.get("data-original")
            )
            if src and not src.startswith("data:"):
                found.append(_abs(src, base_url))
        if found:
            return found

    return []


def _breadcrumbs_from_html(tree: HTMLParser) -> list[str]:
    """Extract breadcrumb labels from common HTML patterns."""
    for selector in _BREADCRUMB_SELECTORS:
        nodes = tree.css(selector)
        if not nodes:
            continue
        texts = [n.text(strip=True) for n in nodes if n.text(strip=True)]
        if len(texts) >= 2:
            return texts

    return []


def _abs(url: str, base: str) -> str:
    """Convert a possibly relative URL to absolute."""
    if url.startswith("//"):
        scheme = urlparse(base).scheme or "https"
        return f"{scheme}:{url}"
    if url.startswith("http"):
        return url
    return urljoin(base, url)
