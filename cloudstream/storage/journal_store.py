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


def _base_record(
    *,
    ticker: str,
    direction: str | None,
    decision: str,
    entry: float | None,
    stop: float | None,
    target: float | None,
    size: float,
    rationale: str,
    thesis: str,
    research_notes: str,
    red_team_notes: str,
    decision_reasoning: str,
    review_date: str | None,
    overrides_id: str | None,
    tags: list[str] | None,
    status: str,
    source: str,
) -> dict:
    return {
        "id": uuid.uuid4().hex[:12],
        "created_at": _now_iso(),
        "ticker": ticker.upper(),
        "direction": direction,
        "decision": decision,
        "entry": entry,
        "stop": stop,
        "target": target,
        "size": size,
        "rationale": rationale,
        "thesis": thesis,
        "research_notes": research_notes,
        "red_team_notes": red_team_notes,
        "decision_reasoning": decision_reasoning,
        "review_date": review_date,
        "overrides_id": overrides_id,
        "tags": tags or [],
        "status": status,
        "exit_price": None,
        "closed_at": None,
        "pnl": None,
        "notes": "",
        "source": source,
    }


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
    """Log an already-decided trade. Thin convenience wrapper over
    log_decision(decision="approved", ...) for simple manual logging and the
    Auto-Execution Brain's paper fills."""
    if direction not in ("long", "short"):
        raise ValueError("direction must be 'long' or 'short'")

    record = _base_record(
        ticker=ticker, direction=direction, decision="approved",
        entry=entry, stop=stop, target=target, size=size,
        rationale=rationale, thesis=rationale, research_notes="", red_team_notes="",
        decision_reasoning="", review_date=None, overrides_id=None,
        tags=tags, status="open", source=source,
    )
    entries = load(path)
    entries.append(record)
    save(entries, path)
    return record


def log_decision(
    ticker: str,
    decision: str,
    direction: str | None = None,
    entry: float | None = None,
    stop: float | None = None,
    target: float | None = None,
    size: float = 0,
    thesis: str = "",
    research_notes: str = "",
    red_team_notes: str = "",
    decision_reasoning: str = "",
    review_date: str | None = None,
    tags: list[str] | None = None,
    overrides_id: str | None = None,
    source: str = "manual",
    path: Path | None = None,
) -> dict:
    """The full Decision Journal entry: one per trade AND one per rejection.

    decision is "approved" (trade taken as planned), "rejected" (no position
    taken - a blocked idea is as much a journal entry as a fill), or
    "overridden" (a prior decision, referenced by overrides_id, was reversed
    and this entry is what actually happened instead). Approved and
    overridden decisions that result in a position require direction/entry/
    stop like any open trade; a rejection can record what was proposed
    without requiring it.
    """
    if decision not in ("approved", "rejected", "overridden"):
        raise ValueError("decision must be 'approved', 'rejected', or 'overridden'")

    if decision in ("approved", "overridden"):
        if direction not in ("long", "short"):
            raise ValueError(f"direction must be 'long' or 'short' for a {decision!r} decision")
        if entry is None or stop is None:
            raise ValueError(f"entry and stop are required for a {decision!r} decision")
        status = "open"
    else:
        if direction is not None and direction not in ("long", "short"):
            raise ValueError("direction must be 'long' or 'short' when given")
        status = "rejected"

    record = _base_record(
        ticker=ticker, direction=direction, decision=decision,
        entry=entry, stop=stop, target=target, size=size,
        rationale=thesis, thesis=thesis, research_notes=research_notes,
        red_team_notes=red_team_notes, decision_reasoning=decision_reasoning,
        review_date=review_date, overrides_id=overrides_id, tags=tags,
        status=status, source=source,
    )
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
