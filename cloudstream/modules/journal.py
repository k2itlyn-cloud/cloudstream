"""Decision Journal Auditor: log trades, then find patterns after N days."""

import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from .. import llm, prompts
from ..storage import journal_store

NO_LLM_NOTE = (
    "[cloudstream] No ANTHROPIC_API_KEY set - showing computed stats only. "
    "Set ANTHROPIC_API_KEY (see .env.example) to get a written pattern audit."
)


def log_trade(**kwargs) -> dict:
    return journal_store.add(**kwargs)


def log_decision(**kwargs) -> dict:
    """One entry per trade AND per rejection - see journal_store.log_decision."""
    return journal_store.log_decision(**kwargs)


def close_trade(entry_id: str, exit_price: float, notes: str = "") -> dict:
    return journal_store.close(entry_id, exit_price, notes)


def compute_stats(days: int = 30) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    entries = journal_store.list_entries(since=since)
    closed = [e for e in entries if e["status"] == "closed"]
    open_positions = [e for e in entries if e["status"] == "open"]

    if not closed:
        return {
            "period_days": days,
            "closed_trades": 0,
            "open_positions": len(open_positions),
        }

    wins = [e for e in closed if e["pnl"] and e["pnl"] > 0]
    losses = [e for e in closed if e["pnl"] and e["pnl"] <= 0]

    r_multiples = []
    for e in closed:
        per_unit_risk = abs(e["entry"] - e["stop"])
        if per_unit_risk and e["size"]:
            r_multiples.append(e["pnl"] / (per_unit_risk * e["size"]))

    by_ticker = defaultdict(lambda: {"count": 0, "wins": 0, "pnl": 0.0})
    by_tag = defaultdict(lambda: {"count": 0, "wins": 0, "pnl": 0.0})
    for e in closed:
        bucket = by_ticker[e["ticker"]]
        bucket["count"] += 1
        bucket["pnl"] += e["pnl"] or 0
        if e["pnl"] and e["pnl"] > 0:
            bucket["wins"] += 1
        for tag in e.get("tags") or []:
            tb = by_tag[tag]
            tb["count"] += 1
            tb["pnl"] += e["pnl"] or 0
            if e["pnl"] and e["pnl"] > 0:
                tb["wins"] += 1

    current_streak = 0
    streak_type = None
    for e in sorted(closed, key=lambda x: x["closed_at"], reverse=True):
        is_win = e["pnl"] and e["pnl"] > 0
        kind = "win" if is_win else "loss"
        if streak_type is None:
            streak_type = kind
            current_streak = 1
        elif kind == streak_type:
            current_streak += 1
        else:
            break

    return {
        "period_days": days,
        "closed_trades": len(closed),
        "open_positions": len(open_positions),
        "win_rate_pct": round(len(wins) / len(closed) * 100, 1),
        "avg_win": round(sum(e["pnl"] for e in wins) / len(wins), 2) if wins else 0,
        "avg_loss": round(sum(e["pnl"] for e in losses) / len(losses), 2) if losses else 0,
        "total_pnl": round(sum(e["pnl"] for e in closed), 2),
        "avg_r_multiple": round(sum(r_multiples) / len(r_multiples), 2) if r_multiples else None,
        "best_trade": max(closed, key=lambda e: e["pnl"] or 0)["id"],
        "worst_trade": min(closed, key=lambda e: e["pnl"] or 0)["id"],
        "current_streak": f"{current_streak} {streak_type}(s)" if streak_type else None,
        "by_ticker": dict(by_ticker),
        "by_tag": dict(by_tag),
    }


def format_stats(stats: dict) -> str:
    if stats["closed_trades"] == 0:
        return (
            f"No closed trades in the last {stats['period_days']} days "
            f"({stats['open_positions']} still open)."
        )
    lines = [
        f"Period: last {stats['period_days']} days",
        f"Closed trades: {stats['closed_trades']}  |  Open positions: {stats['open_positions']}",
        f"Win rate: {stats['win_rate_pct']}%",
        f"Avg win: ${stats['avg_win']}  |  Avg loss: ${stats['avg_loss']}",
        f"Total PnL: ${stats['total_pnl']}",
        f"Avg R multiple: {stats['avg_r_multiple']}",
        f"Current streak: {stats['current_streak']}",
        "By ticker: " + json.dumps(stats["by_ticker"]),
        "By tag: " + json.dumps(stats["by_tag"]),
    ]
    return "\n".join(lines)


def audit(days: int = 30, use_llm: bool = True) -> str:
    stats = compute_stats(days)
    stats_text = format_stats(stats)

    if stats["closed_trades"] == 0 or not use_llm:
        return stats_text

    since = datetime.now(timezone.utc) - timedelta(days=days)
    entries = journal_store.list_entries(since=since)
    user_content = (
        f"STATS SUMMARY:\n{stats_text}\n\n"
        f"RAW JOURNAL ENTRIES (JSON):\n{json.dumps(entries, indent=2)}"
    )

    narrative = llm.run(prompts.load("journal_auditor"), user_content)
    if narrative is None:
        return f"{NO_LLM_NOTE}\n\n{stats_text}"
    return narrative
