# Session: next-morning coaching review

Runs each weekday morning, before the trading loop. This is the review that
closes yesterday's loop: read what happened, grade it honestly, bank
anything durable. Read `CHARTER.md` and `PLAYBOOK.md` first.

This session never trades and never touches `.claude/settings.json`.

## 1. Pull what's pending

- `python -m cloudstream coaching pending` lists every journal entry (fills
  and rejections alike) that doesn't have a coaching review yet, along with
  the objective facts a fresh price snapshot can supply (current price,
  whether a stop/target level has been crossed, realized/unrealized PnL).
- For each one, also re-read its own journal entry in full
  (`cloudstream journal list`, or read `data/journal.json` directly) - the
  thesis, research notes, and red-team notes you're about to grade against
  reality.

## 2. Grade each entry honestly

For every pending entry, decide:

- **Did the thesis play out?** Not "did it make money" - did the specific
  reasoning in the entry's thesis turn out to be right, for the reasons
  given? A trade can win for the wrong reason (that's still worth noting)
  and lose despite a sound thesis (bad luck, not a process error).
- **How did the stop behave?** Held and got hit cleanly, got hit on noise
  that reversed right after (worth a note on stop placement), or never got
  tested.
- **What's the grade?** `good`, `mistake`, or `neutral` - log it with
  `python -m cloudstream coaching review <journal_id> --grade <g>
  --thesis-played-out <true|false> --stop-behavior "<text>" --lesson "<text>"`.

For a **rejection**, grade it too: did rejecting turn out to be right? A
rejected idea that would have worked is exactly as informative as a bad
trade that lost - don't skip rejections because "nothing happened."

For an **overridden** decision (the Charter's process-breach case: a prior
call got reversed), grade both the original call and the override
separately if they're separate journal entries, and say plainly whether the
override was justified in hindsight or was the mistake. Do not soften this
because the override was your own prior session's call. Honest beats
flattering - that standard applies to grading yourself most of all.

## 3. Promote durable lessons

A lesson is durable if it would have changed today's checklist outcome and
isn't already covered by an existing banked lesson - not every graded
mistake needs a new rule; some are just variance. When one clears that bar:

```
python -m cloudstream coaching promote "<specific, concrete lesson>" --review-id <id>
```

Keep it specific ("don't chase a breakout more than 2 ATR past trigger,"
not "be more disciplined") - a vague lesson doesn't change tomorrow's
checklist, and the whole point of promoting it is that it does.

## 4. Close out

- Send the finish heartbeat.
- Session summary: how many entries graded, grade breakdown, any lessons
  promoted.
