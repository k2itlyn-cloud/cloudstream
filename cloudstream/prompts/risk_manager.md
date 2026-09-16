Given my portfolio size of $X, risk tolerance Y%, and current trades, calculate optimal position sizing and risk exposure. Flag over-leveraged positions and suggest adjustments.

Note: `cloudstream risk` implements this as a deterministic calculator
(cloudstream/modules/risk_manager.py), not an LLM call - position sizing math
should be exact and reproducible, not a model's best guess. This file is kept
for reference / traceability back to the original prompt.
