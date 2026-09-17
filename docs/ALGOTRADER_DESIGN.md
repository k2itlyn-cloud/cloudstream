# algotrader: 1-Minute Automated Trading System - Design Document

## 0. Relationship to the rest of this repository

`cloudstream` (the rest of this repo) is a deliberately human-supervised
trading desk: `CHARTER.md` blocks fully-autonomous live order execution
behind two independent gates, requires a human-authored entry to change any
hard rule, and is built around deliberate swing trades with a red-team
review before entry - not high-frequency, no-approval automation.

`algotrader` is a **separate, standalone package** that does the opposite on
purpose: it evaluates a strategy every closed 1-minute bar and, once
configured with live credentials, submits orders with **no per-order human
approval step and no dependency on cloudstream's Charter gate**. This was an
explicit choice, made after being flagged that it inverts the rest of the
repo's design intent - see the session that created this document for that
exchange. Nothing here imports from or writes to `cloudstream/`,
`CHARTER.md`, `PLAYBOOK.md`, or the Decision Journal; the two systems share a
repo and a `.env` file and nothing else.

**What is NOT relaxed just because this system is autonomous:** its own
internal risk controls (position sizing, stop-loss/take-profit, a daily loss
circuit breaker, order-rate throttles) are not optional and cannot be
disabled from the CLI - they are the only thing standing between "automated"
and "reckless." What *is* different from cloudstream is that there is no
external human-in-the-loop gate on top of them.

## 1. What this system does

Every minute, for every configured symbol, in order:

1. Fetch the most recently closed 1-minute OHLCV bar.
2. Feed it into a pluggable strategy that returns one of `ENTER_LONG`,
   `EXIT_LONG`, or `HOLD`.
3. If it's an entry signal and risk checks pass: size the position, submit a
   bracket order (market entry + stop-loss + take-profit, all in one
   broker call), and confirm the fill.
4. If it's an exit signal and a position is open: close the position at
   market and confirm the fill.
5. Independently of any strategy signal, reconcile any stop-loss/take-profit
   fill that happened at the broker since the last tick.
6. Log every decision, order, fill, and error as a structured, timestamped
   record.

The default strategy is a fast/slow SMA crossover (5-period vs. 20-period),
matching the brief's example. The strategy interface is intentionally
narrow (see §3) so new strategies can be added without touching risk,
execution, or logging code.

## 2. Architecture

```
                        ┌─────────────────────┐
                        │   algotrader.cli     │  run / backtest / status / stop
                        └──────────┬───────────┘
                                   │ builds & wires
                                   ▼
   ┌───────────────────────────────────────────────────────────────┐
   │                        TradingEngine                          │
   │  (engine.py - the 1-minute loop; process_tick() is the unit   │
   │   of work, run() just calls it once a minute forever)         │
   └───┬──────────────┬───────────────┬───────────────┬────────────┘
       │              │               │               │
       ▼              ▼               ▼               ▼
 ┌───────────┐  ┌────────────┐  ┌───────────┐  ┌──────────────────┐
 │ DataFeed  │  │  Strategy   │  │RiskManager│  │      Broker      │
 │ (1m bars) │  │ (signals)   │  │ (sizing + │  │ (orders + fills) │
 │           │  │             │  │  breakers)│  │                  │
 └─────┬─────┘  └─────────────┘  └───────────┘  └────────┬─────────┘
       │                                                  │
  AlpacaDataFeed                                   AlpacaBroker (live)
  (REST polling)                                   PaperBroker (default)
                                                          │
                                                          ▼
                                                 EngineState + logging
                                          (state.py atomic JSON, logging_setup.py
                                           JSON-lines system.log + trades.log)
```

### Component interactions, one tick at a time

`TradingEngine.process_tick()`:

1. `broker.get_account()` → current equity (used for sizing and the daily
   loss breaker; a failure here is logged and only blocks *new entries* this
   tick, exits and bracket monitoring still run).
2. `state.EngineState.roll_to_new_day_if_needed(equity)` → resets order
   counters and the daily-loss baseline exactly once per calendar day.
3. For each symbol, `_process_symbol()`:
   a. Resolve any order left `pending` from a prior tick first (see §6.3) -
      a symbol with an order in flight is skipped for new signals entirely,
      so the engine can never double-submit.
   b. `data_feed.get_recent_bars(symbol, 3)` → append any bar not already in
      the symbol's rolling history (deduped by timestamp).
   c. If there's enough history, `strategy.generate_signal()`.
   d. Route the signal to `_handle_entry_signal` or `_handle_exit_signal`.
