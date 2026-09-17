import pytest

from algotrader.broker.alpaca import AlpacaBroker
from algotrader.broker.base import BrokerError
from algotrader.models import Side


class _FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.content = b"1" if payload is not None else b""
        self.text = str(payload)

    def json(self):
        return self._payload


def _order_payload(client_order_id="c1", status="filled", **overrides):
    payload = {
        "id": "broker-id-1",
        "client_order_id": client_order_id,
        "symbol": "AAPL",
        "side": "buy",
        "qty": "10",
        "status": status,
        "submitted_at": "2024-01-02T14:30:00Z",
        "filled_at": "2024-01-02T14:30:01Z",
        "filled_qty": "10",
        "filled_avg_price": "100.5",
        "legs": [
            {"type": "stop", "stop_price": "99.0"},
            {"type": "limit", "limit_price": "105.0"},
        ],
    }
    payload.update(overrides)
    return payload


@pytest.fixture
def broker():
    return AlpacaBroker("key", "secret", "https://paper-api.alpaca.markets", max_retries=3, backoff_base=0.0)


def test_get_account_success(monkeypatch, broker):
    calls = []

    def fake_request(method, url, timeout=None, **kwargs):
        calls.append((method, url))
        return _FakeResponse(200, {"equity": "50000", "cash": "20000", "buying_power": "40000"})

    monkeypatch.setattr(broker._session, "request", fake_request)
    account = broker.get_account()
    assert account.equity == 50000
    assert account.cash == 20000
    assert calls[0][0] == "GET"


def test_submit_bracket_order_success(monkeypatch, broker):
    def fake_request(method, url, timeout=None, **kwargs):
        assert method == "POST"
        assert kwargs["json"]["order_class"] == "bracket"
        return _FakeResponse(200, _order_payload())

    monkeypatch.setattr(broker._session, "request", fake_request)
    order = broker.submit_bracket_order(
        symbol="AAPL", side=Side.BUY, qty=10,
        stop_loss_price=99.0, take_profit_price=105.0,
        client_order_id="c1", reference_price=100.0,
    )
    assert order.filled_qty == 10
    assert order.stop_loss_price == 99.0
    assert order.take_profit_price == 105.0


def test_retries_on_5xx_then_succeeds(monkeypatch, broker):
    attempts = {"n": 0}

    def fake_request(method, url, timeout=None, **kwargs):
        attempts["n"] += 1
        if attempts["n"] < 3:
            return _FakeResponse(503, "service unavailable")
        return _FakeResponse(200, {"equity": "1", "cash": "1", "buying_power": "1"})

    monkeypatch.setattr(broker._session, "request", fake_request)
    account = broker.get_account()
    assert attempts["n"] == 3
    assert account.equity == 1


def test_exhausts_retries_and_raises(monkeypatch, broker):
    def fake_request(method, url, timeout=None, **kwargs):
        return _FakeResponse(503, "still down")

    monkeypatch.setattr(broker._session, "request", fake_request)
    with pytest.raises(BrokerError):
        broker.get_account()


def test_non_retryable_4xx_raises_immediately(monkeypatch, broker):
    attempts = {"n": 0}

    def fake_request(method, url, timeout=None, **kwargs):
        attempts["n"] += 1
        return _FakeResponse(403, "forbidden")

    monkeypatch.setattr(broker._session, "request", fake_request)
    with pytest.raises(BrokerError):
        broker.get_account()
    assert attempts["n"] == 1


def test_duplicate_client_order_id_is_idempotent(monkeypatch, broker):
    calls = []

    def fake_request(method, url, timeout=None, **kwargs):
        calls.append(method)
        if method == "POST":
            return _FakeResponse(422, "order with that client_order_id already exists")
        return _FakeResponse(200, _order_payload())

    monkeypatch.setattr(broker._session, "request", fake_request)
    order = broker.submit_bracket_order(
        symbol="AAPL", side=Side.BUY, qty=10,
        stop_loss_price=99.0, take_profit_price=105.0,
        client_order_id="c1", reference_price=100.0,
    )
    assert order.id == "c1"
    assert "GET" in calls


def test_requires_both_credentials():
    with pytest.raises(ValueError):
        AlpacaBroker("", "secret", "https://paper-api.alpaca.markets")
