"""algotrader: a standalone, fully-automated 1-minute-interval trading system.

Independent of the cloudstream package and its Charter governance layer by
design - see docs/ALGOTRADER_DESIGN.md for why this lives separately and what
that does and doesn't mean for safety. This package evaluates a strategy on
every closed 1-minute bar and, when live credentials are configured, submits
orders to a broker with no per-order human approval step.
"""

__version__ = "0.1.0"
