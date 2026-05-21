from src.audit.checks.base import AuditIssue, BaseCheck
from src.parser.extractors.base import ParsedProduct


class MissingMetaCheck(BaseCheck):
    """Flag products missing meta title and/or meta description."""

    issue_type = "missing_meta"

    async def run(self, products: list[ParsedProduct]) -> list[AuditIssue]:
        issues: list[AuditIssue] = []

        for p in products:
            missing: list[str] = []
            if not p.meta_title:
                missing.append("meta title")
            if not p.meta_description:
                missing.append("meta description")

            if missing:
                issues.append(
                    self._issue(
                        p.url,
                        f"Отсутствуют мета-теги: {', '.join(missing)}",
                    )
                )

        return issues
