# cloudstream

A personal trading desk: a CLI of deterministic + LLM-backed modules, a
governance layer that binds every session to a written constitution, and a
set of prompt files meant to be run as scheduled, headless Claude Code
sessions. The original 5 modules each map to a prompt template written for
direct use in an LLM chat:

| Module | Original prompt | Command |
|---|---|---|
| Market Context Engine | daily macro + technical summary | `cloudstream context` |
| Trade Setup Generator | 3 A+ setups with entry/stop/target/RR | `cloudstream setups` |
| Risk Manager | position sizing + exposure flags | `cloudstream risk position` / `risk portfolio` |
| Decision Journal Auditor | log trades, audit patterns after 30 days | `cloudstream journal ...` |
| Auto-Execution Brain | step-by-step execution checklist | `cloudstream checklist` |

The original prompt text for each module lives in `cloudstream/prompts/*.md`.

On top of those 5 modules sits the governance layer described below
(`CHARTER.md`, `PLAYBOOK.md`, the Decision Journal, the Coaching Log) and the
`sessions/*.md` runbooks that a scheduled Claude Code session follows to
actually run the desk day to day - including, if you choose to wire it up,
placing real orders.

## What this is (and isn't)

- **The `cloudstream` Python package itself never places a real order.**
  It's plain Python - it has no way to call a broker's MCP tools (those are
  only callable by an LLM agent host that has that MCP server configured,
  like a Claude Code session). `checklist --execute` and the journal only
  ever write local files; `cloudstream.charter` only ever returns yes/no and
  why.
- **Real order placement, if you choose to enable it, happens inside a
  Claude Code session** running one of the `sessions/*.md` runbooks, which
  calls the broker's MCP tools directly as part of its own tool use - see
  "Going live" below for exactly what that requires and the one thing this
  repo deliberately does not do for you.
- **Risk Manager, the Charter, and Auto-Execution Brain are deterministic**,
  not LLM calls - position-sizing math, hard-rule enforcement, and a
  discipline checklist should be exact and reproducible every time, not a
  model's best guess.
- **Context, Setups, and Journal Audit are LLM-backed** (Claude via the
  Anthropic API) but degrade gracefully to raw computed data if
  `ANTHROPIC_API_KEY` isn't set, or if the API call fails.
- **Market data** comes from Yahoo Finance via `yfinance` - free, no account
  needed, but it does need normal internet access from wherever you run this.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env   # then fill in ANTHROPIC_API_KEY (optional) and tweak the watchlist
```

All commands can be run as `python -m cloudstream <command>`.

## Commands

### Market Context Engine

```bash
python -m cloudstream context                          # uses the configured watchlist
python -m cloudstream context --tickers SPY,QQQ,BTC-USD
python -m cloudstream context --no-llm                  # raw data digest only, no API call
```

### Trade Setup Generator

```bash
python -m cloudstream setups --tickers SPY,QQQ,BTC-USD,ETH-USD
```

Returns up to 3 setups that clear a 2:1 risk-reward bar - it's told to return
fewer than 3 rather than force weak ones.

### Risk Manager

```bash
# Size a single trade
python -m cloudstream risk position --account 50000 --risk-pct 1 --entry 100 --stop 95 --target 115

# Check aggregate exposure across every open position in the journal
python -m cloudstream risk portfolio --account 50000
```

Flags trades that risk more than 2% of account on one position, positions
over 25% of account, or total open risk over 6% of account (all just
defaults in `cloudstream/modules/risk_manager.py` - edit them if your rules
differ).

### Decision Journal

```bash
python -m cloudstream journal add --ticker AAPL --direction long --entry 190 --stop 185 \
    --target 205 --size 50 --rationale "breakout retest of prior highs" --tags breakout

python -m cloudstream journal list
python -m cloudstream journal list --status open

python -m cloudstream journal close fb8f16576489 --exit 198 --notes "took profit early on macro news"

python -m cloudstream journal audit --days 30
```

Journal entries are stored in `data/journal.json` (gitignored).

### Auto-Execution Brain

```bash
# Just print the checklist for a plan
python -m cloudstream checklist --ticker NVDA --direction long --entry 120 --stop 112 \
    --target 145 --size 50 --rationale "pullback to 20d SMA support with RSI reset"

# Also simulate a paper fill and auto-log it to the journal
python -m cloudstream checklist --ticker NVDA --direction long --entry 120 --stop 112 \
    --target 145 --size 50 --rationale "pullback to support" --execute