4. `broker.sync(latest_bars)` → catches a stop-loss/take-profit fill that
   happened independently of anything the engine just decided.
5. `state.save()` → atomic write so a crash immediately after this point
   loses no more than the tick that was in progress.

### Entry path

```
Signal(ENTER_LONG) → RiskManager.allow_new_entry() → [blocked? log + stop]
                    → RiskManager.stop_and_take_profit(price)
                    → RiskManager.position_size(equity, price, stop)
                    → [qty == 0? log + stop]
                    → Broker.submit_bracket_order(...)   [entry + both legs, one call]
                    → poll Broker.get_order() up to N times → log fill or failure
                    → update local Position + EngineState.note_order()
```

### Exit path

```
Signal(EXIT_LONG) → Broker.close_position(symbol)   [market-closes + cancels remaining legs]
                   → poll Broker.get_order() → log fill or failure
                   → remove local Position
```

### Bracket-triggered exit path (no strategy signal involved)

```
Broker.sync(latest_bars) → [stop or take-profit touched?] → fill recorded
                          → remove local Position, log "Executed Successfully"
```

This third path exists because **the protective stop and target live at the
broker, not in this process's memory.** If the engine crashes, loses network
connectivity, or is killed, an Alpaca bracket order's stop-loss and
take-profit legs are still resting at the exchange and will still fire. The
engine's job on restart (see §6.4) is to reconcile, not to re-create
protection that was never actually lost.

## 3. Strategy layer (`algotrader/strategy/`)

```python
class Strategy(ABC):
    def required_history(self) -> int: ...
    def generate_signal(self, symbol: str, bars: deque[Bar]) -> Signal: ...
```

A strategy is a pure function of price history - it never touches risk,
sizing, or execution, which is what makes it independently unit-testable and
swappable. `strategy/registry.py` maps a config string
(`ALGOTRADER_STRATEGY`) to a class; adding a new strategy means writing one
class and one registry line, nothing else changes.

### Included strategy: `MovingAverageCrossoverStrategy`

- **Entry:** the fast SMA (default 5-period) crosses **above** the slow SMA
  (default 20-period) on the most recently closed 1-minute bar.
- **Exit:** the fast SMA crosses **below** the slow SMA.
- Detecting a *cross* (not just "fast is currently above slow") requires
  comparing the fast/slow relationship on the current bar against the prior
  bar, so the strategy reports `HOLD` with reason `"insufficient history"`
  until it has `slow_period + 1` bars.
- The stop-loss exit named in the brief ("...or when stop-loss triggers") is
  handled *outside* this class, by the broker's bracket order + the
  bracket-triggered exit path above - a strategy's job is entries/exits on
  its own signal, not risk management.

## 4. Risk management (`algotrader/risk.py`)

`RiskManager` is deterministic and side-effect-free - given the same inputs
it always returns the same decision, which is what a risk layer needs to be
in order to trust it under automation.

| Control | Method | Behavior |
|---|---|---|
| Stop-loss / take-profit levels | `stop_and_take_profit(entry_price)` | Percent-based around the entry price (`ALGOTRADER_STOP_LOSS_PCT` / `ALGOTRADER_TAKE_PROFIT_PCT`), submitted as the two bracket legs. |
| Position sizing | `position_size(equity, entry, stop)` | `min(risk_amount / per_share_risk, max_position_value / entry)`, floored to whole shares - never risks more than `ALGOTRADER_RISK_PER_TRADE_PCT` of equity on the stop distance, and never puts more than `ALGOTRADER_MAX_POSITION_PCT` of equity in one name regardless of stop distance. |
| Daily loss circuit breaker | `allow_new_entry()` | Blocks **new entries** once equity is down `ALGOTRADER_MAX_DAILY_LOSS_PCT`% from the day's opening equity. Existing positions' stops still work - this only stops digging. |
| Max open positions | `allow_new_entry()` | Blocks new entries at `ALGOTRADER_MAX_OPEN_POSITIONS` concurrent symbols. |
| Order-rate throttle | `allow_new_entry()` | Blocks new entries past `ALGOTRADER_MAX_ORDERS_PER_MINUTE` or `ALGOTRADER_MAX_ORDERS_PER_DAY` - the backstop against a strategy bug that would otherwise submit a runaway number of orders. |
| Global halt | `allow_new_entry()` | If `EngineState.halted` is set (see §6.2), blocks all new entries until manually cleared. |

None of these gates block **exits** - a position can always be closed; the
whole point of a circuit breaker is to stop taking on new risk, not to trap
an account in an existing one.

## 5. Broker layer (`algotrader/broker/`)

