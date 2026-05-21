"""
CSV export for audit issues.

Generates a UTF-8 BOM CSV (Excel-friendly) with one row per issue.
"""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from src.db.models.issue import ISSUE_TYPE_LABELS, Issue
from src.db.models.product import Product


async def generate_audit_csv(
    session: AsyncSession,
    audit_id: int,
    store_name: str = "",
) -> bytes:
    """
    Fetch all open issues for *audit_id* (joined with products) and return
    a UTF-8 BOM-encoded CSV bytes object suitable for sending as a Telegram document.
    """
    result = await session.execute(
        select(Issue)
        .options(joinedload(Issue.product))
        .where(Issue.audit_id == audit_id, Issue.status == "open")
        .order_by(Issue.type, Issue.id)
    )
    issues: list[Issue] = list(result.unique().scalars().all())

    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_ALL)

    # Header
    writer.writerow([
        "URL товара",
        "Заголовок товара",
        "Тип проблемы",
        "Серьёзность",
        "Описание проблемы",
        "Статус",
    ])

    # Data rows
    for issue in issues:
        product: Product | None = issue.product
        writer.writerow([
            product.url if product else "",
            (product.title or "") if product else "",
            ISSUE_TYPE_LABELS.get(issue.type, issue.type),
            issue.severity,
            issue.message or "",
            issue.status,
        ])

    # UTF-8 BOM so Excel opens without encoding issues
    return ("﻿" + buf.getvalue()).encode("utf-8")


def csv_filename(store_name: str, audit_id: int) -> str:
    """Generate a human-readable filename for the exported CSV."""
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in store_name)
    date_str = datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"audit_{safe_name}_{audit_id}_{date_str}.csv"
