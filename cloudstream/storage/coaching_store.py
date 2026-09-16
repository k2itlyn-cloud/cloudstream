"""Local JSON-backed storage for the Coaching Log.

One record per graded Decision Journal entry - the next-morning self-review
grading whether the thesis played out, how the stop behaved, and what the
lesson is.
"""

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .. import config

VALID_GRADES = ("good", "mistake", "neutral")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _path(path: Path | None = None) -> Path:
    return path or config.DATA_DIR / "coaching_log.json"


def load(path: Path | None = None) -> list[dict]:
    p = _path(path)
    if not p.exists():
        return []
    with p.open() as f:
        return json.load(f)


def save(records: list[dict], path: Path | None = None) -> None:
    p = _path(path)
    config.ensure_data_dir()
    with p.open("w") as f:
        json.dump(records, f, indent=2, sort_keys=True)


def add_review(
    journal_id: str,
    ticker: str,
    grade: str,
    thesis_played_out: bool | None = None,
    stop_behavior: str = "",
    lesson: str = "",
    notes: str = "",
    path: Path | None = None,
) -> dict:
    if grade not in VALID_GRADES:
        raise ValueError(f"grade must be one of {VALID_GRADES}")

    record = {
        "id": uuid.uuid4().hex[:12],
        "created_at": _now_iso(),
        "journal_id": journal_id,
        "ticker": ticker.upper(),
        "grade": grade,
        "thesis_played_out": thesis_played_out,
        "stop_behavior": stop_behavior,
        "lesson": lesson,
        "notes": notes,
        "promoted": False,
    }
    records = load(path)
    records.append(record)
    save(records, path)
    return record


def list_reviews(since: datetime | None = None, path: Path | None = None) -> list[dict]:
    records = load(path)
    if since is not None:
        records = [r for r in records if datetime.fromisoformat(r["created_at"]) >= since]
    return records


def mark_promoted(review_id: str, path: Path | None = None) -> dict:
    records = load(path)
    for r in records:
        if r["id"] == review_id:
            r["promoted"] = True
            save(records, path)
            return r
    raise KeyError(f"no coaching review with id {review_id}")
