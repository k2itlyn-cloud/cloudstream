"""Command-line entry point. Run as `python -m cloudstream <command>`."""

import argparse
import sys

from . import charter, config
from .modules import coaching, context_engine, execution_brain, journal, risk_manager, setup_generator
from .storage import journal_store


def _split_tickers(value: str | None) -> list[str] | None:
    if not value:
        return None
    return [t.strip() for t in value.split(",") if t.strip()]


def _split_tags(value: str | None) -> list[str]:
    if not value:
        return []
    return [t.strip() for t in value.split(",") if t.strip()]


def _print_journal_entry(e: dict) -> None:
    target = f" -> {e['target']}" if e["target"] is not None else ""
    status = e["status"]
    if status == "closed":
        status += f" (pnl {e['pnl']:+})"
    print(
        f"[{e['id']}] {e['ticker']} {e['direction']} "
        f"{e['entry']}->{e['stop']}{target} x{e['size']}  {status}"
    )
    if e.get("rationale"):
        print(f"    {e['rationale']}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cloudstream", description="A personal trading assistant CLI.")
    sub = parser.add_subparsers(dest="command", required=True)

    context_p = sub.add_parser("context", help="Market Context Engine: daily macro + technical summary")
    context_p.add_argument("--tickers", help="comma-separated tickers (default: configured watchlist)")
    context_p.add_argument("--no-llm", action="store_true", help="print raw data digest only")

    setups_p = sub.add_parser("setups", help="Trade Setup Generator: 3 A+ setups from live data")
    setups_p.add_argument("--tickers", help="comma-separated tickers (default: configured watchlist)")
    setups_p.add_argument("--no-llm", action="store_true", help="print raw data digest only")

    risk_p = sub.add_parser("risk", help="Risk Manager: position sizing and portfolio exposure")
    risk_sub = risk_p.add_subparsers(dest="risk_command", required=True)

    pos_p = risk_sub.add_parser("position", help="size a single trade")
    pos_p.add_argument("--account", type=float, required=True)
    pos_p.add_argument("--risk-pct", type=float, required=True, help="% of account to risk on this trade")
    pos_p.add_argument("--entry", type=float, required=True)
    pos_p.add_argument("--stop", type=float, required=True)
    pos_p.add_argument("--target", type=float)

    portfolio_p = risk_sub.add_parser(
        "portfolio", help="check aggregate exposure across open journal positions"
    )
    portfolio_p.add_argument("--account", type=float, required=True)

    journal_p = sub.add_parser("journal", help="Decision Journal: log and audit trades")
    journal_sub = journal_p.add_subparsers(dest="journal_command", required=True)

    add_p = journal_sub.add_parser("add", help="log a trade")
    add_p.add_argument("--ticker", required=True)
    add_p.add_argument("--direction", choices=["long", "short"], required=True)
    add_p.add_argument("--entry", type=float, required=True)
    add_p.add_argument("--stop", type=float, required=True)
    add_p.add_argument("--target", type=float)
    add_p.add_argument("--size", type=float, default=0)
    add_p.add_argument("--rationale", default="")
    add_p.add_argument("--tags", help="comma-separated tags")

    list_p = journal_sub.add_parser("list", help="list journal entries")
    list_p.add_argument("--status", choices=["open", "closed"])

    close_p = journal_sub.add_parser("close", help="close an open entry")
    close_p.add_argument("id")
    close_p.add_argument("--exit", type=float, required=True, dest="exit_price")
    close_p.add_argument("--notes", default="")

    audit_p = journal_sub.add_parser("audit", help="analyze patterns over the last N days")
    audit_p.add_argument("--days", type=int, default=30)
    audit_p.add_argument("--no-llm", action="store_true", help="print computed stats only")

    decision_p = journal_sub.add_parser(
        "decision", help="log a full Charter decision: one entry per trade AND per rejection"
    )
    decision_p.add_argument("--ticker", required=True)
    decision_p.add_argument("--decision", choices=["approved", "rejected", "overridden"], required=True)
    decision_p.add_argument("--direction", choices=["long", "short"])
    decision_p.add_argument("--entry", type=float)
    decision_p.add_argument("--stop", type=float)
    decision_p.add_argument("--target", type=float)
    decision_p.add_argument("--size", type=float, default=0)
    decision_p.add_argument("--thesis", default="", help="the trade idea itself")
    decision_p.add_argument("--research-notes", default="", help="what research/data supported it")
    decision_p.add_argument("--red-team-notes", default="", help="the adversarial pass, verbatim")
    decision_p.add_argument("--decision-reasoning", default="", help="why this call, given the above")
    decision_p.add_argument("--review-date", help="ISO date to revisit this decision")
    decision_p.add_argument("--tags")
    decision_p.add_argument("--overrides-id", help="id of a prior decision this one reverses")

    charter_p = sub.add_parser("charter", help="Charter: check a proposed order against the hard rules")
    charter_sub = charter_p.add_subparsers(dest="charter_command", required=True)

    check_p = charter_sub.add_parser("check", help="run every Charter gate on a proposed order")
    check_p.add_argument("--side", choices=["buy", "sell"], required=True)
    check_p.add_argument("--asset-type", default="equity", help="'equity' or 'etf' pass; anything else is blocked")
    check_p.add_argument("--margin", action="store_true", help="this order would use margin")
    check_p.add_argument("--swing", action="store_true", help="a swing position (requires a stop), not core")
    check_p.add_argument("--stop", type=float)
    check_p.add_argument("--position-value", type=float, required=True)
    check_p.add_argument("--account", type=float, required=True)
    check_p.add_argument("--todays-buys", type=int, default=0)
    check_p.add_argument("--todays-sells", type=int, default=0)
    check_p.add_argument("--drawdown-pct", type=float, default=0.0, help="account drawdown from peak, e.g. 4.5")
    check_p.add_argument("--market-pct-change", type=float, default=0.0, help="broad market intraday %% change")
    check_p.add_argument("--vix", type=float)

    coaching_p = sub.add_parser("coaching", help="Coaching Log: next-morning grading + playbook promotion")
    coaching_sub = coaching_p.add_subparsers(dest="coaching_command", required=True)

    coaching_sub.add_parser("pending", help="journal entries awaiting review, with live price facts")

    review_p = coaching_sub.add_parser("review", help="log a graded review for one journal entry")
    review_p.add_argument("journal_id")
    review_p.add_argument("--grade", choices=["good", "mistake", "neutral"], required=True)
    review_p.add_argument("--thesis-played-out", choices=["true", "false"])
    review_p.add_argument("--stop-behavior", default="")
    review_p.add_argument("--lesson", default="")
    review_p.add_argument("--notes", default="")

    promote_p = coaching_sub.add_parser("promote", help="promote a durable lesson into PLAYBOOK.md")
    promote_p.add_argument("lesson")
    promote_p.add_argument("--review-id")

    checklist_p = sub.add_parser(
        "checklist", help="Auto-Execution Brain: step-by-step checklist for a trade plan (paper mode only)"
    )
    checklist_p.add_argument("--ticker", required=True)
    checklist_p.add_argument("--direction", choices=["long", "short"], required=True)
    checklist_p.add_argument("--entry", type=float, required=True)
    checklist_p.add_argument("--stop", type=float, required=True)
    checklist_p.add_argument("--target", type=float)
    checklist_p.add_argument("--size", type=float, default=0)
    checklist_p.add_argument("--rationale", default="")
    checklist_p.add_argument(
        "--execute", action="store_true",
        help="simulate a paper fill and log it to the journal (never places a real order)",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "context":
        print(context_engine.generate(_split_tickers(args.tickers), use_llm=not args.no_llm))

    elif args.command == "setups":
        print(setup_generator.generate(_split_tickers(args.tickers), use_llm=not args.no_llm))

    elif args.command == "risk":
        if args.risk_command == "position":
            result = risk_manager.position_size(
                args.account, args.risk_pct, args.entry, args.stop, target=args.target
            )
            print(f"Shares: {result.shares}")
            print(f"Dollar risk: ${result.dollar_risk}")
            print(f"Position value: ${result.position_value} ({result.position_pct_of_account}% of account)")
            if result.reward_risk is not None:
                print(f"Risk:Reward: 1:{result.reward_risk}")
            for flag in result.flags:
                print(f"  ! {flag}")
        elif args.risk_command == "portfolio":
            open_positions = [
                {"ticker": e["ticker"], "entry": e["entry"], "stop": e["stop"], "size": e["size"]}
                for e in journal_store.list_entries(status="open")
            ]
            if not open_positions:
                print("No open positions in the journal.")
            else:
                result = risk_manager.portfolio_exposure(open_positions, args.account)
                print(f"Total open risk: ${result.total_open_risk} ({result.total_open_risk_pct}% of account)")
                print(
                    f"Total position value: ${result.total_position_value} "
                    f"({result.total_position_pct_of_account}% of account)"
                )
                for p in result.per_position:
                    print(f"  {p['ticker']}: ${p['position_value']} ({p['position_pct_of_account']}%)")
                for flag in result.flags:
                    print(f"  ! {flag}")

    elif args.command == "journal":
        if args.journal_command == "add":
            entry = journal.log_trade(
                ticker=args.ticker, direction=args.direction, entry=args.entry, stop=args.stop,
                target=args.target, size=args.size, rationale=args.rationale,
                tags=_split_tags(args.tags),
            )
            print(f"Logged trade {entry['id']}")
        elif args.journal_command == "list":
            entries = journal_store.list_entries(status=args.status)
            if not entries:
                print("No journal entries.")
            for e in entries:
                _print_journal_entry(e)
        elif args.journal_command == "close":
            try:
                entry = journal.close_trade(args.id, args.exit_price, args.notes)
            except (KeyError, ValueError) as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 1
            _print_journal_entry(entry)
        elif args.journal_command == "audit":
            print(journal.audit(days=args.days, use_llm=not args.no_llm))
        elif args.journal_command == "decision":
            try:
                entry = journal.log_decision(
                    ticker=args.ticker, decision=args.decision, direction=args.direction,
                    entry=args.entry, stop=args.stop, target=args.target, size=args.size,
                    thesis=args.thesis, research_notes=args.research_notes,
                    red_team_notes=args.red_team_notes, decision_reasoning=args.decision_reasoning,
                    review_date=args.review_date, tags=_split_tags(args.tags),
                    overrides_id=args.overrides_id,
                )
            except ValueError as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 1
            print(f"Logged {args.decision} decision {entry['id']} ({entry['ticker']})")

    elif args.command == "charter":
        if args.charter_command == "check":
            result = charter.check_order(
                is_buy=(args.side == "buy"), asset_type=args.asset_type, uses_margin=args.margin,
                is_swing=args.swing, stop=args.stop, position_value=args.position_value,
                account_size=args.account, todays_buys=args.todays_buys, todays_sells=args.todays_sells,
                account_drawdown_pct=args.drawdown_pct, market_pct_change=args.market_pct_change,
                vix_level=args.vix,
            )
            print("ALLOWED" if result.allowed else "BLOCKED")
            for reason in result.reasons:
                print(f"  ! {reason}")
            return 0 if result.allowed else 1

    elif args.command == "coaching":
        if args.coaching_command == "pending":
            pending = coaching.prepare_review()
            if not pending:
                print("Nothing pending review.")
            for item in pending:
                e, facts = item["entry"], item["facts"]
                print(f"[{e['id']}] {e['ticker']} {e.get('direction')} decision={e['decision']}")
                if facts:
                    print(f"    facts: {facts}")
        elif args.coaching_command == "review":
            thesis_played_out = None
            if args.thesis_played_out is not None:
                thesis_played_out = args.thesis_played_out == "true"
            try:
                review = coaching.log_review(
                    args.journal_id, grade=args.grade, thesis_played_out=thesis_played_out,
                    stop_behavior=args.stop_behavior, lesson=args.lesson, notes=args.notes,
                )
            except (KeyError, ValueError) as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 1
            print(f"Logged review {review['id']} for {review['ticker']} ({review['grade']})")
        elif args.coaching_command == "promote":
            try:
                coaching.promote_lesson(args.lesson, review_id=args.review_id)
            except (ValueError, FileNotFoundError) as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 1
            print("Promoted lesson into PLAYBOOK.md")

    elif args.command == "checklist":
        plan = execution_brain.TradePlan(
            ticker=args.ticker, direction=args.direction, entry=args.entry, stop=args.stop,
            target=args.target, size=args.size, rationale=args.rationale,
        )
        print(execution_brain.build_checklist(plan))
        if args.execute:
            result = execution_brain.simulate_execution(plan)
            print()
            print(
                f"[SIMULATED] Filled {plan.ticker} at {plan.entry} "
                f"(paper order {result['paper_order']['id']}, journal entry {result['journal_entry']['id']})"
            )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
