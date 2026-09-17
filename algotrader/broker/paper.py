"""Local paper-trading simulator: fills instantly at a reference price,
then tracks protective stop-loss/take-profit levels against subsequent bars.

This is the default broker (config.DRY_RUN=True) and is also what the
backtester runs against, so the exact same fill logic gets exercised by
every live-off run and every historical replay.
"""

import uuid
from datetime import datetime, timezone

from ..models import AccountInfo, Bar, Order, OrderStatus, Position, Side
from .base import Broker, BrokerError


class PaperBroker(Broker):
    def __init__(self, starting_cash: float = 100_000.0):
        self.cash = starting_cash
        self.positions: dict[str, Position] = {}
        self._orders: dict[str, Order] = {}
        # symbol -> (stop_loss_price, take_profit_price, position order id)
        self._brackets: dict[str, tuple[float, float, str]] = {}

    def get_account(self) -> AccountInfo:
        equity = self.cash + sum(
            pos.qty * pos.avg_entry_price for pos in self.positions.values()
        )
        return AccountInfo(equity=equity, cash=self.cash, buying_power=self.cash)

    def get_positions(self) -> dict[str, Position]:
        return dict(self.positions)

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
        if qty <= 0:
            raise BrokerError(f"qty must be positive, got {qty}")
        cost = qty * reference_price
        if side == Side.BUY and cost > self.cash:
            raise BrokerError(
                f"insufficient paper cash for {symbol}: need {cost:.2f}, have {self.cash:.2f}"
            )

        now = datetime.now(timezone.utc)
        if side == Side.BUY:
            self.cash -= cost
        else:
            self.cash += cost

        order = Order(
            id=client_order_id,
            symbol=symbol,
            side=side,
            qty=qty,
            status=OrderStatus.FILLED,
            submitted_at=now,
            broker_order_id=client_order_id,
            filled_at=now,
            filled_qty=qty,
            filled_avg_price=reference_price,
            stop_loss_price=stop_loss_price,
            take_profit_price=take_profit_price,
        )
        self._orders[order.id] = order

        self.positions[symbol] = Position(
            symbol=symbol,
            qty=qty if side == Side.BUY else -qty,
            avg_entry_price=reference_price,
            stop_loss_price=stop_loss_price,
            take_profit_price=take_profit_price,
            opened_at=now,
            entry_order_id=order.id,
        )
        self._brackets[symbol] = (stop_loss_price, take_profit_price, order.id)
        return order

    def close_position(self, symbol: str, client_order_id: str, reference_price: float) -> Order:
        position = self.positions.get(symbol)
        if position is None:
            raise BrokerError(f"no open paper position for {symbol}")

        now = datetime.now(timezone.utc)
        proceeds = position.qty * reference_price
        self.cash += proceeds

        order = Order(
            id=client_order_id,
            symbol=symbol,
            side=Side.SELL if position.qty > 0 else Side.BUY,
            qty=abs(position.qty),
            status=OrderStatus.FILLED,
            submitted_at=now,
            broker_order_id=client_order_id,
            filled_at=now,
            filled_qty=abs(position.qty),
            filled_avg_price=reference_price,
        )
        self._orders[order.id] = order
        del self.positions[symbol]
        self._brackets.pop(symbol, None)
        return order

    def get_order(self, order_id: str) -> Order:
        order = self._orders.get(order_id)
        if order is None:
            raise BrokerError(f"unknown paper order id {order_id}")
        return order

    def cancel_order(self, order_id: str) -> None:
        order = self._orders.get(order_id)
        if order is not None and order.status in (OrderStatus.NEW, OrderStatus.SUBMITTED, OrderStatus.ACCEPTED):
            order.status = OrderStatus.CANCELED

    def sync(self, latest_bars: dict[str, Bar]) -> list[Order]:
        """Check every open bracket against its symbol's latest bar. If a
        bar's range touches the stop-loss AND the take-profit (a gap
        through both), the stop-loss is assumed to fill first - the
        conservative assumption for risk purposes.
        """
        filled: list[Order] = []
        for symbol, (stop_price, take_price, _entry_order_id) in list(self._brackets.items()):
            position = self.positions.get(symbol)
            bar = latest_bars.get(symbol)
            if position is None or bar is None:
                continue

            is_long = position.qty > 0
            hit_stop = bar.low <= stop_price if is_long else bar.high >= stop_price
            hit_take = bar.high >= take_price if is_long else bar.low <= take_price

            fill_price = None
            if hit_stop:
                fill_price = stop_price
            elif hit_take:
                fill_price = take_price
            if fill_price is None:
                continue

            now = datetime.now(timezone.utc)
            proceeds = position.qty * fill_price
            self.cash += proceeds
            order = Order(
                id=uuid.uuid4().hex,
                symbol=symbol,
                side=Side.SELL if is_long else Side.BUY,
                qty=abs(position.qty),
                status=OrderStatus.FILLED,
                submitted_at=now,
                broker_order_id=uuid.uuid4().hex,
                filled_at=now,
                filled_qty=abs(position.qty),
                filled_avg_price=fill_price,
            )
            self._orders[order.id] = order
            del self.positions[symbol]
            del self._brackets[symbol]
            filled.append(order)
        return filled
