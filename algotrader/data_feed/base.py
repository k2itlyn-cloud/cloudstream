"""Real-time market data interface."""

from abc import ABC, abstractmethod

from ..models import Bar


class DataFeedError(Exception):
    """Raised when bars can't be fetched. Callers should treat this as a
    single missed beat, not a fatal error - log it and try again next
    minute, tracking consecutive failures for the engine's own fail-safe
    halt."""


class DataFeed(ABC):
    @abstractmethod
    def get_recent_bars(self, symbol: str, limit: int) -> list[Bar]:
        """Most recent `limit` closed 1-minute bars, oldest first. Used both
        to seed a symbol's rolling history at startup and as the per-tick
        poll (the engine dedupes by timestamp, so polling for a few bars
        every minute is also how it detects and backfills a missed beat).
        """
