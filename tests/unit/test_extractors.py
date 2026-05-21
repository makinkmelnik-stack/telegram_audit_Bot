"""
Unit tests for HTML/schema.org/OpenGraph extraction.
No network, no database — pure string fixtures.
"""
import json

import pytest

from src.parser.extractors.opengraph import extract_opengraph
from src.parser.extractors.product import _parse_price_string, extract_product
from src.parser.extractors.schema_org import (
    extract_images_from_product,
    extract_json_ld,
    extract_price_from_product,
    find_breadcrumbs,
    find_product,
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _ld(obj: dict) -> str:
    """Embed a dict as JSON-LD script in minimal HTML."""
    raw = json.dumps(obj, ensure_ascii=False)
    return f'<html><head><script type="application/ld+json">{raw}</script></head><body></body></html>'


# ── extract_json_ld ───────────────────────────────────────────────────────────

def test_extract_json_ld_basic():
    html = _ld({"@type": "Product", "name": "Test"})
    result = extract_json_ld(html)
    assert len(result) == 1
    assert result[0]["name"] == "Test"


def test_extract_json_ld_array():
    raw = json.dumps([{"@type": "Product"}, {"@type": "BreadcrumbList"}])
    html = f'<html><head><script type="application/ld+json">{raw}</script></head></html>'
    result = extract_json_ld(html)
    assert len(result) == 2


def test_extract_json_ld_invalid_json():
    html = '<html><head><script type="application/ld+json">{broken json</script></head></html>'
    result = extract_json_ld(html)
    assert result == []


def test_extract_json_ld_empty_page():
    assert extract_json_ld("<html></html>") == []


# ── find_product ──────────────────────────────────────────────────────────────

def test_find_product_direct():
    schemas = [{"@type": "Product", "name": "Widget"}]
    p = find_product(schemas)
    assert p is not None
    assert p["name"] == "Widget"


def test_find_product_in_graph():
    schemas = [
        {
            "@context": "https://schema.org",
            "@graph": [
                {"@type": "WebSite"},
                {"@type": "Product", "name": "GraphWidget"},
            ],
        }
    ]
    p = find_product(schemas)
    assert p is not None
    assert p["name"] == "GraphWidget"


def test_find_product_not_found():
    schemas = [{"@type": "Organization"}]
    assert find_product(schemas) is None


def test_find_product_type_array():
    schemas = [{"@type": ["Product", "Thing"], "name": "Multi"}]
    p = find_product(schemas)
    assert p is not None


# ── extract_price_from_product ────────────────────────────────────────────────

def test_price_from_offers():
    product = {"offers": {"price": "999.00", "priceCurrency": "RUB"}}
    price, currency = extract_price_from_product(product)
    assert price == 999.0
    assert currency == "RUB"


def test_price_from_offers_list():
    product = {"offers": [{"price": 1490, "priceCurrency": "USD"}]}
    price, currency = extract_price_from_product(product)
    assert price == 1490.0
    assert currency == "USD"


def test_price_low_price():
    product = {"offers": {"lowPrice": "500", "priceCurrency": "EUR"}}
    price, currency = extract_price_from_product(product)
    assert price == 500.0


def test_price_zero_returns_none():
    product = {"offers": {"price": "0", "priceCurrency": "RUB"}}
    price, _ = extract_price_from_product(product)
    assert price is None


def test_price_string_with_comma():
    product = {"offers": {"price": "1 990,00"}}
    price, _ = extract_price_from_product(product)
    # After comma→dot + strip spaces: float("1990.00") = 1990.0
    assert price == 1990.0


# ── extract_images_from_product ───────────────────────────────────────────────

def test_images_string():
    product = {"image": "https://cdn.example.com/img.jpg"}
    imgs = extract_images_from_product(product)
    assert imgs == ["https://cdn.example.com/img.jpg"]


def test_images_dict():
    product = {"image": {"url": "https://cdn.example.com/a.jpg"}}
    imgs = extract_images_from_product(product)
    assert len(imgs) == 1


def test_images_list():
    product = {
        "image": [
            "https://cdn.example.com/1.jpg",
            {"url": "https://cdn.example.com/2.jpg"},
            "not-a-url",
        ]
    }
    imgs = extract_images_from_product(product)
    assert len(imgs) == 2


def test_images_relative_url_excluded():
    product = {"image": "/relative/image.jpg"}
    imgs = extract_images_from_product(product)
    assert imgs == []


# ── find_breadcrumbs ──────────────────────────────────────────────────────────

def test_breadcrumbs_from_schema():
    schemas = [
        {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Каталог"},
                {"@type": "ListItem", "position": 2, "name": "Электроника"},
                {"@type": "ListItem", "position": 3, "name": "Смартфоны"},
            ],
        }
    ]
    crumbs = find_breadcrumbs(schemas)
    assert crumbs == ["Каталог", "Электроника", "Смартфоны"]


