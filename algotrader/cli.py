"""Command-line entry point. Run as `python -m algotrader <command>`."""

import argparse
import json
import sys

from . import config, logging_setup, state
from .backtest import run_backtest
from .broker.alpaca import AlpacaBroker
from .broker.paper import PaperBroker
from .data_feed.alpaca_feed import AlpacaDataFeed
from .data_feed.replay_feed import load_bars
from .engine import TradingEngine
from .risk import RiskConfig, RiskManager
from .strategy.registry import create_strategy


def _risk_manager() -> RiskManager:
    return RiskManager(
        RiskConfig(
            risk_per_trade_pct=config.RISK_PER_TRADE_PCT,
            max_position_pct=config.MAX_POSITION_PCT,
            stop_loss_pct=config.STOP_LOSS_PCT,
            take_profit_pct=config.TAKE_PROFIT_PCT,
            max_daily_loss_pct=config.MAX_DAILY_LOSS_PCT,
            max_open_positions=config.MAX_OPEN_POSITIONS,
            max_orders_per_minute=config.MAX_ORDERS_PER_MINUTE,
            max_orders_per_day=config.MAX_ORDERS_PER_DAY,
        )
    )


def _build_engine() -> TradingEngine:
    config.ensure_dirs()
    logging_setup.configure()

    if config.DRY_RUN:
        broker = PaperBroker()
    elif config.has_alpaca_creds():
        broker = AlpacaBroker(config.ALPACA_API_KEY, config.ALPACA_SECRET_KEY, config.ALPACA_BASE_URL)
    else:
        raise SystemExit(
            "ALGOTRADER_DRY_RUN=false requires ALGOTRADER_ALPACA_API_KEY and "
            "ALGOTRADER_ALPACA_SECRET_KEY to be set - refusing to start with no broker to execute against."
        )

    if config.has_alpaca_creds():
        data_feed = AlpacaDataFeed(
            config.ALPACA_API_KEY, config.ALPACA_SECRET_KEY, config.ALPACA_DATA_URL, feed=config.ALPACA_DATA_FEED
        )
    else:
        raise SystemExit(
            "ALGOTRADER_ALPACA_API_KEY/ALGOTRADER_ALPACA_SECRET_KEY are required even in paper "
            "mode - market data comes from Alpaca's data API regardless of which broker executes orders."
        )

    strategy = create_strategy()
    return TradingEngine(
        symbols=config.SYMBOLS,
        strategy=strategy,
        risk_manager=_risk_manager(),
        broker=broker,
        data_feed=data_feed,
    )


def _print_banner() -> None:
    live = not config.DRY_RUN and config.is_live_endpoint()
    print("=" * 72)
    print(f" algotrader - {'LIVE TRADING' if live else 'PAPER / DRY-RUN'} mode")
    print(f" symbols:   {', '.join(config.SYMBOLS)}")
    print(f" strategy:  {config.STRATEGY_NAME} (fast={config.FAST_PERIOD}, slow={config.SLOW_PERIOD})")
    print(f" risk:      {config.RISK_PER_TRADE_PCT}%/trade, stop {config.STOP_LOSS_PCT}%, "
          f"target {config.TAKE_PROFIT_PCT}%, max daily loss {config.MAX_DAILY_LOSS_PCT}%")
    print(f" broker:    {config.ALPACA_BASE_URL}")
    print(f" data dir:  {config.DATA_DIR}")
    print("=" * 72)
    if live:
        print("*** LIVE TRADING IS ACTIVE - REAL ORDERS WILL BE PLACED AUTOMATICALLY ***")


def cmd_run(_args: argparse.Namespace) -> int:
    _print_banner()
    engine = _build_engine()
    engine.run()
    return 0


def cmd_backtest(args: argparse.Namespace) -> int:
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    strategy = create_strategy(args.strategy)
    risk_manager = _risk_manager()

    bars_by_symbol = {}
    for s in symbols:
        try:
            bars_by_symbol[s] = load_bars(s, period=args.period, interval=args.interval)
        except Exception as exc:  # network errors, bad symbol, etc. - skip, don't abort the whole run
            print(f"warning: failed to load data for {s}: {exc}", file=sys.stderr)
            bars_by_symbol[s] = []

    missing = [s for s, bars in bars_by_symbol.items() if not bars]
    if missing:
        print(f"warning: no data returned for {missing}", file=sys.stderr)
    if all(not bars for bars in bars_by_symbol.values()):
        print("error: no historical data available for any symbol", file=sys.stderr)
        return 1

    result = run_backtest(bars_by_symbol, strategy, risk_manager, starting_equity=args.equity)

    print(f"Symbols:        {', '.join(symbols)}")
    print(f"Strategy:       {strategy.name}")
    print(f"Starting equity: ${result.starting_equity:,.2f}")
    print(f"Ending equity:   ${result.ending_equity:,.2f}")
    print(f"Total return:    {result.total_return_pct:+.2f}%")
    print(f"Max drawdown:    {result.max_drawdown_pct:.2f}%")
    print(f"Trades:          {result.num_trades}")
    for trade in result.trades:
        print(f"  {trade.timestamp}  {trade.side:4s} {trade.symbol} x{trade.qty} @ {trade.price}  ({trade.reason})")
    return 0


def cmd_status(_args: argparse.Namespace) -> int:
    current = state.load(config.STATE_PATH)
    print(json.dumps(current.__dict__, indent=2, sort_keys=True))
    print(f"kill switch present: {config.KILL_SWITCH_PATH.exists()}")
    return 0


def cmd_stop(_args: argparse.Namespace) -> int:
    """Drop the kill-switch file a running engine checks each tick - the
    remote-friendly equivalent of sending it SIGTERM."""
    config.ensure_dirs()
    config.KILL_SWITCH_PATH.touch()
    print(f"kill switch written to {config.KILL_SWITCH_PATH} - the engine will stop within one minute")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="algotrader", description="A 1-minute-interval automated trading system.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("run", help="start the live/paper trading loop").set_defaults(func=cmd_run)

    bt = sub.add_parser("backtest", help="replay a strategy over recent historical 1-minute bars")
    bt.add_argument("--symbols", required=True, help="comma-separated tickers")
    bt.add_argument("--strategy", default=None, help="default: ALGOTRADER_STRATEGY env var")
    bt.add_argument("--period", default="5d", help="yfinance period, e.g. 5d (max for 1m bars)")
    bt.add_argument("--interval", default="1m")
    bt.add_argument("--equity", type=float, default=100_000.0)
    bt.set_defaults(func=cmd_backtest)

    sub.add_parser("status", help="print the persisted engine state").set_defaults(func=cmd_status)
    sub.add_parser("stop", help="signal a running engine to stop gracefully").set_defaults(func=cmd_stop)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
