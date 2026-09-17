"""Strategy interface. Every strategy is a pure function of bar history."""

from abc import ABC, abstractmethod
from collections import deque

from ..models import Bar, Signal


class Strategy(ABC):
    """Stateless with respect to positions - a strategy only ever says what
    it would like to happen next (enter/exit/hold) based on price history.
    Whether that turns into an order is the risk manager's and engine's job,
    not the strategy's - this keeps entry/exit logic independently testable
    and swappable without touching risk or execution code.
    """

    name: str = "base"

    @abstractmethod
    def required_history(self) -> int:
        """Minimum number of bars needed before generate_signal is meaningful."""

    @abstractmethod
    def generate_signal(self, symbol: str, bars: deque[Bar]) -> Signal:
        """bars is the most recent `required_history()`-or-more closed bars,
        oldest first, ending with the bar just closed. Must not mutate bars.
        """
