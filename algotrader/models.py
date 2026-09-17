"""Shared data types passed between every algotrader component."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class Side(str, Enum):
    BUY = "buy"
    SELL = "sell"


class SignalAction(str, Enum):
    ENTER_LONG = "enter_long"
    EXIT_LONG = "exit_long"
    HOLD = "hold"


class OrderStatus(str, Enum):
    NEW = "new"
    SUBMITTED = "submitted"
    ACCEPTED = "accepted"
    FILLED = "filled"
    PARTIALLY_FILLED = "partially_filled"
    REJECTED = "rejected"
    CANCELED = "canceled"
    ERROR = "error"


@dataclass(frozen=True)
class Bar:
    """One OHLCV bar. timestamp is the bar's close time, UTC."""

    symbol: str
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass(frozen=True)
class Signal:
    symbol: str
    timestamp: datetime
    action: SignalAction
    price: float
    reason: str


@dataclass
class Order:
    id: str  # our client_order_id - stable across retries, used for idempotency
    symbol: str
    side: Side
    qty: float
    status: OrderStatus
    submitted_at: datetime
    broker_order_id: str | None = None
    filled_at: datetime | None = None
    filled_qty: float = 0.0
    filled_avg_price: float | None = None
    stop_loss_price: float | None = None
    take_profit_price: float | None = None
    error: str | None = None


@dataclass
class Position:
    symbol: str
    qty: float
    avg_entry_price: float
    stop_loss_price: float | None
    take_profit_price: float | None
    opened_at: datetime
    entry_order_id: str


@dataclass
class AccountInfo:
    equity: float
    cash: float
    buying_power: float


@dataclass
class RiskDecision:
    allowed: bool
    reasons: list[str] = field(default_factory=list)

    def __bool__(self) -> bool:
        return self.allowed
