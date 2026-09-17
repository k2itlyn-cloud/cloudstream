import pytest

from algotrader.broker.base import BrokerError
from algotrader.broker.paper import PaperBroker
from algotrader.models import OrderStatus, Side


def test_submit_bracket_order_fills_immediately_and_debits_cash():
    broker = PaperBroker(starting_cash=10_000)
    order = broker.submit_bracket_order(
        symbol="AAPL", side=Side.BUY, qty=10,
        stop_loss_price=99.0, take_profit_price=105.0,
        client_order_id="c1", reference_price=100.0,
    )
    assert order.status == OrderStatus.FILLED
    assert order.filled_qty == 10
    assert broker.cash == 10_000 - 1000
    assert broker.positions["AAPL"].qty == 10


def test_submit_bracket_order_rejects_insufficient_cash():
    broker = PaperBroker(starting_cash=100)
    with pytest.raises(BrokerError):
        broker.submit_bracket_order(
            symbol="AAPL", side=Side.BUY, qty=10,
            stop_loss_price=99.0, take_profit_price=105.0,
            client_order_id="c1", reference_price=100.0,
        )


def test_close_position_credits_cash_and_removes_position():
    broker = PaperBroker(starting_cash=10_000)
    broker.submit_bracket_order(
        symbol="AAPL", side=Side.BUY, qty=10,
        stop_loss_price=99.0, take_profit_price=105.0,
        client_order_id="c1", reference_price=100.0,
    )
    order = broker.close_position("AAPL", "c2", reference_price=102.0)
    assert order.status == OrderStatus.FILLED
    assert "AAPL" not in broker.positions
    assert broker.cash == 10_000 - 1000 + 1020


def test_close_position_without_open_position_raises():
    broker = PaperBroker(starting_cash=10_000)
    with pytest.raises(BrokerError):
        broker.close_position("AAPL", "c1", reference_price=100.0)


def test_sync_fills_take_profit(bar_factory):
    broker = PaperBroker(starting_cash=10_000)
    broker.submit_bracket_order(
        symbol="AAPL", side=Side.BUY, qty=10,
        stop_loss_price=95.0, take_profit_price=105.0,
        client_order_id="c1", reference_price=100.0,
    )
    bar = bar_factory("AAPL", [106])[0]
    filled = broker.sync({"AAPL": bar})
    assert len(filled) == 1
    assert filled[0].filled_avg_price == 105.0
    assert "AAPL" not in broker.positions
    assert broker.cash == 10_000 - 1000 + 1050


def test_sync_fills_stop_loss(bar_factory):
    broker = PaperBroker(starting_cash=10_000)
    broker.submit_bracket_order(
        symbol="AAPL", side=Side.BUY, qty=10,
        stop_loss_price=95.0, take_profit_price=105.0,
        client_order_id="c1", reference_price=100.0,
    )
    bar = bar_factory("AAPL", [94])[0]
    filled = broker.sync({"AAPL": bar})
    assert len(filled) == 1
    assert filled[0].filled_avg_price == 95.0
    assert "AAPL" not in broker.positions


def test_sync_ignores_bars_within_bracket_range(bar_factory):
    broker = PaperBroker(starting_cash=10_000)
    broker.submit_bracket_order(
        symbol="AAPL", side=Side.BUY, qty=10,
        stop_loss_price=95.0, take_profit_price=105.0,
        client_order_id="c1", reference_price=100.0,
    )
    bar = bar_factory("AAPL", [101])[0]
    filled = broker.sync({"AAPL": bar})
    assert filled == []
    assert "AAPL" in broker.positions


def test_get_order_unknown_id_raises():
    broker = PaperBroker()
    with pytest.raises(BrokerError):
        broker.get_order("nonexistent")


def test_get_account_reflects_open_positions():
    broker = PaperBroker(starting_cash=10_000)
    broker.submit_bracket_order(
        symbol="AAPL", side=Side.BUY, qty=10,
        stop_loss_price=95.0, take_profit_price=105.0,
        client_order_id="c1", reference_price=100.0,
    )
    account = broker.get_account()
    assert account.cash == 9_000
    assert account.equity == 10_000  # cash + position value at entry price
