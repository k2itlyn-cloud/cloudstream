"""Runtime configuration, read from environment variables (see .env.example)."""

import os
from pathlib import Path

DEFAULT_WATCHLIST = [
    "SPY", "QQQ", "DIA", "IWM", "^VIX",
    "BTC-USD", "ETH-USD", "DX-Y.NYB", "GC=F", "CL=F",
]


def _load_dotenv():
    """Load a .env file from the current directory if python-dotenv isn't installed."""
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

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "").strip()
MODEL = os.environ.get("CLOUDSTREAM_MODEL", "claude-opus-5").strip()
EFFORT = os.environ.get("CLOUDSTREAM_EFFORT", "medium").strip()
DATA_DIR = Path(os.environ.get("CLOUDSTREAM_DATA_DIR", "./data")).expanduser()

_watchlist_env = os.environ.get("CLOUDSTREAM_WATCHLIST", "").strip()
WATCHLIST = [t.strip() for t in _watchlist_env.split(",") if t.strip()] or DEFAULT_WATCHLIST

JOURNAL_PATH = DATA_DIR / "journal.json"
PAPER_ORDERS_PATH = DATA_DIR / "paper_orders.json"


def has_llm() -> bool:
    return bool(ANTHROPIC_API_KEY)


def ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
