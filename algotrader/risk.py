"""Risk management: position sizing, stop-loss/take-profit levels, and the
circuit breakers that halt new entries under bad conditions.

Deterministic on purpose, same reasoning as cloudstream/modules/risk_manager.py
- sizing math and circuit breakers need to be exact and reproducible, not a
model's best guess, even though this package doesn't share code with
cloudstream (see docs/ALGOTRADER_DESIGN.md for why they're separate).
"""

import math
from dataclasses import dataclass

from .models import RiskDecision


@dataclass
class RiskConfig:
    risk_per_trade_pct: float = 1.0
    max_position_pct: float = 10.0
    stop_loss_pct: float = 0.5
    take_profit_pct: float = 1.0
    max_daily_loss_pct: float = 3.0
    max_open_positions: int = 5
    max_orders_per_minute: int = 5
    max_orders_per_day: int = 60


@dataclass
class EngineRiskState:
    """The subset of engine state the risk manager needs to evaluate a new
    entry - passed in fresh each call rather than held internally, so risk
    decisions stay pure and easy to unit test.
    """

    equity: float
    day_start_equity: float
    open_position_count: int
    orders_today: int
    orders_this_minute: int
    halted: bool
    halt_reason: str | None = None


class RiskManager:
    def __init__(self, cfg: RiskConfig):
        self.cfg = cfg

    def stop_and_take_profit(self, entry_price: float) -> tuple[float, float]:
        """Percent-based stop-loss/take-profit around an entry price. A
        strategy that wants a different stop distance (e.g. ATR-based) can
        override this by constructing its own RiskManager subclass - the
        engine only ever calls this method, never hardcodes the formula.
        """
        stop_price = round(entry_price * (1 - self.cfg.stop_loss_pct / 100), 2)
        take_price = round(entry_price * (1 + self.cfg.take_profit_pct / 100), 2)
        return stop_price, take_price

    def position_size(self, equity: float, entry_price: float, stop_price: float) -> int:
        if equity <= 0 or entry_price <= 0:
            return 0
        per_share_risk = abs(entry_price - stop_price)
        if per_share_risk <= 0:
            return 0

        risk_amount = equity * (self.cfg.risk_per_trade_pct / 100)
        shares_by_risk = math.floor(risk_amount / per_share_risk)

        max_position_value = equity * (self.cfg.max_position_pct / 100)
        shares_by_cap = math.floor(max_position_value / entry_price)

        return max(0, min(shares_by_risk, shares_by_cap))

    def daily_pnl_pct(self, equity: float, day_start_equity: float) -> float:
        if day_start_equity <= 0:
            return 0.0
        return (equity - day_start_equity) / day_start_equity * 100

    def allow_new_entry(self, state: EngineRiskState) -> RiskDecision:
        reasons: list[str] = []

        if state.halted:
            reasons.append(f"engine is halted: {state.halt_reason or 'unspecified'}")

        pnl_pct = self.daily_pnl_pct(state.equity, state.day_start_equity)
        if pnl_pct <= -abs(self.cfg.max_daily_loss_pct):
            reasons.append(
                f"daily loss circuit breaker: equity is {pnl_pct:.2f}% from the day's "
                f"start, at/below the -{self.cfg.max_daily_loss_pct}% limit"
            )

        if state.open_position_count >= self.cfg.max_open_positions:
            reasons.append(
                f"max open positions reached ({state.open_position_count}/{self.cfg.max_open_positions})"
            )

        if state.orders_this_minute >= self.cfg.max_orders_per_minute:
            reasons.append(
                f"max orders per minute reached ({state.orders_this_minute}/{self.cfg.max_orders_per_minute}) "
                "- throttled to avoid runaway order submission"
            )

        if state.orders_today >= self.cfg.max_orders_per_day:
            reasons.append(f"max orders per day reached ({state.orders_today}/{self.cfg.max_orders_per_day})")

        return RiskDecision(allowed=not reasons, reasons=reasons)
