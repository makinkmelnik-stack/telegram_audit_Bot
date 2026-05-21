"""
Base types shared by all audit checks.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from src.db.models.issue import ISSUE_TYPE_SEVERITY
from src.parser.extractors.base import ParsedProduct


@dataclass
class AuditIssue:
    """
    Lightweight issue produced by a check.
    product_url is used later to resolve product_id when saving to DB.
    """
    product_url: str
    issue_type: str
    message: str

    @property
    def severity(self) -> str:
        return ISSUE_TYPE_SEVERITY.get(self.issue_type, "info")


class BaseCheck(ABC):
    """
    Abstract base for all audit checks.

    Subclasses must set `issue_type` and implement `run()`.
    """

    #: Must match a key from ISSUE_TYPES in src/db/models/issue.py
    issue_type: str

    def __init__(self, config: dict) -> None:
        self.config = config

    @abstractmethod
    async def run(self, products: list[ParsedProduct]) -> list[AuditIssue]:
        """
        Analyse *products* and return a list of detected issues.
        May perform async IO (e.g. HTTP requests for broken-image check).
        """
        ...

    # ── Convenience ───────────────────────────────────────────────────────────

    def _issue(self, product_url: str, message: str) -> AuditIssue:
        return AuditIssue(
            product_url=product_url,
            issue_type=self.issue_type,
            message=message,
        )
