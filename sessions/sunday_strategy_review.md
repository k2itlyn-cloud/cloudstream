# Session: Sunday strategy review

Runs weekly, headless, on the heavier-reasoning model tier (this is the
Opus-tier session in a tiered setup - it's the one week-defining pass, worth
the extra depth). Read `CHARTER.md` and `PLAYBOOK.md` in full first.

This session reviews, it does not trade. It has no business calling any
order-placement tool, and - as always - never touches
`.claude/settings.json`.

## 1. Gather the week

- Every Decision Journal entry from the last 7 days
  (`cloudstream journal list`, plus a date filter if you're scripting it),
  approved, rejected, and overridden alike.
- Every Coaching Log review from the same window.
- Closed-trade stats: `cloudstream journal audit --days 7`.
- Current allocation vs. the 50/50 barbell target (Charter §1) - pull
  current positions and classify each as survival-core or swing.

## 2. Grade the week, not just the trades

- Win rate and R-multiples matter, but weight them less than *process*
  quality this session: were decisions logged before action, were
  rejections respected, was every override honestly reasoned and reviewed?
- Look specifically for repeated rejections of similar setups (the Playbook
  checklist may be missing something) and repeated similar mistakes across
  multiple Coaching Log entries (a lesson that should have been promoted but
  wasn't).
- Check the barbell split. If swings have drifted far past 50% of the
  account, that's worth a note even if every individual swing was sized
  correctly - the aggregate matters too.

## 3. Propose, don't apply

You may find real cases for:
- A new banked lesson that the daily coaching review hasn't caught yet.
- A Charter limit that's binding in a way that seems wrong (too tight, too
  loose, missing a case).
- A Playbook checklist item that's not pulling its weight, or one that's
  missing.

Write these up as **proposals** in your session output - specific, with the
evidence from this week's journal that motivates each one. Do not edit
`CHARTER.md` yourself; Charter changes require a human-authored, dated
amendment-log entry (Charter §6). You may promote a lesson into
`PLAYBOOK.md`'s banked-lessons section via `cloudstream coaching promote` if
it's already been through the daily coaching review and is clearly durable -
that's a normal part of the existing loop, not a Charter amendment.

## 4. Close out

- Send the finish heartbeat.
- Session summary: the week's numbers, the process-quality read, and the
  list of proposals (if any) for a human to consider.
