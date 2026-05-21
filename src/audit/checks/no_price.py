from src.audit.checks.base import AuditIssue, BaseCheck
from src.parser.extractors.base import ParsedProduct


class NoPriceCheck(BaseCheck):
    """Flag products that have no price extracted."""

    issue_type = "no_price"

    async def run(self, products: list[ParsedProduct]) -> list[AuditIssue]:
        return [
            self._issue(p.url, "Цена товара не найдена")
            for p in products
            if not p.has_price
        ]
