import pytest

from algotrader.data_feed.alpaca_feed import AlpacaDataFeed
from algotrader.data_feed.base import DataFeedError


class _FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.text = str(payload)

    def json(self):
        return self._payload


@pytest.fixture
def feed():
    return AlpacaDataFeed("key", "secret", "https://data.alpaca.markets", max_retries=2, backoff_base=0.0)


def test_get_recent_bars_parses_payload(monkeypatch, feed):
    payload = {
        "bars": [
            {"t": "2024-01-02T14:30:00Z", "o": 100, "h": 101, "l": 99, "c": 100.5, "v": 1000},
            {"t": "2024-01-02T14:31:00Z", "o": 100.5, "h": 102, "l": 100, "c": 101.5, "v": 900},
        ]
    }
    monkeypatch.setattr(feed._session, "get", lambda url, params, timeout: _FakeResponse(200, payload))

    bars = feed.get_recent_bars("AAPL", limit=2)
    assert len(bars) == 2
    assert bars[0].close == 100.5
    assert bars[1].close == 101.5
    assert bars[0].symbol == "AAPL"


def test_get_recent_bars_raises_after_retries(monkeypatch, feed):
    monkeypatch.setattr(feed._session, "get", lambda url, params, timeout: _FakeResponse(500, "down"))
    with pytest.raises(DataFeedError):
        feed.get_recent_bars("AAPL", limit=2)


def test_requires_credentials():
    with pytest.raises(ValueError):
        AlpacaDataFeed("", "secret", "https://data.alpaca.markets")
