"""Broker interface. Every execution path in the engine goes through this,
so swapping brokers (or running against the paper simulator) never touches
strategy, risk, or engine-loop code.
"""

from abc import ABC, abstractmethod

from ..models import AccountInfo, Bar, Order, Position, Side


class BrokerError(Exception):
    """Raised for any broker call that could not be completed - a network
    failure, a rejected order, an exhausted retry budget. Callers (the
    engine) are expected to catch this around every broker call site and
    log-and-continue rather than let one bad call take the process down.
    """


class Broker(ABC):
    @abstractmethod
    def get_account(self) -> AccountInfo: ...

    @abstractmethod
    def get_positions(self) -> dict[str, Position]: ...

    @abstractmethod
    def submit_bracket_order(
        self,
        *,
        symbol: str,
        side: Side,
        qty: int,
        stop_loss_price: float,
        take_profit_price: float,
        client_order_id: str,
        reference_price: float,
    ) -> Order:
        """A single-leg market entry plus two protective legs (stop-loss,
        take-profit) submitted atomically. The protective legs must live at
        the broker, not just in engine memory, so a stop still protects the
        position even if this process crashes or loses connectivity.

        reference_price is the engine's most recent observed price for the
        symbol. A real broker ignores it (a live market order fills at
        whatever the market provides, confirmed afterwards via get_order);
        PaperBroker uses it as the simulated immediate fill price.
        """

    @abstractmethod
    def close_position(self, symbol: str, client_order_id: str, reference_price: float) -> Order:
        """Market-close the full position in symbol and cancel any
        remaining protective legs for it. reference_price: see
        submit_bracket_order."""

    @abstractmethod
    def get_order(self, order_id: str) -> Order: ...

    @abstractmethod
    def cancel_order(self, order_id: str) -> None: ...

    def sync(self, latest_bars: dict[str, Bar]) -> list[Order]:
        """Reconcile local expectations with the broker's view of the
        world - e.g. a bracket's protective leg filling asynchronously,
        away from any action the engine itself just took. Returns orders
        whose status changed since the last call. Default: no-op (a broker
        that fills brackets server-side, like Alpaca, can rely on get_order
        polling instead); PaperBroker overrides this to simulate fills.
        """
        return []