```python
class Broker(ABC):
    def get_account(self) -> AccountInfo: ...
    def get_positions(self) -> dict[str, Position]: ...
    def submit_bracket_order(*, symbol, side, qty, stop_loss_price,
                              take_profit_price, client_order_id,
                              reference_price) -> Order: ...
    def close_position(self, symbol, client_order_id, reference_price) -> Order: ...
    def get_order(self, order_id) -> Order: ...
    def cancel_order(self, order_id) -> None: ...
    def sync(self, latest_bars) -> list[Order]: ...
```

### `AlpacaBroker`

REST calls to Alpaca's trading API (`/v2/orders`, `/v2/positions`,
`/v2/account`). Chosen because paper and live trading use the **identical
API**, distinguished only by base URL and API key pair - the same code path
is exercised in both modes, so there's no separate "live" code that only
gets tested for the first time when it matters.

- **Bracket orders**: every entry is `order_class=bracket` - one API call
  creates the market entry plus resting stop-loss and take-profit legs.
  This is the core safety property of the whole system: the protective
  levels are not something this Python process has to remember to manage.
- **Retries**: `_request()` retries network errors and `429/500/502/503/504`
  responses with exponential backoff (`backoff_base * 2^attempt`), up to
  `max_retries`. Any other 4xx is raised immediately, not retried - retrying
  a malformed or rejected order can't fix it and only delays finding out.
- **Idempotency**: order submission uses a client-generated
  `client_order_id` (`algotrader-{symbol}-{16 hex chars}`). If a submit is
  retried after the first attempt actually succeeded server-side but the
  response was lost, Alpaca rejects the duplicate `client_order_id` with a
  409/422 - the broker catches that specific case and fetches the existing
  order instead of raising, so a network blip on the response leg never
  results in two live positions for one signal.
- **Exits use Alpaca's own position-close endpoint**
  (`DELETE /v2/positions/{symbol}`), which market-closes the position *and*
  cancels its remaining bracket leg(s) in one call - exactly the semantics
  an exit signal needs, without the engine having to separately track and
  cancel a stale protective order.

### `PaperBroker`

The default (`ALGOTRADER_DRY_RUN=true`). Fills market orders instantly at a
caller-supplied reference price (the latest bar's close), tracks cash and
positions in memory, and its `sync()` simulates stop-loss/take-profit fills
by checking each open bracket's levels against each new bar's high/low. If a
single bar's range would touch both the stop and the target (a large gap),
the stop is assumed to fill first - the conservative assumption. This is
also exactly what the backtester runs against (§8), so live/paper behavior
and backtest behavior share one fill-simulation implementation rather than
two that could quietly drift apart.

## 6. Engine loop and fail-safes (`algotrader/engine.py`)

### 6.1 Timing

`run()` sleeps until 2 seconds past the next minute boundary (a small buffer
for the data provider to settle the just-closed bar), then calls
`process_tick()` once, then repeats. `process_tick()` itself has no sleeps
or timing dependencies, which is what makes it unit-testable synchronously
(see §9).

### 6.2 Consecutive-error halt

Each symbol's processing is wrapped in `try/except Exception` so one bad
symbol (a data gap, a broker hiccup) never takes the whole loop down.
`EngineState.record_error()` / `record_success()` track a rolling
consecutive-error count across *all* symbols; hitting
`ALGOTRADER_MAX_CONSECUTIVE_ERRORS` sets `EngineState.halted = True`, which
`RiskManager.allow_new_entry()` then blocks on for every symbol until a
human clears it (delete/edit `data/algotrader/state.json`, or restart with
`ALGOTRADER_MAX_CONSECUTIVE_ERRORS` re-armed). This is the fail-safe for
"something is wrong in a way retries won't fix" - e.g. a broker outage that
outlasts the per-call retry budget, or a data feed that's silently returning
garbage.

### 6.3 Order confirmation, not fire-and-forget

`_confirm_and_settle()` polls `broker.get_order()` up to
`ALGOTRADER_ORDER_CONFIRM_ATTEMPTS` times (`ALGOTRADER_ORDER_CONFIRM_DELAY_SECONDS`
apart) after every submission. Three outcomes:

- **Filled** → logged `"Executed Successfully"`, local position/state updated.
- **Rejected/canceled/errored** → logged `"Failed (<status>)"`, cleared so a
  future signal can retry.
- **Still pending after all attempts** → logged `"Unconfirmed (<status>)"`,
  and the symbol stays marked "busy" (`pending_entries`/`pending_exits`)
  rather than being assumed either filled or failed. The *next* tick's
  `_resolve_pending()` picks it back up before considering any new signal
  for that symbol - so a slow fill delays that symbol, it never causes a
  duplicate order.

### 6.4 Startup reconciliation

On `run()` startup, before entering the loop: seed each symbol's bar history
(`_seed_history`) and pull the broker's actual open positions
(`_reconcile_positions`), rather than assuming a fresh, flat start. This
matters because the engine is expected to be restarted (deploy, crash,
manual stop) while positions are still open - see §6 of the bracket-order
discussion above.

### 6.5 Shutdown

`SIGINT`/`SIGTERM` set a stop flag checked between ticks; the current tick
finishes and state is saved before exit. **Shutdown never cancels open
bracket orders.** A stop-loss protecting an open position must keep working
whether or not this process is running - removing it on the one occasion
you have full information (an intentional shutdown) and none on every other
occasion (a crash) would be backwards.

A remote-friendly alternative to `SIGTERM` is `python -m algotrader stop`,
which drops a `STOP` file the loop checks once a minute
(`ALGOTRADER_KILL_SWITCH` = `data/algotrader/STOP`) - useful when the
process isn't running somewhere you can send it a signal directly (e.g. a
scheduled task that shells out and returns immediately).