```

`--execute` writes a `SIMULATED_FILLED` record to `data/paper_orders.json`
and a matching open entry to the journal - it never contacts a broker.

## Governance layer

Four documents/mechanisms, read by every scheduled session, that exist so
the desk's behavior is written down rather than living in a model's
weights:

- **`CHARTER.md`** - the constitution. The 50/50 barbell mandate, the
  universe (listed equities/ETFs only - no options, no crypto, no margin),
  and the hard rules (stop on every swing, per-position cap, daily order
  cap with a buy/sell split, a drawdown circuit breaker, an emergency stop
  on a hard market drop or a vol spike, marketable-limit-only execution).
  Enforced in code by `cloudstream/charter.py` and its `check_order()` gate
  - run `cloudstream charter check` to see it directly. Amendments require
  a human-authored, dated entry in the Charter's own amendment log; no
  session may edit it.
- **The Decision Journal** (`cloudstream journal decision`, extending the
  original Decision Journal Auditor) - one entry per trade *and* per
  rejection, written at decision time: the thesis, what the data/setups run
  said, what the adversarial red-team pass said, the decision and why, and
  a review date. `--decision rejected` logs a blocked idea; `--decision
  overridden --overrides-id <id>` logs an honest process breach (a prior
  decision reversed) rather than pretending it didn't happen.
- **`PLAYBOOK.md`** - the checklist a session works before generating or
  approving any idea (trend/momentum, relative strength, volatility,
  catalysts, sizing), plus a banked-lessons section that grows over time via
  `cloudstream coaching promote`.
- **The Coaching Log** (`cloudstream coaching pending|review|promote`) - the
  next-morning self-review: pull yesterday's journal entries and today's
  real prices (`coaching pending` computes the objective facts - stop
  breached, target reached, realized/unrealized PnL), grade each call
  honestly, and promote anything durable into the Playbook so a mistake made
  once becomes a rule read every day after.

```bash
# Run every Charter gate on a proposed order
python -m cloudstream charter check --side buy --asset-type equity --swing \
    --stop 112 --position-value 6000 --account 50000 \
    --todays-buys 1 --todays-sells 0 --drawdown-pct 2.1 --market-pct-change -0.8 --vix 17

# Log a decision - a fill or a rejection, either is a real journal entry
python -m cloudstream journal decision --ticker NVDA --decision approved --direction long \
    --entry 120 --stop 112 --target 145 --size 50 \
    --thesis "pullback to 20d SMA support, RSI reset" \
    --research-notes "setups run flagged it; trend and RS both aligned" \
    --red-team-notes "bear case: broad tech weak this week, could break support" \
    --decision-reasoning "reward:risk clears 2:1, red-team case doesn't invalidate the level" \
    --review-date 2026-09-23

# Next-morning review
python -m cloudstream coaching pending
python -m cloudstream coaching review <journal_id> --grade mistake \
    --thesis-played-out false --stop-behavior "held, then reversed hard" \
    --lesson "don't take this setup within 2 days of an earnings date"
python -m cloudstream coaching promote "Don't take a swing setup within 2 days of an earnings date." \
    --review-id <review_id>
