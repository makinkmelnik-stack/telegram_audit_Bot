from collections import Counter

from src.audit.checks.base import AuditIssue, BaseCheck
from src.parser.extractors.base import ParsedProduct

_MAX_TITLE_PREVIEW = 80


class DuplicateTitleCheck(BaseCheck):
    """
    Flag products whose title is shared with one or more other products.
    Comparison is case-insensitive with leading/trailing whitespace stripped.
    """

    issue_type = "duplicate_title"

    async def run(self, products: list[ParsedProduct]) -> list[AuditIssue]:
        # Count occurrences of each normalised title
        title_counts: Counter[str] = Counter()
        for p in products:
            if p.title:
                title_counts[p.title.lower().strip()] += 1

        issues: list[AuditIssue] = []
        for p in products:
            if not p.title:
                continue
            key = p.title.lower().strip()
            count = title_counts[key]
            if count > 1:
                preview = p.title[:_MAX_TITLE_PREVIEW]
                issues.append(
                    self._issue(
                        p.url,
                        f"Дублирующийся заголовок встречается {count} раза(-з): «{preview}»",
                    )
                )

        return issues
