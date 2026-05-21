import html
from typing import Any


def escape_html(text: Any) -> str:
    """Escape HTML special characters for Telegram HTML parse mode."""
    return html.escape(str(text) if text is not None else "")


def bold(text: str) -> str:
    return f"<b>{escape_html(text)}</b>"


def italic(text: str) -> str:
    return f"<i>{escape_html(text)}</i>"


def code(text: str) -> str:
    return f"<code>{escape_html(text)}</code>"


def url_link(title: str, url: str) -> str:
    safe_title = escape_html(title)
    safe_url = escape_html(url)
    return f'<a href="{safe_url}">{safe_title}</a>'


def truncate(text: str, max_len: int = 200, ellipsis: str = "…") -> str:
    if not text:
        return ""
    if len(text) <= max_len:
        return text
    return text[: max_len - len(ellipsis)] + ellipsis


def split_long_message(text: str, limit: int = 4096) -> list[str]:
    """Split a long message into chunks that fit Telegram's 4096-char limit."""
    if len(text) <= limit:
        return [text]

    chunks: list[str] = []
    while text:
        if len(text) <= limit:
            chunks.append(text)
            break
        # Prefer splitting at a newline to avoid cutting mid-sentence
        split_pos = text.rfind("\n", 0, limit)
        if split_pos <= 0:
            split_pos = limit
        chunks.append(text[:split_pos])
        text = text[split_pos:].lstrip("\n")

    return chunks


def format_health_bar(pct: float, length: int = 10) -> str:
    """Return a visual health bar, e.g. ████████░░ 80%"""
    filled = round(pct / 100 * length)
    empty = length - filled
    bar = "█" * filled + "░" * empty
    return f"{bar} {pct:.1f}%"


def format_number(n: int | None) -> str:
    if n is None:
        return "—"
    return f"{n:,}".replace(",", " ")


def role_badge(role: str) -> str:
    badges = {
        "free": "📦 Free",
        "pro": "⚡️ Pro",
        "agency": "🏢 Agency",
        "admin": "🔑 Admin",
    }
    return badges.get(role, role.capitalize())
