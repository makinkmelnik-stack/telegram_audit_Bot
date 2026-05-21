"""
Async product page crawler.

Features:
- Per-domain rate limiting (configurable, default 1 req/s)
- User-Agent rotation
- Retry with exponential back-off (up to 3 attempts)
- robots.txt compliance via RobotsChecker
- Returns FetchResult objects (html + status + error info)
"""
from __future__ import annotations

import asyncio
import random
import time
from collections import defaultdict
from dataclasses import dataclass, field

import httpx
import structlog

from src.parser.extractors.base import FetchResult
from src.parser.robots import RobotsChecker

logger = structlog.get_logger(__name__)

# ── User-Agent pool ───────────────────────────────────────────────────────────

_USER_AGENTS: list[str] = [
    # Chrome / Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36",
    # Chrome / macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36",
    # Firefox / Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) "
    "Gecko/20100101 Firefox/125.0",
    # Firefox / Linux
    "Mozilla/5.0 (X11; Linux x86_64; rv:125.0) "
    "Gecko/20100101 Firefox/125.0",
    # Safari / macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) "
    "Version/17.4.1 Safari/605.1.15",
    # Edge / Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0",
]


def _random_ua() -> str:
    return random.choice(_USER_AGENTS)


# ── Per-domain rate limiter ───────────────────────────────────────────────────

class _DomainRateLimiter:
    """
    Enforces a minimum interval between requests to the same domain.
    Uses asyncio.Lock to serialize per-domain access in a single event loop.
    """

    def __init__(self, interval: float = 1.0) -> None:
        self._interval = interval
        self._last_request: dict[str, float] = defaultdict(float)
        self._locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def acquire(self, domain: str) -> None:
        async with self._locks[domain]:
            elapsed = time.monotonic() - self._last_request[domain]
            if elapsed < self._interval:
                await asyncio.sleep(self._interval - elapsed)
            self._last_request[domain] = time.monotonic()


# ── Crawler ───────────────────────────────────────────────────────────────────

@dataclass
class CrawlerConfig:
    rate_limit: float = 1.0          # seconds between requests per domain
    max_retries: int = 3             # attempts per URL
    backoff_base: float = 2.0        # exponential back-off base (seconds)
    request_timeout: float = 20.0    # per-request timeout
    max_concurrent: int = 10         # simultaneous in-flight requests
    respect_robots: bool = True      # honour robots.txt
    headers: dict[str, str] = field(default_factory=dict)


