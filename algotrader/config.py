"""Runtime configuration for algotrader, read from environment variables.

Independent of cloudstream/config.py on purpose - this system is a separate,
standalone engine (see package docstring). Shares the same .env-loading
convention as cloudstream so both can be configured from one file.
"""

import os
from pathlib import Path


def _load_dotenv() -> None:
    env_path = Path(".env")
    if not env_path.exists():
        return
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key and key not in os.environ:
            os.environ[key] = value.strip()


_load_dotenv()


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    return float(raw) if raw else default


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    return int(raw) if raw else default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


# --- Broker credentials -----------------------------------------------------
# Alpaca uses entirely separate key pairs and base URLs for paper vs. live
# accounts - which endpoint gets hit is a function of which keys/URL are
# configured, not an approval step this code adds on top.
ALPACA_API_KEY = os.environ.get("ALGOTRADER_ALPACA_API_KEY", "").strip()
ALPACA_SECRET_KEY = os.environ.get("ALGOTRADER_ALPACA_SECRET_KEY", "").strip()
ALPACA_BASE_URL = os.environ.get(
    "ALGOTRADER_ALPACA_BASE_URL", "https://paper-api.alpaca.markets"
).strip().rstrip("/")
ALPACA_DATA_URL = os.environ.get(
    "ALGOTRADER_ALPACA_DATA_URL", "https://data.alpaca.markets"
).strip().rstrip("/")
ALPACA_DATA_FEED = os.environ.get("ALGOTRADER_ALPACA_DATA_FEED", "iex").strip()

# DRY_RUN=true (the default) runs the full engine loop - data, signals, risk,
# logging - against the local PaperBroker simulator instead of a real broker.
# Set ALGOTRADER_DRY_RUN=false *and* point ALGOTRADER_ALPACA_BASE_URL at
# https://api.alpaca.markets with live keys to place real orders. There is no
# further confirmation step once both of those are set - flipping them is the
# entire "go live" action.
DRY_RUN = _env_bool("ALGOTRADER_DRY_RUN", True)

# --- Universe / strategy -----------------------------------------------------
_symbols_env = os.environ.get("ALGOTRADER_SYMBOLS", "").strip()
DEFAULT_SYMBOLS = ["AAPL", "MSFT", "SPY"]
SYMBOLS = [s.strip().upper() for s in _symbols_env.split(",") if s.strip()] or DEFAULT_SYMBOLS

STRATEGY_NAME = os.environ.get("ALGOTRADER_STRATEGY", "ma_crossover").strip()
FAST_PERIOD = _env_int("ALGOTRADER_FAST_PERIOD", 5)
SLOW_PERIOD = _env_int("ALGOTRADER_SLOW_PERIOD", 20)

# --- Risk management ---------------------------------------------------------
RISK_PER_TRADE_PCT = _env_float("ALGOTRADER_RISK_PER_TRADE_PCT", 1.0)
MAX_POSITION_PCT = _env_float("ALGOTRADER_MAX_POSITION_PCT", 10.0)
STOP_LOSS_PCT = _env_float("ALGOTRADER_STOP_LOSS_PCT", 0.5)
TAKE_PROFIT_PCT = _env_float("ALGOTRADER_TAKE_PROFIT_PCT", 1.0)
MAX_DAILY_LOSS_PCT = _env_float("ALGOTRADER_MAX_DAILY_LOSS_PCT", 3.0)
MAX_OPEN_POSITIONS = _env_int("ALGOTRADER_MAX_OPEN_POSITIONS", 5)
MAX_ORDERS_PER_MINUTE = _env_int("ALGOTRADER_MAX_ORDERS_PER_MINUTE", 5)
MAX_ORDERS_PER_DAY = _env_int("ALGOTRADER_MAX_ORDERS_PER_DAY", 60)

# --- Engine / ops -------------------------------------------------------------
POLL_INTERVAL_SECONDS = _env_int("ALGOTRADER_POLL_INTERVAL_SECONDS", 60)
MARKET_TZ = os.environ.get("ALGOTRADER_MARKET_TZ", "America/New_York").strip()
MAX_CONSECUTIVE_ERRORS = _env_int("ALGOTRADER_MAX_CONSECUTIVE_ERRORS", 5)
ORDER_CONFIRM_ATTEMPTS = _env_int("ALGOTRADER_ORDER_CONFIRM_ATTEMPTS", 5)
ORDER_CONFIRM_DELAY_SECONDS = _env_float("ALGOTRADER_ORDER_CONFIRM_DELAY_SECONDS", 2.0)

DATA_DIR = Path(os.environ.get("ALGOTRADER_DATA_DIR", "./data/algotrader")).expanduser()
LOG_DIR = Path(os.environ.get("ALGOTRADER_LOG_DIR", str(DATA_DIR / "logs"))).expanduser()
STATE_PATH = DATA_DIR / "state.json"
KILL_SWITCH_PATH = DATA_DIR / "STOP"


def has_alpaca_creds() -> bool:
    return bool(ALPACA_API_KEY and ALPACA_SECRET_KEY)


def is_live_endpoint() -> bool:
    return "paper-api" not in ALPACA_BASE_URL


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
