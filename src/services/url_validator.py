"""
URL validation and sitemap auto-detection for the store onboarding flow.
"""
import re
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx
import structlog

from src.core.config import settings

logger = structlog.get_logger(__name__)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; ShopAuditBot/1.0; "
        "+https://shopauditbot.com/bot)"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ru,en;q=0.9",
}

# Ordered by probability of existence
_SITEMAP_PATHS = [
    "/sitemap.xml",
    "/sitemap_index.xml",
    "/sitemap.xml.gz",
    "/sitemap/sitemap.xml",
    "/sitemap-index.xml",
]


@dataclass
class URLValidationResult:
    success: bool
    normalized_url: str = ""
    domain: str = ""
    sitemap_url: str | None = None
    error: str | None = None
    status_code: int | None = None


def normalize_url(raw: str) -> str | None:
    """Normalize raw URL input to a canonical https:// form."""
    raw = raw.strip()
    if not raw:
        return None
    if not re.match(r"^https?://", raw, re.IGNORECASE):
        raw = "https://" + raw
    try:
        parsed = urlparse(raw)
        if not parsed.netloc:
            return None
        path = parsed.path.rstrip("/")
        return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{path}"
    except Exception:
        return None


async def validate_store_url(raw_url: str) -> URLValidationResult:
    """
    Full store URL validation:
    1. Normalize URL format
    2. Check HTTP accessibility (follows redirects)
    3. Auto-detect sitemap.xml via standard paths + robots.txt
    """
    normalized = normalize_url(raw_url)
    if not normalized:
        return URLValidationResult(
            success=False,
            error=(
                "❌ Неверный формат URL.\n\n"
                "Пример: <code>https://myshop.ru</code>"
            ),
        )

    parsed = urlparse(normalized)
    domain = parsed.netloc
    base_url = f"{parsed.scheme}://{parsed.netloc}"

    try:
        async with httpx.AsyncClient(
            headers=_HEADERS,
            follow_redirects=True,
            timeout=httpx.Timeout(
                connect=5.0,
                read=float(settings.parser_timeout),
                write=5.0,
                pool=5.0,
            ),
            max_redirects=5,
        ) as client:
            resp = await client.get(normalized)

            if resp.status_code == 404:
                return URLValidationResult(
                    success=False,
                    domain=domain,
                    normalized_url=normalized,
                    status_code=404,
                    error=(
                        "❌ Страница не найдена (404).\n"
                        "Проверьте правильность URL."
                    ),
                )

            if resp.status_code >= 500:
                return URLValidationResult(
                    success=False,
                    domain=domain,
                    normalized_url=str(resp.url),
                    status_code=resp.status_code,
                    error=(
                        f"❌ Сервер вернул ошибку <b>{resp.status_code}</b>.\n"
                        "Попробуйте позже."
                    ),
                )

            if resp.status_code >= 400:
                return URLValidationResult(
                    success=False,
                    domain=domain,
                    normalized_url=str(resp.url),
                    status_code=resp.status_code,
                    error=(
                        f"❌ Сайт вернул ошибку <b>{resp.status_code}</b>.\n"
                        "Проверьте URL."
                    ),
                )

            # After possible redirects, use final URL
            final_url = str(resp.url)
            final_parsed = urlparse(final_url)
            final_base = f"{final_parsed.scheme}://{final_parsed.netloc}"

            sitemap_url = await _find_sitemap(client, final_base)

            return URLValidationResult(
                success=True,
                normalized_url=final_url,
                domain=final_parsed.netloc,
                sitemap_url=sitemap_url,
                status_code=resp.status_code,
            )

    except httpx.TimeoutException:
        return URLValidationResult(
            success=False,
            domain=domain,
            normalized_url=normalized,
            error=(
                "❌ Сайт не отвечает (таймаут).\n"
                "Проверьте URL или попробуйте позже."
            ),
        )
    except httpx.TooManyRedirects:
        return URLValidationResult(
            success=False,
            domain=domain,
            normalized_url=normalized,
            error="❌ Слишком много редиректов. Проверьте URL.",
        )
    except Exception as exc:
        logger.warning("url_validation_failed", url=normalized, error=str(exc))
        return URLValidationResult(
            success=False,
            domain=domain,
            normalized_url=normalized,
            error=(
                "❌ Не удалось подключиться к сайту.\n"
                "Убедитесь, что адрес правильный и сайт доступен."
            ),
        )


async def _find_sitemap(client: httpx.AsyncClient, base_url: str) -> str | None:
    """Try standard sitemap paths, then parse robots.txt Sitemap directive."""
    # 1. Standard paths via HEAD request (fast)
    for path in _SITEMAP_PATHS:
        url = base_url + path
        try:
            resp = await client.head(url, timeout=5.0)
            if resp.status_code == 200:
                return url
        except Exception:
            continue

    # 2. Parse robots.txt
    try:
        resp = await client.get(base_url + "/robots.txt", timeout=5.0)
        if resp.status_code == 200:
            for line in resp.text.splitlines():
                stripped = line.strip()
                if stripped.lower().startswith("sitemap:"):
                    candidate = stripped.split(":", 1)[1].strip()
                    if candidate.startswith("http"):
                        return candidate
    except Exception:
        pass

    return None


async def validate_sitemap_url(raw: str) -> tuple[bool, str, str | None]:
    """
    Validate a manually provided sitemap URL.
    Returns (is_valid, error_message, normalized_url).
    """
    normalized = normalize_url(raw)
    if not normalized:
        return False, "❌ Неверный формат URL.", None

    try:
        async with httpx.AsyncClient(
            headers=_HEADERS,
            follow_redirects=True,
            timeout=10.0,
        ) as client:
            resp = await client.get(normalized)
            if resp.status_code == 200:
                return True, "", str(resp.url)
            return (
                False,
                f"❌ Sitemap недоступен (HTTP {resp.status_code}).",
                None,
            )
    except httpx.TimeoutException:
        return False, "❌ Таймаут при загрузке sitemap.", None
    except Exception:
        return False, "❌ Не удалось загрузить sitemap.", None