class ProductCrawler:
    """
    Async crawler for product pages.

    Usage:
        async with ProductCrawler(config) as crawler:
            results = await crawler.fetch_many(urls, progress_cb=...)
    """

    def __init__(self, config: CrawlerConfig | None = None) -> None:
        self._cfg = config or CrawlerConfig()
        self._rate_limiter = _DomainRateLimiter(self._cfg.rate_limit)
        self._robots = RobotsChecker()
        self._client: httpx.AsyncClient | None = None

    # ── Context manager ───────────────────────────────────────────────────────

    async def __aenter__(self) -> "ProductCrawler":
        self._client = httpx.AsyncClient(
            follow_redirects=True,
            timeout=self._cfg.request_timeout,
            headers={
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
                "Accept-Encoding": "gzip, deflate, br",
                **self._cfg.headers,
            },
            limits=httpx.Limits(
                max_connections=self._cfg.max_concurrent * 2,
                max_keepalive_connections=self._cfg.max_concurrent,
            ),
        )
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    # ── Public API ────────────────────────────────────────────────────────────

    async def fetch_many(
        self,
        urls: list[str],
        *,
        progress_cb: "asyncio.coroutines.Coroutine | None" = None,
    ) -> list[FetchResult]:
        """
        Fetch a list of URLs concurrently (bounded by max_concurrent).

        *progress_cb* is an async callable(done: int, total: int) called after
        each page is fetched (used for Telegram progress updates).
        """
        if not self._client:
            raise RuntimeError("ProductCrawler must be used as an async context manager")

        semaphore = asyncio.Semaphore(self._cfg.max_concurrent)
        total = len(urls)
        done_count = 0
        results: list[FetchResult | None] = [None] * total
        lock = asyncio.Lock()

        async def _worker(idx: int, url: str) -> None:
            nonlocal done_count
            async with semaphore:
                result = await self.fetch_one(url)
                results[idx] = result
                async with lock:
                    done_count += 1
                    if progress_cb is not None:
                        try:
                            await progress_cb(done_count, total)
                        except Exception:
                            pass

        tasks = [_worker(i, u) for i, u in enumerate(urls)]
        await asyncio.gather(*tasks, return_exceptions=True)

        return [r for r in results if r is not None]

    async def fetch_one(self, url: str) -> FetchResult:
        """
        Fetch a single URL with retry logic and robots.txt check.
        Returns FetchResult (html may be None on failure).
        """
        assert self._client is not None

        # ── robots.txt check ──────────────────────────────────────────────
        if self._cfg.respect_robots:
            try:
                allowed = await self._robots.is_allowed(url, self._client)
            except Exception:
                allowed = True  # don't block on robots check failure

            if not allowed:
                logger.debug("crawler_robots_disallowed", url=url)
                return FetchResult(
                    url=url,
                    html=None,
                    status_code=None,
                    error="disallowed by robots.txt",
                    skipped_robots=True,
                )

        domain = _domain(url)

        # ── retry loop ────────────────────────────────────────────────────
        last_error: str = "unknown error"
        last_status: int | None = None

        for attempt in range(self._cfg.max_retries):
            if attempt > 0:
                delay = self._cfg.backoff_base ** attempt + random.uniform(0, 1)
                await asyncio.sleep(delay)

            # Rate-limit per domain
            await self._rate_limiter.acquire(domain)

            headers = {"User-Agent": _random_ua()}

            try:
                resp = await self._client.get(url, headers=headers)
                last_status = resp.status_code

                if resp.status_code == 200:
                    html = _decode_response(resp)
                    logger.debug("crawler_ok", url=url, attempt=attempt + 1)
                    return FetchResult(
                        url=url,
                        html=html,
                        status_code=200,
                        error=None,
                    )

                elif resp.status_code in (429, 503):
                    # Rate limited / server overloaded — always retry
                    last_error = f"HTTP {resp.status_code}"
                    retry_after = _parse_retry_after(resp)
                    if retry_after:
                        await asyncio.sleep(min(retry_after, 60))
                    continue

                elif 400 <= resp.status_code < 500:
                    # Client errors (404, 403…) — no point retrying
                    logger.debug("crawler_client_error", url=url, status=resp.status_code)
                    return FetchResult(
                        url=url,
                        html=None,
                        status_code=resp.status_code,
                        error=f"HTTP {resp.status_code}",
                    )

                else:
                    # 5xx — retry
                    last_error = f"HTTP {resp.status_code}"
                    continue

            except httpx.TimeoutException:
                last_error = "timeout"
                logger.debug("crawler_timeout", url=url, attempt=attempt + 1)

            except httpx.TooManyRedirects:
                return FetchResult(
                    url=url,
                    html=None,
                    status_code=None,
                    error="too many redirects",
                )

            except Exception as exc:
                last_error = str(exc)
                logger.debug("crawler_error", url=url, attempt=attempt + 1, error=last_error)

        logger.info("crawler_failed", url=url, error=last_error)
        return FetchResult(
            url=url,
            html=None,
            status_code=last_status,
            error=last_error,
        )


# ── Helpers ───────────────────────────────────────────────────────────────────

def _domain(url: str) -> str:
    """Extract 'scheme://host' from a URL (used as rate-limiter key)."""
    from urllib.parse import urlparse
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}"


def _decode_response(resp: httpx.Response) -> str:
    """
    Decode response bytes to str, respecting charset from headers.
    Falls back to UTF-8 with error replacement if charset is missing/broken.
    """
    encoding = resp.encoding or "utf-8"
    try:
        return resp.content.decode(encoding, errors="replace")
    except (LookupError, UnicodeDecodeError):
        return resp.content.decode("utf-8", errors="replace")


def _parse_retry_after(resp: httpx.Response) -> float | None:
    """Parse Retry-After header (seconds or HTTP date) → float | None."""
    header = resp.headers.get("retry-after")
    if not header:
        return None
    try:
        return float(header)
    except ValueError:
        return None
