"""The 1-minute trading loop: ties data feed, strategy, risk manager, broker,
and logging together. See docs/ALGOTRADER_DESIGN.md for the full design and
the fail-safes this module implements.

process_tick() does exactly one pass over every configured symbol and is
fully synchronous and side-effect-scoped, so it can be unit tested directly
without threading or real sleeps; run() is a thin wrapper that calls it once
a minute forever.
"""

import signal
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from . import config, state
from .broker.base import Broker, BrokerError
from .data_feed.base import DataFeed, DataFeedError
from .logging_setup import log_system_event, log_trade_event
from .models import Order, OrderStatus, Position, Side, SignalAction
from .risk import EngineRiskState, RiskManager
from .strategy.base import Strategy


def _minute_bucket(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%dT%H:%M")


class TradingEngine:
    def __init__(
        self,
        symbols: list[str],
        strategy: Strategy,
        risk_manager: RiskManager,
        broker: Broker,
        data_feed: DataFeed,
        state_path=None,
        kill_switch_path=None,
        market_tz: str = config.MARKET_TZ,
    ):
        self.symbols = symbols
        self.strategy = strategy
        self.risk_manager = risk_manager
        self.broker = broker
        self.data_feed = data_feed
        self.state_path = state_path or config.STATE_PATH
        self.kill_switch_path = kill_switch_path or config.KILL_SWITCH_PATH
        self.market_tz = ZoneInfo(market_tz)

        history_len = strategy.required_history() + 50
        self.history: dict[str, deque] = {s: deque(maxlen=history_len) for s in symbols}
        self.positions: dict[str, Position] = {}
        self.pending_entries: dict[str, Order] = {}
        self.pending_exits: dict[str, Order] = {}
        self.state = state.load(self.state_path)
        self._stop_requested = False

    # -- lifecycle ----------------------------------------------------------

    def request_stop(self, *_args) -> None:
        self._stop_requested = True

    def _install_signal_handlers(self) -> None:
        # Deliberately does NOT cancel open bracket orders on shutdown - a
        # stop-loss/take-profit already live at the broker must keep
        # protecting an open position even after this process exits.
        signal.signal(signal.SIGINT, self.request_stop)
        signal.signal(signal.SIGTERM, self.request_stop)

    def _within_market_hours(self, now: datetime | None = None) -> bool:
        # Regular session only, weekday-based. Does not account for market
        # holidays or early closes - a known gap, see docs/ALGOTRADER_DESIGN.md.
        now = (now or datetime.now(timezone.utc)).astimezone(self.market_tz)
        if now.weekday() >= 5:
            return False
        minutes = now.hour * 60 + now.minute
        return 9 * 60 + 30 <= minutes < 16 * 60

    def _sleep_until_next_minute(self) -> None:
        now = time.time()
        target = (int(now // 60) + 1) * 60 + 2  # +2s buffer for the feed to settle the closed bar
        while not self._stop_requested and time.time() < target:
            time.sleep(min(1.0, target - time.time()))

    def _seed_history(self) -> None:
        for symbol in self.symbols:
            try:
                bars = self.data_feed.get_recent_bars(symbol, self.strategy.required_history() + 5)
            except DataFeedError as exc:
                log_system_event("warning", "failed to seed history", symbol=symbol, error=str(exc))
                continue
            for bar in bars:
                self.history[symbol].append(bar)

    def _reconcile_positions(self) -> None:
        try:
            self.positions = self.broker.get_positions()
        except BrokerError as exc:
            log_system_event("warning", "failed to reconcile positions at startup", error=str(exc))

    def _safe_get_equity(self) -> float | None:
        try:
            return self.broker.get_account().equity
        except BrokerError as exc:
            log_system_event("error", "failed to fetch account equity", error=str(exc))
            return None

    def run(self) -> None:
        self._install_signal_handlers()
        config.ensure_dirs()

        mode = "LIVE" if (not config.DRY_RUN and config.is_live_endpoint()) else "PAPER"
        log_system_event(
            "info", "engine starting",
            mode=mode, symbols=self.symbols, strategy=self.strategy.name,
        )

        equity = self._safe_get_equity()
        if equity is not None and self.state.day_start_equity == 0.0:
            self.state.day_start_equity = equity
        self._seed_history()
        self._reconcile_positions()
        state.save(self.state, self.state_path)

        while not self._stop_requested:
            self._sleep_until_next_minute()
            if self._stop_requested:
                break
            if self.kill_switch_path.exists():
                log_system_event("warning", "kill switch file present - stopping", path=str(self.kill_switch_path))
                break
            if not self._within_market_hours():
                continue

            self.process_tick()
            state.save(self.state, self.state_path)

        log_system_event("info", "engine stopped")

    # -- per-tick processing --------------------------------------------------

    def process_tick(self) -> None:
        equity = self._safe_get_equity()
        if equity is not None:
            if self.state.roll_to_new_day_if_needed(equity):
                log_system_event("info", "new trading day - counters reset", day_start_equity=equity)

        for symbol in self.symbols:
            try:
                self._process_symbol(symbol, equity)
                self.state.record_success()
            except Exception as exc:  # noqa: BLE001 - one symbol's failure must never take the loop down
                tripped = self.state.record_error(config.MAX_CONSECUTIVE_ERRORS)
                log_system_event("error", "error processing symbol", symbol=symbol, error=str(exc))
                if tripped:
                    log_system_event("critical", "consecutive error limit reached - halting new entries")

        try:
            latest_bars = {s: h[-1] for s, h in self.history.items() if h}
            for order in self.broker.sync(latest_bars):
                self._on_position_closed(order, reason="stop-loss/take-profit triggered")
        except BrokerError as exc:
            log_system_event("error", "broker sync failed", error=str(exc))

    def _process_symbol(self, symbol: str, equity: float | None) -> None:
        self._resolve_pending(symbol)

        try:
            bars = self.data_feed.get_recent_bars(symbol, 3)
        except DataFeedError as exc:
            raise RuntimeError(f"data feed error for {symbol}: {exc}") from exc

        known_ts = {b.timestamp for b in self.history[symbol]}
        for bar in bars:
            if bar.timestamp not in known_ts:
                self.history[symbol].append(bar)

        if len(self.history[symbol]) < self.strategy.required_history():
            return

        sig = self.strategy.generate_signal(symbol, self.history[symbol])

        if symbol in self.pending_entries or symbol in self.pending_exits:
            return  # an order is still in flight for this symbol - don't double up

        if sig.action == SignalAction.ENTER_LONG:
            self._handle_entry_signal(symbol, sig, equity)
        elif sig.action == SignalAction.EXIT_LONG:
            self._handle_exit_signal(symbol, sig)

    def _handle_entry_signal(self, symbol: str, sig, equity: float | None) -> None:
        if symbol in self.positions:
            return
        if equity is None:
            log_system_event("warning", "skipping entry - no equity data", symbol=symbol)
            return

        risk_state = EngineRiskState(
            equity=equity,
            day_start_equity=self.state.day_start_equity or equity,
            open_position_count=len(self.positions),
            orders_today=self.state.orders_today,
            orders_this_minute=(
                self.state.orders_this_minute
                if self.state.last_minute_bucket == _minute_bucket(sig.timestamp)
                else 0
            ),
            halted=self.state.halted,
            halt_reason=self.state.halt_reason,
        )
        decision = self.risk_manager.allow_new_entry(risk_state)
        if not decision.allowed:
            log_trade_event(
                action="Buy", symbol=symbol, price=sig.price, quantity=0,
                status="Blocked", strategy=self.strategy.name, reason="; ".join(decision.reasons),
            )
            return

        stop_price, take_price = self.risk_manager.stop_and_take_profit(sig.price)
        qty = self.risk_manager.position_size(equity, sig.price, stop_price)
        if qty <= 0:
            log_trade_event(
                action="Buy", symbol=symbol, price=sig.price, quantity=0,
                status="Skipped", strategy=self.strategy.name,
                reason="position size rounded to 0 shares",
            )
            return

        client_order_id = f"algotrader-{symbol}-{uuid.uuid4().hex[:16]}"
        try:
            order = self.broker.submit_bracket_order(
                symbol=symbol, side=Side.BUY, qty=qty,
                stop_loss_price=stop_price, take_profit_price=take_price,
                client_order_id=client_order_id, reference_price=sig.price,
            )
        except BrokerError as exc:
            log_trade_event(
                action="Buy", symbol=symbol, price=sig.price, quantity=qty,
                status="Error", strategy=self.strategy.name, reason=str(exc),
            )
            raise

        log_trade_event(
            action="Buy", symbol=symbol, price=sig.price, quantity=qty,
            status="Submitted", order_id=order.id, strategy=self.strategy.name,
            reason=sig.reason, stop_loss=stop_price, take_profit=take_price,
        )
        self.pending_entries[symbol] = order
        self._confirm_and_settle(symbol, order, is_entry=True)

    def _handle_exit_signal(self, symbol: str, sig) -> None:
        position = self.positions.get(symbol)
        if position is None:
            return

        client_order_id = f"algotrader-{symbol}-exit-{uuid.uuid4().hex[:16]}"
        try:
            order = self.broker.close_position(symbol, client_order_id, reference_price=sig.price)
        except BrokerError as exc:
            log_trade_event(
                action="Sell", symbol=symbol, price=sig.price, quantity=abs(position.qty),
                status="Error", strategy=self.strategy.name, reason=str(exc),
            )
            raise

        log_trade_event(
            action="Sell", symbol=symbol, price=sig.price, quantity=abs(position.qty),
            status="Submitted", order_id=order.id, strategy=self.strategy.name, reason=sig.reason,
        )
        self.pending_exits[symbol] = order
        self._confirm_and_settle(symbol, order, is_entry=False)

    def _confirm_and_settle(self, symbol: str, order: Order, is_entry: bool) -> None:
        confirmed = order
        for attempt in range(config.ORDER_CONFIRM_ATTEMPTS):
            if confirmed.status in (OrderStatus.FILLED, OrderStatus.REJECTED, OrderStatus.CANCELED, OrderStatus.ERROR):
                break
            time.sleep(config.ORDER_CONFIRM_DELAY_SECONDS)
            try:
                confirmed = self.broker.get_order(order.id)
            except BrokerError as exc:
                log_system_event("warning", "order confirmation poll failed", symbol=symbol, error=str(exc))
                break

        action = "Buy" if is_entry else "Sell"
        if confirmed.status == OrderStatus.FILLED:
            log_trade_event(
                action=action, symbol=symbol, price=confirmed.filled_avg_price, quantity=confirmed.filled_qty,
                status="Executed Successfully", order_id=order.id, strategy=self.strategy.name,
            )
            if is_entry:
                self.positions[symbol] = Position(
                    symbol=symbol, qty=confirmed.filled_qty, avg_entry_price=confirmed.filled_avg_price,
                    stop_loss_price=confirmed.stop_loss_price, take_profit_price=confirmed.take_profit_price,
                    opened_at=confirmed.filled_at or datetime.now(timezone.utc), entry_order_id=order.id,
                )
                self.state.note_order(_minute_bucket(confirmed.filled_at or datetime.now(timezone.utc)))
                self.pending_entries.pop(symbol, None)
            else:
                self.positions.pop(symbol, None)
                self.state.note_order(_minute_bucket(confirmed.filled_at or datetime.now(timezone.utc)))
                self.pending_exits.pop(symbol, None)
        elif confirmed.status in (OrderStatus.REJECTED, OrderStatus.CANCELED, OrderStatus.ERROR):
            log_trade_event(
                action=action, symbol=symbol, price=None, quantity=order.qty,
                status=f"Failed ({confirmed.status.value})", order_id=order.id, strategy=self.strategy.name,
                reason=confirmed.error,
            )
            self.pending_entries.pop(symbol, None)
            self.pending_exits.pop(symbol, None)
        else:
            log_trade_event(
                action=action, symbol=symbol, price=None, quantity=order.qty,
                status=f"Unconfirmed ({confirmed.status.value})", order_id=order.id, strategy=self.strategy.name,
                reason="will retry confirmation next tick",
            )
            # left in pending_entries/pending_exits - _resolve_pending() will
            # pick it back up on the next tick rather than double-submitting.

    def _resolve_pending(self, symbol: str) -> None:
        order = self.pending_entries.get(symbol) or self.pending_exits.get(symbol)
        if order is None:
            return
        is_entry = symbol in self.pending_entries
        try:
            confirmed = self.broker.get_order(order.id)
        except BrokerError as exc:
            log_system_event("warning", "pending order resolution failed", symbol=symbol, error=str(exc))
            return
        self._confirm_and_settle(symbol, confirmed, is_entry=is_entry)

    def _on_position_closed(self, order: Order, reason: str) -> None:
        symbol = order.symbol
        self.positions.pop(symbol, None)
        self.state.note_order(_minute_bucket(order.filled_at or datetime.now(timezone.utc)))
        log_trade_event(
            action="Sell" if order.side == Side.SELL else "Buy",
            symbol=symbol, price=order.filled_avg_price, quantity=order.filled_qty,
            status="Executed Successfully", order_id=order.id, strategy=self.strategy.name, reason=reason,
        )