```

## Scheduled sessions

`sessions/*.md` are runbooks meant to be handed to a headless Claude Code
session (a scheduled trigger, a cron job, a Windows Task Scheduler entry -
whatever fires "run Claude Code with this prompt file" on your setup):

| Runbook | Cadence | Typical model tier |
|---|---|---|
| `sessions/coaching_review.md` | weekday mornings, before the trading loop | routine (e.g. Sonnet) |
| `sessions/morning_trading_loop.md` | weekday mornings | routine, with a heavier adversarial pass for red-teaming (e.g. `codex exec`) |
| `sessions/afternoon_risk_pass.md` | weekday afternoons, pre-close | routine |
| `sessions/sunday_strategy_review.md` | weekly | heaviest-reasoning tier (e.g. Opus) |

Each runbook reads `CHARTER.md`/`PLAYBOOK.md` first, uses the `cloudstream`
CLI for sizing/gating/logging, and - for the trading loop and risk pass -
calls the broker's MCP tools directly for portfolio state and (if the two
gates below are open) order placement. Every runbook explicitly forbids
itself from ever touching the harness's own permission settings.

Two small ops scripts support running these unattended, both stdlib-only so
they work from a bare `python3` in cron/Task Scheduler without installing
this project's dependencies:

- **`scripts/lock.py`** - an atomic lockfile with a stale-timeout, so a
  duplicate scheduled fire or a manual session can't trade over an
  already-running one. `python3 scripts/lock.py acquire trading_loop` /
  `release trading_loop`.
- **`scripts/heartbeat.py`** - pings an off-laptop dead-man switch (e.g.
  [healthchecks.io](https://healthchecks.io)) so a stalled run or a dead
  machine shows up as a missed check-in on a separate channel instead of
  silence. Set `CLOUDSTREAM_HEALTHCHECK_URL` and call
  `python3 scripts/heartbeat.py start` / `... ` (success) / `... fail` at
  the start/end of each scheduled run. It's a no-op if the URL isn't set.

A basic wrapper for a scheduled job looks like:

```bash
#!/usr/bin/env bash
set -euo pipefail
cd /path/to/cloudstream

python3 scripts/lock.py acquire trading_loop || { echo "already running, skipping"; exit 0; }
trap 'python3 scripts/lock.py release trading_loop' EXIT

python3 scripts/heartbeat.py start
claude -p sessions/morning_trading_loop.md   # or however your setup invokes a headless session
python3 scripts/heartbeat.py                 # success
```

(A separate host-level watchdog - e.g. a Windows Task Scheduler entry that
restarts a local process if it dies - is infrastructure specific to
wherever you actually run this, so it isn't included here.)

## Going live: the two gates

The trading-loop and risk-pass runbooks *can* place real orders, but only
if two independent gates are both open - this is by design, not an
oversight:

1. **Broker side** - the account itself has to be enabled for agent trading
   (e.g. a Robinhood "Agentic" account).
2. **Harness side** - the coding agent's own permission system has to
   explicitly allow the order-placement/cancel-order MCP tools, e.g. in
   Claude Code's `settings.json`:

   ```json
   {
     "permissions": {
       "allow": [
         "mcp__<broker>__place_equity_order",
         "mcp__<broker>__cancel_equity_order"
       ]
     }
   }
   ```

**This repo does not make that edit, and no session run from it ever will.**
That's stated as a hard rule in `CHARTER.md` §5, not just here: an agent
that could grant itself the power to move real money is exactly the failure
mode the two-gate design exists to prevent. If you want to go live, you make
that `settings.json` edit yourself, deliberately, once. Until you do, a
session that reaches an order-placement call will find it blocked, log the
block in the Decision Journal, and stop - which is the correct behavior,
not a bug to work around.

## algotrader: standalone 1-minute automated trading system

`algotrader/` is a **separate package** from everything above - it does not
import from `cloudstream/`, is not subject to `CHARTER.md`, and does not go
through the Charter's two-gate live-trading check. It evaluates a strategy
on every closed 1-minute bar and, once configured with live Alpaca
credentials, submits orders automatically with no per-order approval step.
This was a deliberate scope decision to build a fully autonomous system
alongside the deliberately-supervised one above, made explicitly aware of
the contradiction - see `docs/ALGOTRADER_DESIGN.md` §0 for that context, and
the rest of that document for the full design, safety mechanisms (position
sizing, broker-side bracket stop-loss/take-profit, a daily loss circuit
breaker, order-rate throttles, a consecutive-error halt), and deployment
instructions.

```bash
cp .env.example .env   # fill in the ALGOTRADER_* section
python -m algotrader run                                    # paper mode (default)
python -m algotrader backtest --symbols AAPL,MSFT --period 5d
python -m algotrader status
pytest tests/algotrader
```

## Configuration

See `.env.example`. Key variables:

- `ANTHROPIC_API_KEY` - enables the LLM-backed narrative output for
  `context`, `setups`, and `journal audit`.
- `CLOUDSTREAM_MODEL` / `CLOUDSTREAM_EFFORT` - defaults to `claude-opus-5` at
  `medium` effort.
- `CLOUDSTREAM_WATCHLIST` - comma-separated tickers used when `--tickers`
  isn't passed to `context`/`setups`.
- `CLOUDSTREAM_DATA_DIR` - where the journal, coaching log, and paper-order
  files live (default `./data`).
- `CLOUDSTREAM_HEALTHCHECK_URL` - optional dead-man-switch URL for
  `scripts/heartbeat.py`.
- `CLOUDSTREAM_LOCK_DIR` - where `scripts/lock.py`'s lockfiles live
  (default `./data`).

## Tests

```bash
pip install pytest
pytest
```

Tests cover every deterministic piece - Charter enforcement, risk math,
journal/coaching storage, checklist generation, the lock/heartbeat ops
scripts - with no network or API key required. `context`/`setups` need live
network access to Yahoo Finance to exercise end-to-end, and `--no-llm` lets
you sanity-check the data pipeline without an Anthropic API key.
