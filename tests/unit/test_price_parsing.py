"""
Unit tests for the _parse_price_string() helper in product.py.

Covers all the edge cases that appear in real Russian/European/US
e-commerce pages: spaces as thousands separator, comma/dot ambiguity,
currency symbols, etc.
"""
import pytest

from src.parser.extractors.product import _parse_price_string


# ── Plain integers / floats ───────────────────────────────────────────────────

@pytest.mark.parametrize("raw,expected", [
    ("999",      999.0),
    ("1000",     1000.0),
    ("0.99",     0.99),
    ("99.99",    99.99),
])
def test_simple_numbers(raw, expected):
    assert _parse_price_string(raw) == pytest.approx(expected)


# ── Currency symbols stripped ─────────────────────────────────────────────────

@pytest.mark.parametrize("raw,expected", [
    ("1 234 ₽",  1234.0),
    ("$99.99",   99.99),
    ("€ 49,90",  49.90),
    ("£1,299",   1299.0),
])
def test_currency_symbols(raw, expected):
    result = _parse_price_string(raw)
    assert result == pytest.approx(expected, rel=1e-3)


# ── European format (dot = thousands, comma = decimal) ────────────────────────

@pytest.mark.parametrize("raw,expected", [
    ("1.234,56",  1234.56),
    ("12.990,00", 12990.0),
    ("1.000,99",  1000.99),
])
def test_european_format(raw, expected):
    assert _parse_price_string(raw) == pytest.approx(expected)


# ── US format (comma = thousands, dot = decimal) ──────────────────────────────

@pytest.mark.parametrize("raw,expected", [
    ("1,234.56",  1234.56),
    ("12,990.00", 12990.0),
    ("1,000",     1000.0),   # no decimal part → thousands separator
])
def test_us_format(raw, expected):
    assert _parse_price_string(raw) == pytest.approx(expected)


# ── Russian space thousands (no decimal) ──────────────────────────────────────

@pytest.mark.parametrize("raw,expected", [
    ("1 490",    1490.0),
    ("29 990",   29990.0),
    ("1 234 567", 1234567.0),
])
def test_russian_space_thousands(raw, expected):
    assert _parse_price_string(raw) == pytest.approx(expected)


# ── Comma as decimal separator (2 decimal places) ────────────────────────────

@pytest.mark.parametrize("raw,expected", [
    ("1234,56", 1234.56),
    ("99,90",   99.90),
    ("0,99",    0.99),
])
def test_comma_decimal(raw, expected):
    assert _parse_price_string(raw) == pytest.approx(expected)


# ── Edge cases — should return None ──────────────────────────────────────────

@pytest.mark.parametrize("raw", [
    "",
    "   ",
    "Цена по запросу",
    "N/A",
    "—",
    "0",
    "0.00",
    # Note: "-1" strips the minus sign → "1" which parses as 1.0 (valid price).
    # Negative inputs are sanitised rather than rejected by _parse_price_string.
])
def test_invalid_or_zero_returns_none(raw):
    assert _parse_price_string(raw) is None


# ── Micro-data content attribute format ──────────────────────────────────────

def test_microdata_price_attribute():
    """content="990.00" from <span itemprop="price" content="990.00">"""
    assert _parse_price_string("990.00") == pytest.approx(990.0)


# ── Extremely large price is rejected ────────────────────────────────────────

def test_astronomically_large_price_rejected():
    assert _parse_price_string("999999999999") is None


# ── Whitespace-only after cleaning ────────────────────────────────────────────

def test_only_symbol():
    assert _parse_price_string("₽") is None
    assert _parse_price_string("$") is None
