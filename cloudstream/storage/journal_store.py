"""Local JSON-backed storage for the decision journal.

One flat file (config.JOURNAL_PATH) holding a list of trade entries. Simple
on purpose - this is a single-user CLI tool, not a service.
"""

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .. import config


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load(path: Path | None = None) -> list[dict]:
    path = path or config.JOURNAL_PATH
    if not path.exists():
        return []
    with path.open() as f:
        return json.load(f)


def save(entries: list[dict], path: Path | None = None) -> None:
    path = path or config.JOURNAL_PATH
    config.ensure_data_dir()
    with path.open("w") as f:
        json.dump(entries, f, indent=2, sort_keys=True)


def add(
    ticker: str,
    direction: str,
    entry: float,
    stop: float,
    target: float | None = None,
    size: float = 0,
    rationale: str = "",
    tags: list[str] | None = None,
    source: str = "manual",
    path: Path | None = None,
) -> dict:
    if direction not in ("long", "short"):
        raise ValueError("direction must be 'long' or 'short'")

    record = {
        "id": uuid.uuid4().hex[:12],
        "created_at": _now_iso(),
        "ticker": ticker.upper(),
        "direction": direction,
        "entry": entry,
        "stop": stop,
        "target": target,
        "size": size,
        "rationale": rationale,
        "tags": tags or [],
        "status": "open",
        "exit_price": None,
        "closed_at": None,
        "pnl": None,
        "notes": "",
        "source": source,
    }
    entries = load(path)
    entries.append(record)
    save(entries, path)
    return record


def get(entry_id: str, path: Path | None = None) -> dict | None:
    for e in load(path):
        if e["id"] == entry_id:
            return e
    return None


def list_entries(
    status: str | None = None,
    since: datetime | None = None,
    path: Path | None = None,
) -> list[dict]:
    entries = load(path)
    if status is not None:
        entries = [e for e in entries if e["status"] == status]
    if since is not None:
        entries = [
            e for e in entries
            if datetime.fromisoformat(e["created_at"]) >= since
        ]
    return entries


def close(
    entry_id: str,
    exit_price: float,
    notes: str = "",
    path: Path | None = None,
) -> dict:
    entries = load(path)
    for e in entries:
        if e["id"] == entry_id:
            if e["status"] == "closed":
                raise ValueError(f"entry {entry_id} is already closed")
            sign = 1 if e["direction"] == "long" else -1
            e["exit_price"] = exit_price
            e["pnl"] = round(sign * (exit_price - e["entry"]) * e["size"], 2)
            e["status"] = "closed"
            e["closed_at"] = _now_iso()
            if notes:
                e["notes"] = notes
            save(entries, path)
            return e
    raise KeyError(f"no journal entry with id {entry_id}")
