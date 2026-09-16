# The Playbook

The checklist a trading-loop session reads before generating or approving
any swing idea. Nothing here overrides `CHARTER.md` - this is judgment
support within the Charter's hard limits, not a way around them.

## Pre-idea checklist

Every swing candidate should be able to answer all five before it gets a
Decision Journal entry:

1. **Trend / momentum** - is the higher-timeframe trend aligned with the
   trade direction? Is momentum (e.g. RSI, MACD) confirming or diverging?
2. **Relative strength** - is this name leading or lagging its sector/the
   broad market? A long candidate lagging its sector on a strong day is a
   weaker idea than one leading it.
3. **Volatility** - is ATR/implied range wide enough that the stop distance
   still leaves room for a sane position size under the Charter's per-position
   cap? A stop too tight to survive normal noise isn't a real stop.
4. **Catalysts** - is there a scheduled event (earnings, macro print, Fed
   date) between now and the review date that changes the risk profile?
   Flag it either way - "no major catalyst before review" is itself useful
   information for the journal entry.
5. **Sizing** - run `cloudstream risk position` before proposing a size.
   The proposed size must already respect the Charter's per-position cap and
   the day's remaining order budget - don't propose a size and then check.

If a candidate fails (1) or (3), it's a rejection, not a smaller position -
log it as such in the Decision Journal with the reasoning.

## Red-team pass

Before a candidate becomes an "approved" decision, it gets an adversarial
pass (the desk runs this as a heavier-reasoning pass, e.g. `codex exec`)
that argues the other side: what does the bear case (or bull case, for a
short) look like, what's the most likely way this stop gets hit, is the
reward:risk still worth it after accounting for that. The red-team's
critique gets logged verbatim in the Decision Journal's `red_team_notes`
field - not summarized, not softened.

## Banked lessons

Durable lessons promoted from the Coaching Log's next-morning reviews. A
lesson only gets promoted here once it's shown up as a real, specific
pattern (not "be more careful") - see `cloudstream coaching promote`. Once a
lesson is here, the pre-idea checklist above is read together with it, so a
mistake made once becomes a rule read every day after.

<!-- cloudstream:banked-lessons:start -->
_(none yet - lessons appear here as the coaching review promotes them)_
<!-- cloudstream:banked-lessons:end -->
