from src.audit.checks.base import AuditIssue, BaseCheck
from src.parser.extractors.base import ParsedProduct

_DEFAULT_MIN_LENGTH = 100


class ShortDescriptionCheck(BaseCheck):
    """Flag products whose description is absent or shorter than *min_length*."""

    issue_type = "short_description"

    async def run(self, products: list[ParsedProduct]) -> list[AuditIssue]:
        min_len: int = int(self.config.get("min_length", _DEFAULT_MIN_LENGTH))
        issues: list[AuditIssue] = []

        for p in products:
            if p.description is None:
                issues.append(
                    self._issue(p.url, "Описание товара отсутствует")
                )
            elif p.description_length < min_len:
                issues.append(
                    self._issue(
                        p.url,
                        f"Описание слишком короткое: {p.description_length} симв. "
                        f"(минимум {min_len})",
                    )
                )

        return issues