### 6.6 Known gaps (by design, not oversights)

- **Market hours**: weekday + 9:30-16:00 in `ALGOTRADER_MARKET_TZ`, with no
  holiday calendar. A market holiday is currently indistinguishable from
  "market closed for the night" - the loop will just idle, which is safe
  (no orders), but `python -m algotrader status` won't explain why nothing
  traded on a holiday. Wiring in a real trading-calendar (e.g.
  `pandas_market_calendars`) is the natural next step if this matters to you.
- **Single-strategy, long-only**: the shipped strategy and the engine's
  entry/exit handling only model long positions, matching the brief's
  example exactly. Adding short-side handling touches `RiskManager`
  (stop/target direction), `Broker.submit_bracket_order` (side), and the
  strategy's signal vocabulary - it's a deliberate scope cut, not a
  limitation of the architecture.
- **Backtest data window**: `yfinance`'s 1-minute bars only go back ~7 days
  (a Yahoo Finance limitation, not this code's). Good for validating
  strategy/risk/execution logic end-to-end; not a substitute for a paid
  historical data vendor if you want to backtest over a longer window.

## 7. Logging (`algotrader/logging_setup.py`)

Two rotating (10 MB × 5 backups), JSON-lines files under
`ALGOTRADER_LOG_DIR` (default `data/algotrader/logs/`), each also mirrored
to the console:

- **`trades.log`** - one line per order lifecycle event. Every line carries
  `timestamp` (ISO 8601, UTC), `action` (`Buy`/`Sell`), `symbol`, `price`,
  `quantity`, `status` (`Submitted` / `Executed Successfully` / `Blocked` /
  `Skipped` / `Failed (...)` / `Unconfirmed (...)` / `Error`), plus
  `order_id`, `strategy`, and `reason` for auditing why a decision was
  made, not just what it was.
- **`system.log`** - startup/shutdown, halts, data/broker errors, new-day
  rollovers - everything that isn't a specific order but that you'd want
  when reconstructing what the engine was doing at 2:47 PM.

Example `trades.log` line (matching the brief's format, as structured data
rather than the literal string, so it's actually machine-parseable):

```json
{"timestamp": "2026-09-17T14:31:02.104Z", "level": "INFO", "logger": "algotrader.trades",
 "message": "Buy AAPL qty=42 price=189.32 status=Executed Successfully",
 "action": "Buy", "symbol": "AAPL", "price": 189.32, "quantity": 42,
 "status": "Executed Successfully", "order_id": "algotrader-AAPL-3f9a1c2b7e8d4f10",
 "strategy": "ma_crossover", "reason": "5-SMA (189.10) crossed above 20-SMA (188.76)"}
```

## 8. Backtesting (`algotrader/backtest.py`)

`run_backtest(bars_by_symbol, strategy, risk_manager, starting_equity)`
replays historical bars, oldest first across all symbols merged into one
timeline (so one symbol's strategy can never see another's future bar),
through the *exact same* `Strategy.generate_signal()` and
`RiskManager.position_size()`/`stop_and_take_profit()` calls the live engine
uses, executing fills through `PaperBroker` - the same simulator §5
describes, not a separate implementation. Output: a trade list, a
mark-to-market equity curve, total return %, and max drawdown %.

```bash
python -m algotrader backtest --symbols AAPL,MSFT --period 5d --interval 1m
```

## 9. Testing

`tests/algotrader/` (45 tests, no network or credentials required):

- `test_moving_average.py` - crossover detection, insufficient-history
  handling, flat-price no-op.
- `test_risk.py` - position sizing math, every circuit breaker in isolation.
- `test_paper_broker.py` - fills, cash accounting, stop/take-profit
  triggering, insufficient-funds rejection.
- `test_alpaca_broker.py` - success, retry-then-succeed, retry exhaustion,
  non-retryable 4xx, duplicate-`client_order_id` idempotency - all via a
  mocked `requests.Session`, no real network.
- `test_alpaca_feed.py` - bar parsing, retry exhaustion.
- `test_state.py` - persistence round-trip, daily rollover, error-halt
  threshold.
- `test_engine.py` - full entry→exit lifecycle against `PaperBroker` and a
  scripted data feed, no-double-entry guarantee, halt-blocks-entries.
- `test_backtest.py` - a scripted golden-cross/death-cross series produces
  the expected trades and a positive return; a flat series produces zero
  trades.

Run with:

```bash
pip install -r requirements.txt pytest
pytest tests/algotrader
```

`engine.process_tick()` being synchronous and free of real sleeps (unlike
`run()`, which is a thin infinite-loop wrapper around it) is what makes the
engine tests possible without threading or mocking `time.sleep` - this was
a deliberate API split, not an accident of how it was built.

## 10. Deployment / operational instructions

### 10.1 Prerequisites

- An Alpaca account (paper accounts are free and instant to create) for
  both market data and, if going live, order execution.
- `pip install -r requirements.txt`
- `cp .env.example .env` and fill in the `ALGOTRADER_*` section.

### 10.2 Paper mode (default, recommended starting point)

```bash
ALGOTRADER_DRY_RUN=true python -m algotrader run
```

Runs the full loop - real market data, real signals, real logging - against
`PaperBroker`. Nothing here can place a real order regardless of what other
Alpaca credentials are configured, because `DRY_RUN=true` is checked before
the broker is even constructed (`cli._build_engine`).

### 10.3 Going live

1. Create/verify a **live** Alpaca account with the buying power you intend
   to risk. Generate a live API key pair (separate from your paper keys).
2. Set:
   ```bash
   ALGOTRADER_ALPACA_API_KEY=<live key>
   ALGOTRADER_ALPACA_SECRET_KEY=<live secret>
   ALGOTRADER_ALPACA_BASE_URL=https://api.alpaca.markets
   ALGOTRADER_DRY_RUN=false
   ```
3. `python -m algotrader run`. The startup banner prints
   `*** LIVE TRADING IS ACTIVE - REAL ORDERS WILL BE PLACED AUTOMATICALLY ***`
   when it detects live mode - if you see paper mode print instead, one of
   the two settings above didn't take.

There is deliberately no further confirmation step - per the scope decision
this system was built under, flipping those two settings *is* the entire
"go live" action. Set the risk-management env vars (§4) to whatever you're
actually willing to lose before doing this.

### 10.4 Running unattended

Reuse cloudstream's existing ops scripts - they're stdlib-only and don't
care which package they're wrapping:

```bash
#!/usr/bin/env bash
set -euo pipefail
cd /path/to/cloudstream

python3 scripts/lock.py acquire algotrader || { echo "already running"; exit 0; }
trap 'python3 scripts/lock.py release algotrader' EXIT

python3 scripts/heartbeat.py start
python -m algotrader run &
ENGINE_PID=$!
wait "$ENGINE_PID"
python3 scripts/heartbeat.py
```

Since `algotrader run` is a long-lived foreground loop (not a one-shot
command like the cloudstream CLI), it's more natural to run it under a
process supervisor (systemd, supervisord, a Docker restart policy) than a
cron-fired wrapper; `scripts/lock.py`/`heartbeat.py` still apply for
single-instance enforcement and off-box dead-man-switch monitoring.

### 10.5 Operating it day to day

```bash
python -m algotrader status        # current EngineState + kill-switch status
python -m algotrader stop          # graceful stop within one minute
tail -f data/algotrader/logs/trades.log | python3 -m json.tool --json-lines
```

To clear a tripped consecutive-error halt after fixing the underlying
problem: stop the engine, edit `data/algotrader/state.json` to set
`"halted": false` (or delete the file to reset entirely), restart.

### 10.6 Emergency stop

`python -m algotrader stop` halts new ticks within a minute but, by design
(§6.5), does **not** touch existing bracket orders - open positions remain
protected by their broker-side stop/take-profit regardless. To flatten
everything immediately instead, use Alpaca's own "cancel all orders / close
all positions" dashboard action or API call directly - that's a manual,
one-time, deliberate action outside this system's scope, not something
`algotrader stop` does on your behalf.
