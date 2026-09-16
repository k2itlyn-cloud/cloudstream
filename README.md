# cloudstream

A personal trading-assistant CLI built around 5 modules, each mapped to a
prompt template originally written for use directly in an LLM chat:

| Module | Original prompt | Command |
|---|---|---|
| Market Context Engine | daily macro + technical summary | `cloudstream context` |
| Trade Setup Generator | 3 A+ setups with entry/stop/target/RR | `cloudstream setups` |
| Risk Manager | position sizing + exposure flags | `cloudstream risk position` / `risk portfolio` |
| Decision Journal Auditor | log trades, audit patterns after 30 days | `cloudstream journal ...` |
| Auto-Execution Brain | step-by-step execution checklist | `cloudstream checklist` |

The original prompt text for each module lives in `cloudstream/prompts/*.md`.

## What this is (and isn't)

- **Advisory, not automated trading.** Nothing in this tool places a real
  order on any brokerage account. `checklist --execute` and the journal only
  ever write local files.
- **Risk Manager and Auto-Execution Brain are deterministic**, not LLM calls -
  position-sizing math and a discipline checklist should be exact and
  reproducible every time, not a model's best guess.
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

## Configuration

See `.env.example`. Key variables:

- `ANTHROPIC_API_KEY` - enables the LLM-backed narrative output for
  `context`, `setups`, and `journal audit`.
- `CLOUDSTREAM_MODEL` / `CLOUDSTREAM_EFFORT` - defaults to `claude-opus-5` at
  `medium` effort.
- `CLOUDSTREAM_WATCHLIST` - comma-separated tickers used when `--tickers`
  isn't passed to `context`/`setups`.
- `CLOUDSTREAM_DATA_DIR` - where the journal and paper-order files live
  (default `./data`).

## Tests

```bash
pip install pytest
pytest
```

Tests cover the deterministic pieces (risk math, journal storage, checklist
generation) with no network or API key required. `context`/`setups` need
live network access to Yahoo Finance to exercise end-to-end, and `--no-llm`
lets you sanity-check the data pipeline without an Anthropic API key.
