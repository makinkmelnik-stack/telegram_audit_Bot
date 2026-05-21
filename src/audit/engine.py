"""
Audit engine — runs all enabled checks against a list of ParsedProduct objects.

Checks are instantiated from the store's AuditRule settings. A missing rule
means the check uses default config and IS enabled (fail-open: new checks
run by default until explicitly disabled by the user).
"""
from __future__ import annotations

import structlog

from src.audit.checks.base import AuditIssue, BaseCheck
from src.audit.checks.broken_image_link import BrokenImageLinkCheck
from src.audit.checks.duplicate_title import DuplicateTitleCheck
from src.audit.checks.missing_image import MissingImageCheck
from src.audit.checks.missing_meta import MissingMetaCheck
from src.audit.checks.missing_schema_org import MissingSchemaOrgCheck
from src.audit.checks.no_price import NoPriceCheck
from src.audit.checks.short_description import ShortDescriptionCheck
from src.audit.checks.title_length import TitleLengthCheck
from src.db.models.audit_rule import DEFAULT_RULE_CONFIG, AuditRule
from src.parser.extractors.base import ParsedProduct

logger = structlog.get_logger(__name__)

# Ordered registry — determines check execution order
_CHECK_REGISTRY: list[tuple[str, type[BaseCheck]]] = [
    ("missing_image",    MissingImageCheck),
    ("no_price",         NoPriceCheck),
    ("broken_image_link", BrokenImageLinkCheck),
    ("short_description", ShortDescriptionCheck),
    ("title_length",     TitleLengthCheck),
    ("duplicate_title",  DuplicateTitleCheck),
    ("missing_meta",     MissingMetaCheck),
    ("missing_schema_org", MissingSchemaOrgCheck),
]


class AuditEngine:
    """
    Runs all enabled audit checks and aggregates issues.

    Usage:
        engine = AuditEngine(rules_dict)
        issues = await engine.run(products)
    """

    def __init__(self, rules: dict[str, AuditRule]) -> None:
        """
        *rules* — mapping of rule_type → AuditRule (from StoreService.get_audit_rules_dict).
        Checks whose rule_type is absent from *rules* are enabled with default config.
        """
        self._checks: list[BaseCheck] = []

        for issue_type, check_cls in _CHECK_REGISTRY:
            rule = rules.get(issue_type)

            # If rule is explicitly disabled → skip
            if rule is not None and not rule.is_enabled:
                logger.debug("audit_check_disabled", check=issue_type)
                continue

            config: dict = {}
            if rule is not None and rule.config:
                config = dict(rule.config)
            else:
                config = dict(DEFAULT_RULE_CONFIG.get(issue_type, {}))

            self._checks.append(check_cls(config))
            logger.debug("audit_check_registered", check=issue_type, config=config)

    # ── Public API ────────────────────────────────────────────────────────────

    async def run(self, products: list[ParsedProduct]) -> list[AuditIssue]:
        """
        Execute every enabled check against *products*.
        Returns a flat list of all detected issues.
        Check failures are logged and silently skipped so one broken check
        doesn't abort the entire audit.
        """
        if not products:
            return []

        all_issues: list[AuditIssue] = []

        for check in self._checks:
            try:
                issues = await check.run(products)
                all_issues.extend(issues)
                logger.debug(
                    "audit_check_done",
                    check=check.issue_type,
                    found=len(issues),
                )
            except Exception as exc:
                logger.warning(
                    "audit_check_error",
                    check=check.issue_type,
                    error=str(exc),
                )

        return all_issues
