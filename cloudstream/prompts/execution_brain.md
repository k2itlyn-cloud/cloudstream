Break down my trading plan into a step-by-step checklist. Automate what can be automated (alerts, triggers, workflows). Ensure discipline and consistency.

Note: `cloudstream checklist` implements the checklist generation
deterministically (cloudstream/modules/execution_brain.py) so it's identical
every time a plan is run through it - discipline tooling shouldn't itself be
non-deterministic. `--execute` simulates the workflow (paper order + journal
entry) without ever placing a real order; there is no code path in this
project that calls a live broker's order-placement API. This file is kept for
reference / traceability back to the original prompt.
