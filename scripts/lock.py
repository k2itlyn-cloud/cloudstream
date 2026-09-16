#!/usr/bin/env python3
"""Single-instance lock: an atomic lockfile with a stale-timeout.

Standalone, stdlib-only, so it works from a bare `python3` invocation in a
cron/Task Scheduler wrapper - no venv or package install required. Guards
against a duplicate scheduled fire or a manual session trading over an
already-running one.

Usage (from a shell wrapper around a scheduled session):

    if ! python3 scripts/lock.py acquire trading_loop; then
        echo "another instance is running - skipping this fire"
        exit 1
    fi
    trap 'python3 scripts/lock.py release trading_loop' EXIT
    # ... run the actual session ...
"""

import json
import os
import sys
import time
from pathlib import Path

DEFAULT_STALE_TIMEOUT_SECONDS = 30 * 60  # longer than any single session should ever run
LOCK_DIR = Path(os.environ.get("CLOUDSTREAM_LOCK_DIR", "./data"))


def _lock_path(name: str) -> Path:
    return LOCK_DIR / f"{name}.lock"


def acquire(name: str, stale_timeout: int = DEFAULT_STALE_TIMEOUT_SECONDS, max_attempts: int = 3) -> bool:
    """True if the lock was acquired. False means another (non-stale)
    instance already holds it."""
    path = _lock_path(name)
    payload = json.dumps({"pid": os.getpid(), "acquired_at": time.time()}).encode()

    for _ in range(max_attempts):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd, "wb") as f:
                f.write(payload)
            return True
        except FileExistsError:
            pass

        try:
            age = time.time() - path.stat().st_mtime
        except FileNotFoundError:
            continue  # lock vanished between our open() and stat() - retry

        if age <= stale_timeout:
            return False

        # Stale - clear it and retry. There's a small race here (two
        # processes could both see it as stale at once); keep the timeout
        # comfortably longer than a normal run so this stays rare.
        path.unlink(missing_ok=True)

    return False


def release(name: str) -> None:
    _lock_path(name).unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2:
        print("usage: lock.py <acquire|release> <name> [stale_timeout_seconds]", file=sys.stderr)
        return 2

    action, name = argv[0], argv[1]
    if action == "acquire":
        timeout = int(argv[2]) if len(argv) > 2 else DEFAULT_STALE_TIMEOUT_SECONDS
        return 0 if acquire(name, timeout) else 1
    if action == "release":
        release(name)
        return 0

    print(f"unknown action '{action}' - expected 'acquire' or 'release'", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
