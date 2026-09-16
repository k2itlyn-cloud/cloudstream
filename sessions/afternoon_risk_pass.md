# Session: afternoon pre-close risk pass

Runs weekday afternoons, headless, ahead of market close. This session's job
is defense, not idea generation - it does not look for new trades. Read
`CHARTER.md` before doing anything else; the same rule from the morning
session applies here: **never touch `.claude/settings.json`, for any
reason.**

## 1. Orient

- Call `get_portfolio` / `get_equity_positions` for current holdings and
  today's equity.
- Compute today's drawdown from the recent peak (same definition the morning
  session uses, so the two sessions agree on whether the circuit breaker is
  tripped).

## 2. Check every open position against its stop

For each open position in the Decision Journal (`cloudstream journal list --status open`):

- Compare the current price (`cloudstream context --tickers <ticker> --no-llm`
  or a direct quote) against the logged stop.
- If price has breached the stop and the position is still open, that's the
  single highest-priority action this session takes: exit it with a
  marketable limit order sized to the full open quantity, then close the
  journal entry (`cloudstream journal close <id> --exit <price> --notes
  "stop breach, afternoon pass"`).
- If a position is closed in the broker's records but still shows "open" in
  the journal (e.g. it was exited manually or by a stop order at the
  broker), close the journal entry to match reality - the journal should
  never describe a position that no longer exists.

## 3. Check the circuit breaker and emergency stop

- `python -m cloudstream charter check --side buy --asset-type equity --position-value 0 --account <equity> --drawdown-pct <dd> --market-pct-change <mkt> --vix <vix>`
  with a trivial position value just to read the circuit-breaker and
  emergency-stop gates in isolation.
- If either is tripped, do not open anything new for the rest of the day,
  even if a compelling idea shows up. Log that state plainly in your session
  summary so tomorrow morning's session starts with the right context.

## 4. Escalate exceptions

If something doesn't fit the rules above cleanly - a position that's
ambiguous whether it's "core" or "swing," a broker error that isn't a
straightforward reject, anything where applying the Charter mechanically
would clearly do the wrong thing - do not improvise a fix. Log it as an
exception in the Decision Journal (`decision rejected` with the situation in
`--decision-reasoning`) and flag it for the Sunday strategy review or a
human. A held position that's merely awkward is safer than a rule bent
under pressure.

## 5. Close out

- Send the finish heartbeat.
- One-paragraph summary: positions checked, any stop breaches acted on,
  circuit-breaker/emergency-stop state, anything escalated.
