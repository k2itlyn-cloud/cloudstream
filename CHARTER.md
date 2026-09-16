# The Charter

This is the constitution for every agent session that touches this
portfolio - the weekday morning trading loop, the afternoon pre-close risk
pass, the Sunday strategy review, and the next-morning coaching review.
Nothing any of those sessions does may override what's written here. If a
rule here and a session's own judgment conflict, the rule wins and the
conflict gets a Decision Journal entry, not a workaround.

## 1. Mandate: the barbell

Target allocation is a 50/50 barbell:

- **Survival core (50%)** - broad, liquid ETFs (e.g. total-market or S&P 500
  funds). Buy-and-hold-ish, rebalanced rather than traded. Its job is to
  survive every regime, not to outperform.
- **Asymmetric swings (50%)** - individual equities and sector/thematic ETFs
  taken with a defined thesis, a hard stop, and a target. Its job is to find
  convex, high-conviction setups. Every swing position must clear the
  Playbook checklist (`PLAYBOOK.md`) before entry.

The split is a target, not a hard gate re-balanced every trade - but a
session that finds the swing book drifting far past 50% of the account
should treat that as a signal to size down or take profit, not scale further
into the imbalance.

## 2. Universe

**Allowed:** listed U.S. equities and ETFs only.

**Never:**
- Options or other derivatives.
- Crypto, in any form.
- Margin. Every account this Charter governs trades cash-only.

The point of this restriction isn't that those instruments can't be traded
well - it's that the worst case for this account has to stay bounded and
easy to reason about: the account can go to zero on a stock, never to
negative, and there is no leverage to amplify a bad week into a ruinous one.

## 3. Hard rules

These are numeric limits. Defaults live in `cloudstream/charter.py`
(`CharterLimits`) so they're enforced in code, not just prose - every order
a trading-loop session considers should pass through
`cloudstream.charter.check_order()` before the session ever calls a real
order-placement tool.

| Rule | Default | Rationale |
|---|---|---|
| Stop on every swing | required, no exceptions | A swing without a stop isn't a swing, it's a hope. |
| Per-position size cap | 10% of account value | No single name can do outsized damage. |
| Daily order cap | 6 orders/day, split evenly (buys and sells each capped) | Caps overtrading and keeps a runaway loop from churning the account. |
| Drawdown circuit breaker | halts new risk-taking at -5% account drawdown from the last peak | Stops digging when the account is already down. Existing stops still work; only *new* risk is blocked. |
| Emergency stop | no new buys if the broad market is down sharply intraday or volatility (VIX) spikes above the configured level | Don't buy dips on the way down in a market-wide event; let the dust settle first. |

A session that hits any of these limits logs the block as a rejection in the
Decision Journal (`cloudstream journal decision --decision rejected ...`)
and stops - it does not look for a way around the limit.

## 4. Execution quality

- Whole-share trades use **marketable limit orders**. Never a naked market
  order - a market order has no floor on the price you might get filled at
  in a fast-moving name; a marketable limit does the same job (fills
  immediately against the book in normal conditions) with a price you
  actually chose.
- No averaging into a losing position to "improve the basis." If the thesis
  needs a lower entry to still work, that's a new decision with a new
  Journal entry, not an add-on to the old one.

## 5. The two gates (why this is safe to run unattended)

Live order placement requires **two independent gates**, both open:

1. **Broker side** - the account itself must be enabled for agent trading
   (e.g. a Robinhood "Agentic" account, `agentic_allowed: true`).
2. **Harness side** - the coding agent's own permission system must
   explicitly allow the order-placement and cancel-order MCP tools. This is
   a one-time, deliberate edit a human makes to the harness's own
   `settings.json` allow-list. **No session governed by this Charter may
   make that edit itself, or ask another process to make it on its behalf.**
   An agent that can silently grant itself the power to move real money is
   exactly what these two gates exist to prevent.

If the harness-side permission isn't present when a session needs it, the
correct behavior is to log the block and stop - not to retry, not to find a
workaround, not to touch the permission file.

## 6. Amendments

Nothing in this Charter can be changed by an agent session on its own
initiative. A change requires a human-authored entry below, with a date and
a reason, committed like any other change to this repo. Sessions may
*propose* an amendment (e.g. in the Sunday strategy review) but the edit
itself is made and committed by a human.

### Amendment log

| Date | Change | Reason |
|---|---|---|
| _(none yet)_ | | |
