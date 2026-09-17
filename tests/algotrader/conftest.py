from datetime import datetime, timedelta, timezone

import pytest

from algotrader import config, logging_setup
from algotrader.models import Bar


def make_bars(symbol: str, closes: list[float], start: datetime | None = None) -> list[Bar]:
    start = start or datetime(2024, 1, 2, 14, 30, tzinfo=timezone.utc)
    return [
        Bar(symbol=symbol, timestamp=start + timedelta(minutes=i), open=c, high=c, low=c, close=c, volume=1000)
        for i, c in enumerate(closes)
    ]


@pytest.fixture
def bar_factory():
    return make_bars


@pytest.fixture(autouse=True)
def isolated_algotrader_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(config, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(config, "KILL_SWITCH_PATH", tmp_path / "STOP")
    logging_setup.configure(tmp_path / "logs")
    return tmp_path
