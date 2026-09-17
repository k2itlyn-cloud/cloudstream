"""Historical replay: runs the exact same Strategy + RiskManager + PaperBroker
fill logic the live/paper engine uses, bar by bar, over historical data.
This is the "rigorous testing... using historical data" leg of the system -
the live engine and the backtester are not two independent implementations
that could quietly drift apart.
"""

from collections import deque
from dataclasses import dataclass, field

from .broker.paper import PaperBroker
from .models import Bar, Side, SignalAction
from .risk import RiskManager
from .strategy.base import Strategy


@dataclass
class BacktestTrade:
    symbol: str
    side: str
    qty: float
    price: float
    timestamp: str
    reason: str


@dataclass
class BacktestResult:
    starting_equity: float
    ending_equity: float
    trades: list[BacktestTrade] = field(default_factory=list)
    equity_curve: list[float] = field(default_factory=list)

    @property
    def total_return_pct(self) -> float:
        if self.starting_equity == 0:
            return 0.0
        return (self.ending_equity - self.starting_equity) / self.starting_equity * 100

    @property
    def num_trades(self) -> int:
        return len(self.trades)

    @property
    def max_drawdown_pct(self) -> float:
        peak = float("-inf")
        max_dd = 0.0
        for equity in self.equity_curve:
            peak = max(peak, equity)
            if peak > 0:
                max_dd = max(max_dd, (peak - equity) / peak * 100)
        return max_dd


def run_backtest(
    bars_by_symbol: dict[str, list[Bar]],
    strategy: Strategy,
    risk_manager: RiskManager,
    starting_equity: float = 100_000.0,
) -> BacktestResult:
    broker = PaperBroker(starting_cash=starting_equity)
    history: dict[str, deque] = {
        symbol: deque(maxlen=strategy.required_history() + 50) for symbol in bars_by_symbol
    }
    trades: list[BacktestTrade] = []
    equity_curve: list[float] = []
    last_price: dict[str, float] = {}

    def mark_to_market_equity() -> float:
        # PaperBroker.get_account() values open positions at their entry
        # price, which is fine for cash accounting but understates floating
        # P&L for an equity curve - mark to the latest seen price instead.
        unrealized = sum(
            pos.qty * last_price.get(sym, pos.avg_entry_price)
            for sym, pos in broker.positions.items()
        )
        return broker.cash + unrealized

    # Merge all symbols' bars into one chronological timeline so positions
    # in one symbol can't peek at another symbol's future bars.
    timeline: list[Bar] = sorted(
        (bar for bars in bars_by_symbol.values() for bar in bars), key=lambda b: b.timestamp
    )

    for bar in timeline:
        symbol = bar.symbol
        last_price[symbol] = bar.close
        history[symbol].append(bar)
        if len(history[symbol]) < strategy.required_history():
            equity_curve.append(mark_to_market_equity())
            continue

        for filled in broker.sync({symbol: bar}):
            trades.append(
                BacktestTrade(
                    symbol=symbol, side=filled.side.value, qty=filled.filled_qty,
                    price=filled.filled_avg_price, timestamp=bar.timestamp.isoformat(),
                    reason="stop-loss/take-profit",
                )
            )

        sig = strategy.generate_signal(symbol, history[symbol])
        position = broker.positions.get(symbol)

        if sig.action == SignalAction.ENTER_LONG and position is None:
            equity = mark_to_market_equity()
            stop_price, take_price = risk_manager.stop_and_take_profit(sig.price)
            qty = risk_manager.position_size(equity, sig.price, stop_price)
            if qty > 0:
                order = broker.submit_bracket_order(
                    symbol=symbol, side=Side.BUY, qty=qty,
                    stop_loss_price=stop_price, take_profit_price=take_price,
                    client_order_id=f"bt-{symbol}-{bar.timestamp.isoformat()}",
                    reference_price=sig.price,
                )
                trades.append(
                    BacktestTrade(
                        symbol=symbol, side="buy", qty=order.filled_qty, price=order.filled_avg_price,
                        timestamp=bar.timestamp.isoformat(), reason=sig.reason,
                    )
                )

        elif sig.action == SignalAction.EXIT_LONG and position is not None:
            order = broker.close_position(
                symbol, f"bt-{symbol}-exit-{bar.timestamp.isoformat()}", reference_price=sig.price
            )
            trades.append(
                BacktestTrade(
                    symbol=symbol, side="sell", qty=order.filled_qty, price=order.filled_avg_price,
                    timestamp=bar.timestamp.isoformat(), reason=sig.reason,
                )
            )

        equity_curve.append(mark_to_market_equity())

    ending_equity = mark_to_market_equity()
    return BacktestResult(
        starting_equity=starting_equity,
        ending_equity=ending_equity,
        trades=trades,
        equity_curve=equity_curve,
    )
