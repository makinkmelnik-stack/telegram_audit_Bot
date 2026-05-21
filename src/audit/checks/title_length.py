from src.audit.checks.base import AuditIssue, BaseCheck
from src.parser.extractors.base import ParsedProduct

_DEFAULT_MIN = 10
_DEFAULT_MAX = 70


class TitleLengthCheck(BaseCheck):
    """
    Flag products whose title is absent, too short, or too long.

    Config keys:
      min_length (int, default 10)
      max_length (int, default 70)
    """

    issue_type = "title_length"

    async def run(self, products: list[ParsedProduct]) -> list[AuditIssue]:
        min_len: int = int(self.config.get("min_length", _DEFAULT_MIN))
        max_len: int = int(self.config.get("max_length", _DEFAULT_MAX))
        issues: list[AuditIssue] = []

        for p in products:
            if p.title is None:
                issues.append(self._issue(p.url, "Заголовок товара отсутствует"))
            elif p.title_length < min_len:
                issues.append(
                    self._issue(
                        p.url,
                        f"Заголовок слишком короткий: {p.title_length} симв. "
                        f"(минимум {min_len})",
                    )
                )
            elif p.title_length > max_len:
                issues.append(
                    self._issue(
                        p.url,
                        f"Заголовок слишком длинный: {p.title_length} симв. "
                        f"(максимум {max_len})",
                    )
                )

        return issues
