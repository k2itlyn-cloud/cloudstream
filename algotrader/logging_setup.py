"""Structured, timestamped logging for auditing and analysis.

Two separate log streams, both JSON-lines so they're easy to grep or load
into pandas later:

- system.log  - one line per system event (startup, signals, risk blocks,
  broker/data errors, halts, shutdown). Rotates so it can run unattended
  indefinitely without filling the disk.
- trades.log  - one line per order lifecycle event (submitted / confirmed /
  rejected / error), in the exact field set the spec calls for (timestamp,
  action, price, quantity, status) plus enough extra context to reconstruct
  what happened and why.

Everything also mirrors to the console so a foreground run is watchable
live; only the file handlers rotate.
"""

import json
import logging
import logging.handlers
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config

_TRADE_LOGGER_NAME = "algotrader.trades"
_SYSTEM_LOGGER_NAME = "algotrader.system"

_configured = False


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra = getattr(record, "fields", None)
        if extra:
            payload.update(extra)
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def _make_file_handler(path: Path) -> logging.Handler:
    handler = logging.handlers.RotatingFileHandler(
        path, maxBytes=10 * 1024 * 1024, backupCount=5
    )
    handler.setFormatter(_JsonFormatter())
    return handler


def configure(log_dir: Path | None = None) -> None:
    """Idempotent: safe to call more than once (e.g. from tests and CLI)."""
    global _configured
    log_dir = log_dir or config.LOG_DIR
    log_dir.mkdir(parents=True, exist_ok=True)

    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))

    system_logger = logging.getLogger(_SYSTEM_LOGGER_NAME)
    system_logger.setLevel(logging.INFO)
    system_logger.handlers.clear()
    system_logger.addHandler(_make_file_handler(log_dir / "system.log"))
    system_logger.addHandler(console)
    system_logger.propagate = False

    trade_logger = logging.getLogger(_TRADE_LOGGER_NAME)
    trade_logger.setLevel(logging.INFO)
    trade_logger.handlers.clear()
    trade_logger.addHandler(_make_file_handler(log_dir / "trades.log"))
    trade_logger.addHandler(console)
    trade_logger.propagate = False

    _configured = True


def _ensure_configured() -> None:
    if not _configured:
        configure()


def get_system_logger() -> logging.Logger:
    _ensure_configured()
    return logging.getLogger(_SYSTEM_LOGGER_NAME)


def log_system_event(level: str, message: str, **fields: Any) -> None:
    logger = get_system_logger()
    logger.log(getattr(logging, level.upper()), message, extra={"fields": fields})


def log_trade_event(
    *,
    action: str,
    symbol: str,
    price: float | None,
    quantity: float,
    status: str,
    order_id: str | None = None,
    strategy: str | None = None,
    reason: str | None = None,
    **extra: Any,
) -> None:
    """Timestamp: [ISO 8601], Action: Buy, Price: [price], Quantity: [amount],
    Status: Executed Successfully - as a structured JSON line rather than
    that literal string, so it can be parsed and aggregated later.
    """
    _ensure_configured()
    logger = logging.getLogger(_TRADE_LOGGER_NAME)
    fields = {
        "action": action,
        "symbol": symbol,
        "price": price,
        "quantity": quantity,
        "status": status,
        "order_id": order_id,
        "strategy": strategy,
        "reason": reason,
        **extra,
    }
    logger.info(f"{action} {symbol} qty={quantity} price={price} status={status}", extra={"fields": fields})
