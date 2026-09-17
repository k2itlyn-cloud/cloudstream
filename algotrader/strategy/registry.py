"""Strategy registry - the extension point for adding new strategies.

Add a new strategy by writing a class that implements Strategy (base.py)
and registering it here; nothing else in the engine, backtester, or CLI
needs to change to support it.
"""

from .. import config
from .base import Strategy
from .moving_average import MovingAverageCrossoverStrategy

_REGISTRY: dict[str, type[Strategy]] = {
    "ma_crossover": MovingAverageCrossoverStrategy,
}


def register(name: str, strategy_cls: type[Strategy]) -> None:
    _REGISTRY[name] = strategy_cls


def create_strategy(name: str | None = None) -> Strategy:
    name = name or config.STRATEGY_NAME
    try:
        strategy_cls = _REGISTRY[name]
    except KeyError:
        raise ValueError(f"unknown strategy {name!r} - registered: {sorted(_REGISTRY)}") from None

    if strategy_cls is MovingAverageCrossoverStrategy:
        return strategy_cls(fast_period=config.FAST_PERIOD, slow_period=config.SLOW_PERIOD)
    return strategy_cls()
