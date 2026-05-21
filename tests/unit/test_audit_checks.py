"""
Unit tests for all 8 audit checks.
No database, no network — pure in-memory ParsedProduct fixtures.
"""
import pytest

from src.parser.extractors.base import ParsedProduct


# ── Helpers ───────────────────────────────────────────────────────────────────

def make_product(**kwargs) -> ParsedProduct:
    """Create a ParsedProduct with sensible defaults, overriding with kwargs."""
    defaults = dict(
        url="https://shop.example.com/product/1",
        title="Товар тестовый заголовок хороший",
        description="Это достаточно длинное описание товара для прохождения проверки. " * 3,
        price=999.0,
        currency="RUB",
        images=["https://cdn.example.com/img1.jpg"],
        sku="SKU-001",
        meta_title="Товар тестовый | Shop",
        meta_description="Купите товар в нашем магазине по выгодной цене.",
        has_schema_org=True,
        breadcrumbs=["Каталог", "Электроника"],
        raw_html_hash="abc123",
        http_status=200,
    )
    defaults.update(kwargs)
    return ParsedProduct(**defaults)


# ── missing_image ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_missing_image_no_images():
    from src.audit.checks.missing_image import MissingImageCheck
    check = MissingImageCheck({})
    products = [make_product(images=[])]
    issues = await check.run(products)
    assert len(issues) == 1
    assert issues[0].issue_type == "missing_image"


@pytest.mark.asyncio
async def test_missing_image_has_images():
    from src.audit.checks.missing_image import MissingImageCheck
    check = MissingImageCheck({})
    products = [make_product(images=["https://cdn.example.com/img.jpg"])]
    assert await check.run(products) == []


# ── no_price ──────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_no_price_missing():
    from src.audit.checks.no_price import NoPriceCheck
    check = NoPriceCheck({})
    issues = await check.run([make_product(price=None)])
    assert len(issues) == 1
    assert issues[0].issue_type == "no_price"


@pytest.mark.asyncio
async def test_no_price_zero():
    from src.audit.checks.no_price import NoPriceCheck
    check = NoPriceCheck({})
    assert len(await check.run([make_product(price=0.0)])) == 1


@pytest.mark.asyncio
async def test_no_price_valid():
    from src.audit.checks.no_price import NoPriceCheck
    check = NoPriceCheck({})
    assert await check.run([make_product(price=100.0)]) == []


# ── short_description ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_short_description_none():
    from src.audit.checks.short_description import ShortDescriptionCheck
    check = ShortDescriptionCheck({"min_length": 100})
    issues = await check.run([make_product(description=None)])
    assert len(issues) == 1


@pytest.mark.asyncio
async def test_short_description_too_short():
    from src.audit.checks.short_description import ShortDescriptionCheck
    check = ShortDescriptionCheck({"min_length": 100})
    issues = await check.run([make_product(description="Короткое.")])
    assert len(issues) == 1
    assert "9" in issues[0].message  # shows character count


@pytest.mark.asyncio
async def test_short_description_ok():
    from src.audit.checks.short_description import ShortDescriptionCheck
    check = ShortDescriptionCheck({"min_length": 10})
    assert await check.run([make_product(description="Достаточно длинное описание")]) == []


# ── title_length ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_title_too_short():
    from src.audit.checks.title_length import TitleLengthCheck
    check = TitleLengthCheck({"min_length": 10, "max_length": 70})
    issues = await check.run([make_product(title="Кот")])
    assert len(issues) == 1
    assert "3" in issues[0].message


@pytest.mark.asyncio
async def test_title_too_long():
    from src.audit.checks.title_length import TitleLengthCheck
    check = TitleLengthCheck({"min_length": 10, "max_length": 70})
    long_title = "А" * 80
    issues = await check.run([make_product(title=long_title)])
    assert len(issues) == 1
    assert "80" in issues[0].message


