"""Coaching Log: the next-morning self-review that closes the loop.

Reads yesterday's Decision Journal entries and today's real prices, computes
the objective facts (did price breach the stop, did it reach target,
current PnL), and logs a graded review per entry. Judgment calls - did the
thesis actually play out, what the lesson is - belong to whoever runs the
review (a coaching-review session reading the journal's thesis/research/
red_team notes); this module supplies the facts and the storage, not the
verdict.
"""

from datetime import datetime, timezone
from pathlib import Path

from ..data import market_data
from ..storage import coaching_store, journal_store

# cloudstream/modules/coaching.py -> cloudstream/modules -> cloudstream (pkg) -> repo root
PLAYBOOK_PATH = Path(__file__).resolve().parents[2] / "PLAYBOOK.md"
_START_MARKER = "<!-- cloudstream:banked-lessons:start -->"
_END_MARKER = "<!-- cloudstream:banked-lessons:end -->"


def compute_facts(entry: dict) -> dict:
    """Objective, computable facts about a journal entry from a fresh price
    snapshot. Only covers the CURRENT price relative to stop/target - it
    can't tell you whether the stop was breached and already exited
    intraday. Use the broker's own fill/exit price for a closed trade
    (entry["exit_price"]) as the source of truth there."""
    if entry.get("decision") == "rejected":
        return {}

    if entry.get("status") == "closed" and entry.get("pnl") is not None:
        return {"realized_pnl": entry["pnl"], "exit_price": entry.get("exit_price")}

    snap = market_data.fetch_snapshot(entry["ticker"])
    if snap.error or snap.price is None:
        return {"price_error": snap.error}

    price = snap.price
    direction = entry.get("direction")
    facts: dict = {"current_price": price}

    if entry.get("stop") is not None and direction:
        facts["stop_breached"] = (
            price <= entry["stop"] if direction == "long" else price >= entry["stop"]
        )
    if entry.get("target") is not None and direction:
        facts["target_reached"] = (
            price >= entry["target"] if direction == "long" else price <= entry["target"]
        )
    if entry.get("entry") is not None and entry.get("size") and direction:
        sign = 1 if direction == "long" else -1
        facts["unrealized_pnl"] = round(sign * (price - entry["entry"]) * entry["size"], 2)

    return facts


def unreviewed_entries(since: datetime | None = None) -> list[dict]:
    """Journal entries (fills and rejections alike) that don't have a
    coaching review yet."""
    reviewed_ids = {r["journal_id"] for r in coaching_store.list_reviews()}
    entries = journal_store.list_entries(since=since) if since else journal_store.load()
    return [e for e in entries if e["id"] not in reviewed_ids]


def prepare_review(since: datetime | None = None) -> list[dict]:
    """What a coaching-review session needs: each unreviewed entry alongside
    the objective facts a fresh price snapshot can supply."""
    return [
        {"entry": e, "facts": compute_facts(e)}
        for e in unreviewed_entries(since)
    ]


def log_review(
    journal_id: str,
    grade: str,
    thesis_played_out: bool | None = None,
    stop_behavior: str = "",
    lesson: str = "",
    notes: str = "",
) -> dict:
    entry = journal_store.get(journal_id)
    if entry is None:
        raise KeyError(f"no journal entry with id {journal_id}")
    return coaching_store.add_review(
        journal_id=journal_id,
        ticker=entry["ticker"],
        grade=grade,
        thesis_played_out=thesis_played_out,
        stop_behavior=stop_behavior,
        lesson=lesson,
        notes=notes,
    )


def promote_lesson(
    lesson: str,
    review_id: str | None = None,
    playbook_path: Path | None = None,
) -> None:
    """Append a durable lesson into PLAYBOOK.md's banked-lessons section so
    it's read before every future idea, not just remembered by whichever
    session found it."""
    path = playbook_path or PLAYBOOK_PATH
    text = path.read_text()
    if _START_MARKER not in text or _END_MARKER not in text:
        raise ValueError(f"{path} is missing the banked-lessons markers")

    date_str = datetime.now(timezone.utc).date().isoformat()
    bullet = f"- **{date_str}:** {lesson}"
    if review_id:
        bullet += f" _(coaching review {review_id})_"

    before, rest = text.split(_START_MARKER, 1)
    middle, after = rest.split(_END_MARKER, 1)
    existing = [
        line for line in middle.strip().splitlines()
        if line.strip() and not line.strip().startswith("_(none yet")
    ]
    existing.append(bullet)

    new_text = f"{before}{_START_MARKER}\n" + "\n".join(existing) + f"\n{_END_MARKER}{after}"
    path.write_text(new_text)

    if review_id:
        coaching_store.mark_promoted(review_id)
