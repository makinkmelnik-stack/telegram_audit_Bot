from src.audit.checks.base import AuditIssue, BaseCheck
from src.parser.extractors.base import ParsedProduct


class MissingSchemaOrgCheck(BaseCheck):
    """Flag products that have no schema.org Product markup."""

    issue_type = "missing_schema_org"

    async def run(self, products: list[ParsedProduct]) -> list[AuditIssue]:
        return [
            self._issue(p.url, "Разметка schema.org (Product) не найдена на странице")
            for p in products
            if not p.has_schema_org
        ]
