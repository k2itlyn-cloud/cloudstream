"""Auto-Execution Brain: turns a trade plan into a step-by-step checklist,
and (only in paper/dry-run mode) simulates running it.

There is no code path here that calls a live broker's order-placement API -
`simulate_execution` writes a local paper-order record and a journal entry,
nothing more. This is deliberate: automating discipline and automating real
money movement are different levels of risk, and this module only does the
first one.
"""

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .. import config
from ..storage import journal_store


@dataclass
class TradePlan:
    ticker: str
    direction: str  # "long" | "short"
    entry: float
    stop: float
    target: float | None = None
    size: float = 0
    rationale: str = ""


def build_checklist(plan: TradePlan) -> str:
    ticker = plan.ticker.upper()
    lines = [
        f"Execution checklist - {ticker} {plan.direction.upper()}",
        "",
        "Pre-trade:",
        f"  [ ] Confirm {ticker} is still trading near {plan.entry} and the "
        f"thesis still holds: {plan.rationale or '(no rationale recorded)'}",
        f"  [ ] Check the economic/earnings calendar for {ticker} before entry",
        f"  [ ] Confirm {plan.size} shares against `cloudstream risk` and your "
        f"account's risk limits",
        f"  [ ] Set a price alert at entry {plan.entry}",
        "",
        "Entry:",
        f"  [ ] Place {plan.direction} order at {plan.entry} for {plan.size} shares "
        f"(SIMULATED in paper mode - no live order is ever sent by this tool)",
        f"  [ ] Set a stop-loss alert/order at {plan.stop}",
    ]
    if plan.target is not None:
        lines.append(f"  [ ] Set a take-profit alert/order at {plan.target}")
    lines += [
        "",
        "Post-trade:",
        "  [ ] Log the trade in the journal (`cloudstream journal add ...`, or "
        "automatic with `checklist --execute`)",
        "  [ ] Schedule a review checkpoint for this position",
        "  [ ] Do not move the stop further away from entry once it's set",
    ]
    return "\n".join(lines)


def _load_paper_orders() -> list[dict]:
    if not config.PAPER_ORDERS_PATH.exists():
        return []
    with config.PAPER_ORDERS_PATH.open() as f:
        return json.load(f)


def _save_paper_orders(orders: list[dict]) -> None:
    config.ensure_data_dir()
    with config.PAPER_ORDERS_PATH.open("w") as f:
        json.dump(orders, f, indent=2, sort_keys=True)


def simulate_execution(plan: TradePlan) -> dict:
    """Records a SIMULATED fill at the plan's entry price and logs it to the
    journal. Never places a real order."""
    order = {
        "id": uuid.uuid4().hex[:12],
        "created_at": datetime.now(timezone.utc).isoformat(),
        "ticker": plan.ticker.upper(),
        "direction": plan.direction,
        "entry": plan.entry,
        "stop": plan.stop,
        "target": plan.target,
        "size": plan.size,
        "status": "SIMULATED_FILLED",
    }
    orders = _load_paper_orders()
    orders.append(order)
    _save_paper_orders(orders)

    journal_entry = journal_store.add(
        ticker=plan.ticker,
        direction=plan.direction,
        entry=plan.entry,
        stop=plan.stop,
        target=plan.target,
        size=plan.size,
        rationale=plan.rationale,
        source="checklist",
    )
    return {"paper_order": order, "journal_entry": journal_entry}
