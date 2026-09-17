"""Engine state persistence: atomic writes so a crash mid-save never leaves
a corrupt state file, same pattern as scripts/lock.py's lockfile handling.

Persisting {date, day_start_equity, order counters, halt status} lets the
engine survive a restart mid-session without forgetting the day's loss
budget or order caps and without re-arming a halt that was already tripped.
"""

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path


@dataclass
class EngineState:
    trading_date: str = field(default_factory=lambda: date.today().isoformat())
    day_start_equity: float = 0.0
    orders_today: int = 0
    orders_this_minute: int = 0
    last_minute_bucket: str = ""
    halted: bool = False
    halt_reason: str | None = None
    consecutive_errors: int = 0

    def roll_to_new_day_if_needed(self, current_equity: float) -> bool:
        today = date.today().isoformat()
        if self.trading_date == today:
            return False
        self.trading_date = today
        self.day_start_equity = current_equity
        self.orders_today = 0
        self.orders_this_minute = 0
        self.last_minute_bucket = ""
        self.halted = False
        self.halt_reason = None
        self.consecutive_errors = 0
        return True

    def note_order(self, minute_bucket: str) -> None:
        if minute_bucket != self.last_minute_bucket:
            self.last_minute_bucket = minute_bucket
            self.orders_this_minute = 0
        self.orders_this_minute += 1
        self.orders_today += 1

    def halt(self, reason: str) -> None:
        self.halted = True
        self.halt_reason = reason

    def record_error(self, max_consecutive: int) -> bool:
        """Returns True if this error just tripped the fail-safe halt."""
        self.consecutive_errors += 1
        if self.consecutive_errors >= max_consecutive and not self.halted:
            self.halt(f"{self.consecutive_errors} consecutive errors - see system.log")
            return True
        return False

    def record_success(self) -> None:
        self.consecutive_errors = 0


def load(path: Path) -> EngineState:
    if not path.exists():
        return EngineState()
    with path.open() as f:
        data = json.load(f)
    return EngineState(**data)


def save(state: EngineState, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=path.parent, prefix=".state-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(asdict(state), f, indent=2, sort_keys=True)
        os.replace(tmp_path, path)
    except BaseException:
        Path(tmp_path).unlink(missing_ok=True)
        raise
