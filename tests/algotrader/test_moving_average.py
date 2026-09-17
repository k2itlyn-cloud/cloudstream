from collections import deque

import pytest

from algotrader.models import SignalAction
from algotrader.strategy.moving_average import MovingAverageCrossoverStrategy


def _feed(strategy, symbol, bars):
    history = deque(maxlen=100)
    signals = []
    for bar in bars:
        history.append(bar)
        signals.append(strategy.generate_signal(symbol, history))
    return signals


def test_rejects_invalid_periods():
    with pytest.raises(ValueError):
        MovingAverageCrossoverStrategy(fast_period=0, slow_period=20)
    with pytest.raises(ValueError):
        MovingAverageCrossoverStrategy(fast_period=20, slow_period=5)


def test_holds_until_enough_history(bar_factory):
    strategy = MovingAverageCrossoverStrategy(fast_period=5, slow_period=20)
    bars = bar_factory("TEST", [100] * 15)
    signals = _feed(strategy, "TEST", bars)
    assert all(s.action == SignalAction.HOLD for s in signals)
    assert signals[-1].reason == "insufficient history"


def test_detects_golden_and_death_cross(bar_factory):
    strategy = MovingAverageCrossoverStrategy(fast_period=5, slow_period=20)
    closes = [100] * 20 + [100 + i for i in range(1, 16)] + [115 - i for i in range(1, 16)]
    bars = bar_factory("TEST", closes)
    signals = _feed(strategy, "TEST", bars)

    actions = [s.action for s in signals]
    assert actions.count(SignalAction.ENTER_LONG) == 1
    assert actions.count(SignalAction.EXIT_LONG) == 1
    assert actions.index(SignalAction.ENTER_LONG) < actions.index(SignalAction.EXIT_LONG)

    enter_signal = signals[actions.index(SignalAction.ENTER_LONG)]
    assert "crossed above" in enter_signal.reason
    exit_signal = signals[actions.index(SignalAction.EXIT_LONG)]
    assert "crossed below" in exit_signal.reason


def test_flat_prices_never_cross(bar_factory):
    strategy = MovingAverageCrossoverStrategy(fast_period=5, slow_period=20)
    bars = bar_factory("TEST", [100] * 40)
    signals = _feed(strategy, "TEST", bars)
    assert all(s.action == SignalAction.HOLD for s in signals)