def test_breadcrumbs_from_graph():
    schemas = [
        {
            "@graph": [
                {
                    "@type": "BreadcrumbList",
                    "itemListElement": [
                        {"name": "Home"},
                        {"name": "Shop"},
                    ],
                }
            ]
        }
    ]
    crumbs = find_breadcrumbs(schemas)
    assert crumbs == ["Home", "Shop"]


def test_breadcrumbs_empty():
    assert find_breadcrumbs([{"@type": "Product"}]) == []


# ── extract_opengraph ─────────────────────────────────────────────────────────

def test_opengraph_basic():
    html = """<html><head>
        <meta property="og:title" content="Product Title"/>
        <meta property="og:description" content="Buy now"/>
        <meta property="og:image" content="https://cdn.example.com/og.jpg"/>
    </head></html>"""
    og = extract_opengraph(html)
    assert og["title"] == "Product Title"
    assert og["description"] == "Buy now"
    assert og["image"] == "https://cdn.example.com/og.jpg"


def test_opengraph_twitter_fallback():
    html = """<html><head>
        <meta name="twitter:title" content="Tweet Title"/>
        <meta name="twitter:description" content="Tweet desc"/>
    </head></html>"""
    og = extract_opengraph(html)
    assert og.get("title") == "Tweet Title"


def test_opengraph_og_wins_over_twitter():
    html = """<html><head>
        <meta property="og:title" content="OG Title"/>
        <meta name="twitter:title" content="Twitter Title"/>
    </head></html>"""
    og = extract_opengraph(html)
    assert og["title"] == "OG Title"


def test_opengraph_empty():
    assert extract_opengraph("<html></html>") == {}


# ── extract_product (full pipeline) ──────────────────────────────────────────

_SCHEMA_ORG_HTML = """<!DOCTYPE html>
<html>
<head>
  <title>Ignored title tag</title>
  <meta name="description" content="HTML meta description"/>
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@type": "Product",
    "name": "Смартфон Premium X",
    "description": "Отличный смартфон с большим экраном и мощным процессором.",
    "sku": "SPX-001",
    "image": ["https://cdn.example.com/a.jpg", "https://cdn.example.com/b.jpg"],
    "offers": {
      "@type": "Offer",
      "price": "29990.00",
      "priceCurrency": "RUB"
    }
  }
  </script>
  <meta name="title" content="Смартфон Premium X | Shop"/>
</head>
<body><h1>Смартфон Premium X</h1></body>
</html>"""


def test_extract_product_schema_org_priority():
    p = extract_product(_SCHEMA_ORG_HTML, "https://shop.example.com/product/1")
    assert p.title == "Смартфон Premium X"
    assert p.price == 29990.0
    assert p.currency == "RUB"
    assert len(p.images) == 2
    assert p.sku == "SPX-001"
    assert p.has_schema_org is True


def test_extract_product_opengraph_fallback():
    html = """<html><head>
        <meta property="og:title" content="OG Product"/>
        <meta property="og:description" content="Nice product"/>
        <meta property="og:image" content="https://cdn.example.com/og.jpg"/>
        <meta name="title" content="OG Product | Store"/>
        <meta name="description" content="Nice product"/>
    </head><body></body></html>"""
    p = extract_product(html, "https://shop.example.com/p/2")
    assert p.title == "OG Product"
    assert p.description == "Nice product"
    assert p.images == ["https://cdn.example.com/og.jpg"]
    assert p.has_schema_org is False


def test_extract_product_html_fallback():
    html = """<html><head>
        <title>HTML Title Tag</title>
        <meta name="description" content="HTML description text"/>
    </head>
    <body>
        <h1>H1 Title</h1>
        <span itemprop="price">499</span>
    </body></html>"""
    p = extract_product(html, "https://shop.example.com/p/3")
    # h1 or title fallback
    assert p.title in ("HTML Title Tag", "H1 Title")
    assert p.description == "HTML description text"


def test_extract_product_hash_computed():
    html = "<html><body>test</body></html>"
    p = extract_product(html, "https://example.com/")
    assert p.raw_html_hash is not None
    assert len(p.raw_html_hash) == 32  # MD5 hex


def test_extract_product_image_cap():
    """Images are capped at 10."""
    image_urls = [f"https://cdn.example.com/{i}.jpg" for i in range(15)]
    product_ld = {
        "@type": "Product",
        "name": "Test",
        "image": image_urls,
    }
    html = _ld(product_ld)
    p = extract_product(html, "https://example.com/p")
    assert len(p.images) <= 10


def test_extract_product_breadcrumbs_from_schema():
    html = """<html><head>
        <script type="application/ld+json">
        [
          {"@type": "Product", "name": "Widget"},
          {"@type": "BreadcrumbList", "itemListElement": [
            {"name": "Home"}, {"name": "Tools"}, {"name": "Widget"}
          ]}
        ]
        </script>
    </head><body></body></html>"""
    p = extract_product(html, "https://example.com/widget")
    assert p.breadcrumbs == ["Home", "Tools", "Widget"]
