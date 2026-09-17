"""Example strategy: fast/slow simple-moving-average crossover.

Entry: buy when the fast SMA crosses above the slow SMA on 1-minute data.
Exit:  sell when the fast SMA crosses below the slow SMA (the stop-loss /
take-profit exit path is handled independently by the broker's bracket order
and the risk manager, not by this strategy - see docs/ALGOTRADER_DESIGN.md).

A "cross" requires comparing the fast/slow relationship on the two most
recent bars, so this needs slow_period + 1 bars of history before it can
say anything other than HOLD.
"""

from collections import deque

from ..models import Bar, Signal, SignalAction
from .base import Strategy


def _sma(values: list[float], period: int) -> float:
    window = values[-period:]
    return sum(window) / len(window)


class MovingAverageCrossoverStrategy(Strategy):
    name = "ma_crossover"

    def __init__(self, fast_period: int = 5, slow_period: int = 20):
        if fast_period <= 0 or slow_period <= 0:
            raise ValueError("periods must be positive")
        if fast_period >= slow_period:
            raise ValueError("fast_period must be shorter than slow_period")
        self.fast_period = fast_period
        self.slow_period = slow_period

    def required_history(self) -> int:
        return self.slow_period + 1

    def generate_signal(self, symbol: str, bars: deque[Bar]) -> Signal:
        latest = bars[-1]
        if len(bars) < self.required_history():
            return Signal(symbol, latest.timestamp, SignalAction.HOLD, latest.close, "insufficient history")

        closes = [b.close for b in bars]
        fast_now = _sma(closes, self.fast_period)
        slow_now = _sma(closes, self.slow_period)
        fast_prev = _sma(closes[:-1], self.fast_period)
        slow_prev = _sma(closes[:-1], self.slow_period)

        crossed_up = fast_prev <= slow_prev and fast_now > slow_now
        crossed_down = fast_prev >= slow_prev and fast_now < slow_now

        if crossed_up:
            reason = (
                f"{self.fast_period}-SMA ({fast_now:.4f}) crossed above "
                f"{self.slow_period}-SMA ({slow_now:.4f})"
            )
            return Signal(symbol, latest.timestamp, SignalAction.ENTER_LONG, latest.close, reason)

        if crossed_down:
            reason = (
                f"{self.fast_period}-SMA ({fast_now:.4f}) crossed below "
                f"{self.slow_period}-SMA ({slow_now:.4f})"
            )
            return Signal(symbol, latest.timestamp, SignalAction.EXIT_LONG, latest.close, reason)

        return Signal(symbol, latest.timestamp, SignalAction.HOLD, latest.close, "no crossover")
