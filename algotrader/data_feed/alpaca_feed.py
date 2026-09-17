"""Live 1-minute bar feed via Alpaca's market data REST API.

Polling rather than the streaming websocket API on purpose: at a 1-minute
strategy resolution, fetching the last few closed bars once a minute is
simpler to operate and just as timely (a streamed bar isn't actionable
until it closes anyway), and it reuses the same request/retry machinery as
order execution instead of a second, stateful connection to manage.
"""

import time
from datetime import datetime, timedelta, timezone

import requests

from ..models import Bar
from .base import DataFeed, DataFeedError

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class AlpacaDataFeed(DataFeed):
    def __init__(
        self,
        api_key: str,
        secret_key: str,
        data_url: str,
        feed: str = "iex",
        timeout: float = 10.0,
        max_retries: int = 3,
        backoff_base: float = 1.0,
    ):
        if not api_key or not secret_key:
            raise ValueError("AlpacaDataFeed requires both api_key and secret_key")
        self.data_url = data_url.rstrip("/")
        self.feed = feed
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self._session = requests.Session()
        self._session.headers.update(
            {"APCA-API-KEY-ID": api_key, "APCA-API-SECRET-KEY": secret_key}
        )

    def _get(self, path: str, params: dict) -> dict:
        url = f"{self.data_url}{path}"
        last_error: Exception | None = None

        for attempt in range(1, self.max_retries + 1):
            try:
                response = self._session.get(url, params=params, timeout=self.timeout)
            except requests.RequestException as exc:
                last_error = exc
            else:
                if response.status_code < 300:
                    return response.json()
                if response.status_code not in _RETRYABLE_STATUS_CODES:
                    raise DataFeedError(
                        f"GET {path} failed with {response.status_code}: {response.text}"
                    )
                last_error = DataFeedError(
                    f"GET {path} failed with {response.status_code}: {response.text}"
                )
            if attempt < self.max_retries:
                time.sleep(self.backoff_base * (2 ** (attempt - 1)))

        raise DataFeedError(f"GET {path} failed after {self.max_retries} attempts: {last_error}")

    def get_recent_bars(self, symbol: str, limit: int) -> list[Bar]:
        end = datetime.now(timezone.utc) - timedelta(minutes=1)
        start = end - timedelta(minutes=max(limit * 3, limit + 5))
        data = self._get(
            f"/v2/stocks/{symbol}/bars",
            params={
                "timeframe": "1Min",
                "start": start.isoformat(),
                "end": end.isoformat(),
                "limit": limit,
                "feed": self.feed,
                "adjustment": "raw",
            },
        )
        bars = []
        for raw in data.get("bars", [])[-limit:]:
            bars.append(
                Bar(
                    symbol=symbol,
                    timestamp=datetime.fromisoformat(raw["t"].replace("Z", "+00:00")),
                    open=float(raw["o"]),
                    high=float(raw["h"]),
                    low=float(raw["l"]),
                    close=float(raw["c"]),
                    volume=float(raw.get("v", 0)),
                )
            )
        return bars
