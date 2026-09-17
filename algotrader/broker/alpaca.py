"""Alpaca REST broker: paper and live trading through the identical API,
distinguished only by which base URL and API key pair are configured (see
config.ALPACA_BASE_URL / config.DRY_RUN). Docs: https://docs.alpaca.markets

Every order is submitted as a bracket (market entry + stop-loss + take-
profit legs) in one call, so the protective legs exist at the broker the
instant the entry does - they survive this process crashing, losing its
network connection, or being killed, which a purely in-memory stop could
never do.
"""

import time
from datetime import datetime, timezone

import requests

from ..models import AccountInfo, Bar, Order, OrderStatus, Position, Side
from .base import Broker, BrokerError

_STATUS_MAP = {
    "new": OrderStatus.SUBMITTED,
    "accepted": OrderStatus.ACCEPTED,
    "pending_new": OrderStatus.SUBMITTED,
    "accepted_for_bidding": OrderStatus.ACCEPTED,
    "filled": OrderStatus.FILLED,
    "partially_filled": OrderStatus.PARTIALLY_FILLED,
    "done_for_day": OrderStatus.ACCEPTED,
    "canceled": OrderStatus.CANCELED,
    "expired": OrderStatus.CANCELED,
    "replaced": OrderStatus.ACCEPTED,
    "pending_cancel": OrderStatus.ACCEPTED,
    "pending_replace": OrderStatus.ACCEPTED,
    "rejected": OrderStatus.REJECTED,
    "suspended": OrderStatus.ERROR,
    "calculated": OrderStatus.ACCEPTED,
}

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class AlpacaBroker(Broker):
    def __init__(
        self,
        api_key: str,
        secret_key: str,
        base_url: str,
        timeout: float = 10.0,
        max_retries: int = 3,
        backoff_base: float = 1.0,
    ):
        if not api_key or not secret_key:
            raise ValueError("AlpacaBroker requires both api_key and secret_key")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self._session = requests.Session()
        self._session.headers.update(
            {
                "APCA-API-KEY-ID": api_key,
                "APCA-API-SECRET-KEY": secret_key,
                "Content-Type": "application/json",
            }
        )

    # -- transport --------------------------------------------------------

    def _request(self, method: str, path: str, **kwargs) -> dict | list:
        url = f"{self.base_url}{path}"
        last_error: Exception | None = None

        for attempt in range(1, self.max_retries + 1):
            try:
                response = self._session.request(method, url, timeout=self.timeout, **kwargs)
            except requests.RequestException as exc:
                last_error = exc
            else:
                if response.status_code < 300:
                    return response.json() if response.content else {}
                if response.status_code not in _RETRYABLE_STATUS_CODES:
                    raise BrokerError(
                        f"{method} {path} failed with {response.status_code}: {response.text}"
                    )
                last_error = BrokerError(
                    f"{method} {path} failed with {response.status_code}: {response.text}"
                )

            if attempt < self.max_retries:
                time.sleep(self.backoff_base * (2 ** (attempt - 1)))

        raise BrokerError(
            f"{method} {path} failed after {self.max_retries} attempts: {last_error}"
        ) from last_error

    # -- translation --------------------------------------------------------

    @staticmethod
    def _parse_dt(value: str | None) -> datetime | None:
        if not value:
            return None
        return datetime.fromisoformat(value.replace("Z", "+00:00"))

    def _order_from_response(self, data: dict) -> Order:
        legs = data.get("legs") or []
        stop_leg = next((leg for leg in legs if leg.get("type") == "stop"), None)
        take_leg = next((leg for leg in legs if leg.get("type") == "limit"), None)

        return Order(
            id=data["client_order_id"],
            symbol=data["symbol"],
            side=Side(data["side"]),
            qty=float(data["qty"]),
            status=_STATUS_MAP.get(data["status"], OrderStatus.ERROR),
            submitted_at=self._parse_dt(data.get("submitted_at")) or datetime.now(timezone.utc),
            broker_order_id=data["id"],
            filled_at=self._parse_dt(data.get("filled_at")),
            filled_qty=float(data.get("filled_qty") or 0),
            filled_avg_price=float(data["filled_avg_price"]) if data.get("filled_avg_price") else None,
            stop_loss_price=float(stop_leg["stop_price"]) if stop_leg and stop_leg.get("stop_price") else None,
            take_profit_price=float(take_leg["limit_price"]) if take_leg and take_leg.get("limit_price") else None,
        )

    # -- Broker interface ---------------------------------------------------

    def get_account(self) -> AccountInfo:
        data = self._request("GET", "/v2/account")
        return AccountInfo(
            equity=float(data["equity"]),
            cash=float(data["cash"]),
            buying_power=float(data["buying_power"]),
        )

    def get_positions(self) -> dict[str, Position]:
        data = self._request("GET", "/v2/positions")
        positions: dict[str, Position] = {}
        for item in data:
            symbol = item["symbol"]
            positions[symbol] = Position(
                symbol=symbol,
                qty=float(item["qty"]),
                avg_entry_price=float(item["avg_entry_price"]),
                stop_loss_price=None,
                take_profit_price=None,
                opened_at=datetime.now(timezone.utc),
                entry_order_id="",
            )
        return positions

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
        payload = {
            "symbol": symbol,
            "qty": str(qty),
            "side": side.value,
            "type": "market",
            "time_in_force": "day",
            "order_class": "bracket",
            "client_order_id": client_order_id,
            "take_profit": {"limit_price": f"{take_profit_price:.2f}"},
            "stop_loss": {"stop_price": f"{stop_loss_price:.2f}"},
        }
        try:
            data = self._request("POST", "/v2/orders", json=payload)
        except BrokerError as exc:
            if "already exists" in str(exc).lower() or "422" in str(exc):
                # Idempotency: a retried submit with the same client_order_id
                # means the original may already be live at the broker -
                # fetch and return it instead of risking a duplicate order.
                return self._order_by_client_id(client_order_id)
            raise
        return self._order_from_response(data)

    def close_position(self, symbol: str, client_order_id: str, reference_price: float) -> Order:
        # Alpaca's DELETE /v2/positions/{symbol} market-closes the position
        # and cancels any of its open orders (including bracket legs) in one
        # call - exactly the exit semantics an EXIT_LONG signal needs.
        data = self._request("DELETE", f"/v2/positions/{symbol}")
        return self._order_from_response(data)

    def get_order(self, order_id: str) -> Order:
        data = self._request("GET", f"/v2/orders:by_client_order_id?client_order_id={order_id}")
        return self._order_from_response(data)

    def _order_by_client_id(self, client_order_id: str) -> Order:
        return self.get_order(client_order_id)

    def cancel_order(self, order_id: str) -> None:
        order = self.get_order(order_id)
        self._request("DELETE", f"/v2/orders/{order.broker_order_id}")

    def sync(self, latest_bars: dict[str, Bar]) -> list[Order]:
        # Alpaca fills bracket legs server-side; nothing to simulate here.
        # get_order() polling after submission is how the engine confirms
        # fills for orders it just placed.
        return []
