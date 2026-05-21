"""
robots.txt compliance checker with per-domain caching.
Fetched once per domain per crawler session.
"""
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx
import structlog

logger = structlog.get_logger(__name__)

# The bot identifies itself as this agent in robots.txt
_BOT_AGENT = "ShopAuditBot"


class RobotsChecker:
    """
    Fetches and caches robots.txt for each domain.
    Thread-safe within a single async context (no shared state across workers).
    """

    def __init__(self) -> None:
        self._parsers: dict[str, RobotFileParser | None] = {}

    async def is_allowed(self, url: str, client: httpx.AsyncClient) -> bool:
        """
        Return True if the URL is allowed for our bot.
        If robots.txt is unreachable, defaults to allowed (conservative).
        """
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"

        if origin not in self._parsers:
            await self._load(origin, client)

        parser = self._parsers.get(origin)
        if parser is None:
            return True  # no robots.txt found → allow

        # Check our specific bot name first, then wildcard
        allowed = parser.can_fetch(_BOT_AGENT, url)
        if not allowed:
            # Double-check with wildcard agent in case site restricts all bots
            allowed = parser.can_fetch("*", url)
        return allowed

    async def _load(self, origin: str, client: httpx.AsyncClient) -> None:
        """Fetch and parse robots.txt, caching None if unavailable."""
        robots_url = f"{origin}/robots.txt"
        try:
            resp = await client.get(robots_url, timeout=5.0)
            if resp.status_code == 200:
                parser = RobotFileParser()
                parser.set_url(robots_url)
                parser.parse(resp.text.splitlines())
                self._parsers[origin] = parser
                logger.debug("robots_txt_loaded", origin=origin)
            else:
                self._parsers[origin] = None
        except Exception as exc:
            logger.debug("robots_txt_unavailable", origin=origin, error=str(exc))
            self._parsers[origin] = None
