from src.audit.checks.base import AuditIssue, BaseCheck
from src.parser.extractors.base import ParsedProduct


class MissingImageCheck(BaseCheck):
    """Flag products that have no images at all."""

    issue_type = "missing_image"

    async def run(self, products: list[ParsedProduct]) -> list[AuditIssue]:
        return [
            self._issue(p.url, "У товара нет изображений")
            for p in products
            if not p.has_images
        ]