@pytest.mark.asyncio
async def test_title_ok():
    from src.audit.checks.title_length import TitleLengthCheck
    check = TitleLengthCheck({"min_length": 10, "max_length": 70})
    assert await check.run([make_product(title="Нормальный заголовок товара")]) == []


@pytest.mark.asyncio
async def test_title_none():
    from src.audit.checks.title_length import TitleLengthCheck
    check = TitleLengthCheck({"min_length": 10, "max_length": 70})
    issues = await check.run([make_product(title=None)])
    assert len(issues) == 1


# ── duplicate_title ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_duplicate_title_detected():
    from src.audit.checks.duplicate_title import DuplicateTitleCheck
    check = DuplicateTitleCheck({})
    p1 = make_product(url="https://shop.example.com/1", title="Одинаковый заголовок")
    p2 = make_product(url="https://shop.example.com/2", title="Одинаковый заголовок")
    p3 = make_product(url="https://shop.example.com/3", title="Уникальный")
    issues = await check.run([p1, p2, p3])
    assert len(issues) == 2
    duped_urls = {i.product_url for i in issues}
    assert p1.url in duped_urls and p2.url in duped_urls


@pytest.mark.asyncio
async def test_duplicate_title_case_insensitive():
    from src.audit.checks.duplicate_title import DuplicateTitleCheck
    check = DuplicateTitleCheck({})
    p1 = make_product(url="https://shop.example.com/1", title="ЗАГОЛОВОК")
    p2 = make_product(url="https://shop.example.com/2", title="заголовок")
    issues = await check.run([p1, p2])
    assert len(issues) == 2


@pytest.mark.asyncio
async def test_no_duplicates():
    from src.audit.checks.duplicate_title import DuplicateTitleCheck
    check = DuplicateTitleCheck({})
    products = [
        make_product(url=f"https://shop.example.com/{i}", title=f"Уникальный #{i}")
        for i in range(5)
    ]
    assert await check.run(products) == []


# ── missing_meta ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_missing_meta_both():
    from src.audit.checks.missing_meta import MissingMetaCheck
    check = MissingMetaCheck({})
    issues = await check.run([make_product(meta_title=None, meta_description=None)])
    assert len(issues) == 1
    assert "meta title" in issues[0].message
    assert "meta description" in issues[0].message


@pytest.mark.asyncio
async def test_missing_meta_only_description():
    from src.audit.checks.missing_meta import MissingMetaCheck
    check = MissingMetaCheck({})
    issues = await check.run([make_product(meta_description=None)])
    assert len(issues) == 1
    assert "meta description" in issues[0].message
    assert "meta title" not in issues[0].message


@pytest.mark.asyncio
async def test_missing_meta_ok():
    from src.audit.checks.missing_meta import MissingMetaCheck
    check = MissingMetaCheck({})
    assert await check.run([make_product()]) == []


# ── missing_schema_org ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_missing_schema_org():
    from src.audit.checks.missing_schema_org import MissingSchemaOrgCheck
    check = MissingSchemaOrgCheck({})
    issues = await check.run([make_product(has_schema_org=False)])
    assert len(issues) == 1


@pytest.mark.asyncio
async def test_schema_org_present():
    from src.audit.checks.missing_schema_org import MissingSchemaOrgCheck
    check = MissingSchemaOrgCheck({})
    assert await check.run([make_product(has_schema_org=True)]) == []


# ── AuditEngine integration ───────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_engine_respects_disabled_rules():
    from src.audit.engine import AuditEngine
    from src.db.models.audit_rule import AuditRule

    # Disable the no_price check
    rule = AuditRule(store_id=1, rule_type="no_price", is_enabled=False, config={})
    engine = AuditEngine({"no_price": rule})

    product = make_product(price=None)
    issues = await engine.run([product])
    types = {i.issue_type for i in issues}
    assert "no_price" not in types


@pytest.mark.asyncio
async def test_engine_empty_products():
    from src.audit.engine import AuditEngine
    engine = AuditEngine({})
    assert await engine.run([]) == []
