"""
schema.org / JSON-LD extraction utilities.

Priority: @type=Product → offers → price/currency/images/sku
Also handles BreadcrumbList and @graph containers.
"""
import json


# ── JSON-LD extraction ────────────────────────────────────────────────────────

def extract_json_ld(html: str) -> list[dict]:
    """Return all valid JSON-LD objects found in the page."""
    from selectolax.parser import HTMLParser

    tree = HTMLParser(html)
    results: list[dict] = []

    for script in tree.css("script[type='application/ld+json']"):
        raw = script.text(strip=True)
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            continue

        if isinstance(data, list):
            results.extend(d for d in data if isinstance(d, dict))
        elif isinstance(data, dict):
            results.append(data)

    return results


def find_product(schemas: list[dict]) -> dict | None:
    """Return first schema.org Product, searching top-level and @graph."""
    for schema in schemas:
        candidate = _pick_product(schema)
        if candidate:
            return candidate
    return None


def _pick_product(obj: dict) -> dict | None:
    schema_type = obj.get("@type", "")
    if _is_type(schema_type, "Product"):
        return obj
    # Flatten @graph
    for item in obj.get("@graph", []):
        if isinstance(item, dict) and _is_type(item.get("@type", ""), "Product"):
            return item
    return None


def _is_type(value: str | list, target: str) -> bool:
    if isinstance(value, list):
        return target in value
    return value == target


# ── Price ─────────────────────────────────────────────────────────────────────

def extract_price_from_product(product: dict) -> tuple[float | None, str | None]:
    """Return (price, currency) from schema.org Product.offers."""
    offers = product.get("offers", {})
    if isinstance(offers, list):
        offers = offers[0] if offers else {}

    raw_price = (
        offers.get("price")
        or offers.get("lowPrice")
        or product.get("price")
    )
    currency = offers.get("priceCurrency") or None

    price: float | None = None
    if raw_price is not None:
        try:
            normalized = str(raw_price).strip().replace(",", ".").replace(" ", "")
            price = float(normalized)
            if price <= 0 or price > 1_000_000_000:
                price = None
        except (ValueError, TypeError):
            pass

    return price, currency


# ── Images ────────────────────────────────────────────────────────────────────

def extract_images_from_product(product: dict) -> list[str]:
    """Return a list of image URLs from schema.org Product."""
    raw = product.get("image", [])

    if isinstance(raw, str):
        return [raw] if raw.startswith("http") else []

    if isinstance(raw, dict):
        url = raw.get("url") or raw.get("contentUrl") or ""
        return [url] if url.startswith("http") else []

    if isinstance(raw, list):
        result: list[str] = []
        for item in raw:
            if isinstance(item, str) and item.startswith("http"):
                result.append(item)
            elif isinstance(item, dict):
                url = item.get("url") or item.get("contentUrl") or ""
                if url.startswith("http"):
                    result.append(url)
        return result

    return []


# ── Breadcrumbs ───────────────────────────────────────────────────────────────

def find_breadcrumbs(schemas: list[dict]) -> list[str]:
    """Return breadcrumb labels from BreadcrumbList."""
    for schema in schemas:
        crumbs = _extract_crumbs(schema)
        if crumbs:
            return crumbs
    return []


def _extract_crumbs(obj: dict) -> list[str]:
    if _is_type(obj.get("@type", ""), "BreadcrumbList"):
        return _parse_crumb_items(obj.get("itemListElement", []))

    # Check @graph
    for item in obj.get("@graph", []):
        if isinstance(item, dict) and _is_type(item.get("@type", ""), "BreadcrumbList"):
            return _parse_crumb_items(item.get("itemListElement", []))

    return []


def _parse_crumb_items(items: list) -> list[str]:
    result: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = (
            item.get("name")
            or (item.get("item") or {}).get("name")
            or ""
        )
        if name:
            result.append(str(name).strip())
    return result
