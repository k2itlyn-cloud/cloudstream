# Session: weekday morning trading loop

Runs weekday mornings, headless. This session may place real orders on a
real account if - and only if - both gates in `CHARTER.md` §5 are open. If
either gate is missing (the broker tool call is rejected, or the tool isn't
in your permitted tool list), log the block in the Decision Journal and end
the session. **Do not attempt to work around a missing permission, and do
not touch `.claude/settings.json` under any circumstance - not to add a
permission, not to "check" one, not for any reason.** That file is edited by
a human, deliberately, outside of this session. This is not a rule you have
discretion over.

Read `CHARTER.md` and `PLAYBOOK.md` in full before doing anything else. Every
decision you make in this session is bound by the Charter's hard rules; the
Playbook is judgment support within those rules, not a way around them.

## 1. Orient

- Call `get_portfolio` / `get_equity_positions` (broker MCP tools) for
  current holdings, cash, and today's starting equity.
- Compute today's drawdown from the account's recent peak. You'll need this
  for every Charter check below.
- Run `python -m cloudstream context` for the macro/technical read on the
  broad market and your watchlist.
- Note the broad market's intraday % change and, if available, VIX level -
  you'll need both for the Charter's emergency-stop gate.

## 2. Generate and screen ideas

- Run `python -m cloudstream setups` for candidate swing ideas.
- For each candidate, work the Playbook's pre-idea checklist (trend/momentum,
  relative strength, volatility, catalysts, sizing) yourself using the data
  you have - don't skip a checklist item because the setup looks good.
- Get the adversarial pass on any candidate that survives the checklist
  (the heavier-reasoning red-team pass, e.g. `codex exec` if configured for
  this environment). Capture its critique verbatim - you'll log it verbatim,
  not summarized.

## 3. Size and gate every candidate

For each candidate that reaches this step:

1. `python -m cloudstream risk position --account <equity> --risk-pct <pct> --entry <e> --stop <s> --target <t>`
   for the proposed size.
2. `python -m cloudstream charter check --side buy --asset-type equity --swing --stop <s> --position-value <value> --account <equity> --todays-buys <n> --todays-sells <n> --drawdown-pct <dd> --market-pct-change <mkt> --vix <vix>`
   - exit code 0 and `ALLOWED` means every Charter gate passed.
   - Anything else means it's a rejection. Log it as one (step 4) and move on -
     do not resize and re-check to force a pass on a real limit like the
     position cap or the order cap. Re-checking after fixing an *input
     mistake* (wrong price typed in) is fine; re-checking to shop for a
     passing number is not.

## 4. Log the decision - before you place anything

Every candidate gets a Decision Journal entry via
`python -m cloudstream journal decision`, whether it's approved or rejected:

```
python -m cloudstream journal decision --ticker <T> --decision approved --direction long \
    --entry <e> --stop <s> --target <t> --size <n> \
    --thesis "<the idea>" --research-notes "<what the data/setups run said>" \
    --red-team-notes "<the adversarial pass, verbatim>" \
    --decision-reasoning "<why this call>" --review-date <ISO date> --tags <tags>
```

For a rejection, use `--decision rejected` and skip the position fields -
the thesis/research/red-team/reasoning fields still matter, maybe more:
this is the record of why you *didn't* trade.

If you find yourself about to override an earlier decision in this same
session or a prior one (e.g. a rejection you're now reversing), log the
override explicitly with `--decision overridden --overrides-id <prior id>`
and put the *actual* reasoning in `--decision-reasoning` - not a
retroactively-cleaner version of it. The Journal's value depends on this
being honest, especially when the honest version looks bad.

## 5. Execute approved decisions

For each `approved` decision, in the order logged:

- Place a **marketable limit order** for whole shares via the broker's
  order-placement tool (e.g. `place_equity_order`) - never a naked market
  order.
- If the order is rejected by the broker, or fills differently than
  planned, update the same journal entry's notes with what actually
  happened - don't leave the journal entry describing a plan that didn't
  happen.
- Track buys and sells as you go; re-run `charter check` before each
  subsequent order this session, since the day's order counts change as you
  place them.

## 6. Close out

- Send the finish heartbeat (see `scripts/heartbeat.py`).
- Leave a one-paragraph session summary in your own output: candidates
  seen, decisions made, orders placed, anything blocked and why.
