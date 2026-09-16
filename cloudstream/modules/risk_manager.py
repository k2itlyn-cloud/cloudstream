"""Risk Manager: deterministic position sizing and portfolio exposure checks.

No LLM involved on purpose - position sizing math needs to be exact and
reproducible, not a model's best guess.
"""

import math
from dataclasses import dataclass, field

DEFAULT_MAX_RISK_PER_TRADE_PCT = 2.0
DEFAULT_MAX_POSITION_PCT = 25.0
DEFAULT_MAX_TOTAL_OPEN_RISK_PCT = 6.0


@dataclass
class SizingResult:
    shares: int
    dollar_risk: float
    position_value: float
    position_pct_of_account: float
    reward_risk: float | None
    flags: list[str] = field(default_factory=list)


def position_size(
    account_size: float,
    risk_pct: float,
    entry: float,
    stop: float,
    target: float | None = None,
    max_risk_per_trade_pct: float = DEFAULT_MAX_RISK_PER_TRADE_PCT,
    max_position_pct: float = DEFAULT_MAX_POSITION_PCT,
) -> SizingResult:
    if account_size <= 0:
        raise ValueError("account_size must be positive")
    if entry <= 0:
        raise ValueError("entry must be positive")

    per_unit_risk = abs(entry - stop)
    flags: list[str] = []

    if per_unit_risk == 0:
        return SizingResult(
            shares=0, dollar_risk=0.0, position_value=0.0,
            position_pct_of_account=0.0, reward_risk=None,
            flags=["stop equals entry - no valid stop distance, can't size this trade"],
        )

    risk_amount = account_size * (risk_pct / 100)
    shares = math.floor(risk_amount / per_unit_risk)
    dollar_risk = round(shares * per_unit_risk, 2)
    position_value = round(shares * entry, 2)
    position_pct_of_account = round(position_value / account_size * 100, 2)

    reward_risk = None
    if target is not None:
        reward_risk = round(abs(target - entry) / per_unit_risk, 2)

    if shares == 0:
        flags.append(
            "position size rounds to 0 shares - risk amount is too small "
            "relative to the stop distance at this risk %"
        )
    if risk_pct > max_risk_per_trade_pct:
        flags.append(
            f"risking {risk_pct}% of account on one trade, above the "
            f"{max_risk_per_trade_pct}% per-trade guideline"
        )
    if position_pct_of_account > max_position_pct:
        flags.append(
            f"position is {position_pct_of_account}% of account, above the "
            f"{max_position_pct}% single-position guideline - likely over-leveraged"
        )
    if reward_risk is not None and reward_risk < 1.5:
        flags.append(f"risk:reward is only {reward_risk}:1 - below a 1.5:1 floor")

    return SizingResult(
        shares=shares,
        dollar_risk=dollar_risk,
        position_value=position_value,
        position_pct_of_account=position_pct_of_account,
        reward_risk=reward_risk,
        flags=flags,
    )


@dataclass
class ExposureResult:
    total_open_risk: float
    total_open_risk_pct: float
    total_position_value: float
    total_position_pct_of_account: float
    per_position: list[dict]
    flags: list[str] = field(default_factory=list)


def portfolio_exposure(
    positions: list[dict],
    account_size: float,
    max_total_open_risk_pct: float = DEFAULT_MAX_TOTAL_OPEN_RISK_PCT,
    max_position_pct: float = DEFAULT_MAX_POSITION_PCT,
) -> ExposureResult:
    """positions: list of {ticker, entry, stop, size} for currently open trades."""
    if account_size <= 0:
        raise ValueError("account_size must be positive")

    per_position = []
    total_open_risk = 0.0
    total_position_value = 0.0
    flags: list[str] = []

    for pos in positions:
        entry = pos["entry"]
        stop = pos["stop"]
        size = pos["size"]
        per_unit_risk = abs(entry - stop)
        dollar_risk = per_unit_risk * size
        value = entry * size
        value_pct = round(value / account_size * 100, 2)

        total_open_risk += dollar_risk
        total_position_value += value

        pos_flags = []
        if value_pct > max_position_pct:
            pos_flags.append(
                f"{value_pct}% of account, above the {max_position_pct}% guideline"
            )

        per_position.append(
            {
                "ticker": pos.get("ticker", "?"),
                "dollar_risk": round(dollar_risk, 2),
                "position_value": round(value, 2),
                "position_pct_of_account": value_pct,
                "flags": pos_flags,
            }
        )
        if pos_flags:
            flags.append(f"{pos.get('ticker', '?')}: " + "; ".join(pos_flags))

    total_open_risk_pct = round(total_open_risk / account_size * 100, 2)
    total_position_pct = round(total_position_value / account_size * 100, 2)

    if total_open_risk_pct > max_total_open_risk_pct:
        flags.append(
            f"total open risk is {total_open_risk_pct}% of account, above the "
            f"{max_total_open_risk_pct}% portfolio-wide guideline"
        )

    return ExposureResult(
        total_open_risk=round(total_open_risk, 2),
        total_open_risk_pct=total_open_risk_pct,
        total_position_value=round(total_position_value, 2),
        total_position_pct_of_account=total_position_pct,
        per_position=per_position,
        flags=flags,
    )
