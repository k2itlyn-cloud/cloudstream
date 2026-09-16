"""Programmatic enforcement of CHARTER.md's numeric hard rules.

CHARTER.md is the prose constitution; this module is its enforcement layer.
Any session considering a real order MUST call check_order() (or the
individual check_* gates) and get an allowed result before ever calling a
live order-placement tool. This module never places, cancels, or otherwise
touches a real order itself - it only says yes or no and why.
"""

from dataclasses import dataclass, field

ALLOWED_ASSET_TYPES = {"equity", "etf"}


@dataclass
class CharterLimits:
    max_position_pct: float = 10.0
    max_daily_orders: int = 6
    max_daily_buys: int = 3
    max_daily_sells: int = 3
    drawdown_circuit_breaker_pct: float = 5.0
    market_emergency_stop_pct: float = -3.0
    vix_emergency_stop_level: float = 30.0
    barbell_survival_pct: float = 50.0
    barbell_swing_pct: float = 50.0


DEFAULT_LIMITS = CharterLimits()


@dataclass
class CheckResult:
    allowed: bool
    reasons: list[str] = field(default_factory=list)

    def __bool__(self) -> bool:
        return self.allowed


def check_universe(asset_type: str, uses_margin: bool = False) -> CheckResult:
    """Charter section 2: listed equities/ETFs only, no options, no crypto, no margin."""
    reasons = []
    if asset_type not in ALLOWED_ASSET_TYPES:
        reasons.append(
            f"asset type '{asset_type}' is outside the charter universe "
            f"(listed equities/ETFs only - no options, no crypto)"
        )
    if uses_margin:
        reasons.append("margin is not permitted by the charter - cash-only")
    return CheckResult(allowed=not reasons, reasons=reasons)


def check_stop_required(is_swing: bool, stop: float | None) -> CheckResult:
    """Charter section 3: a stop on every swing, no exceptions."""
    if is_swing and stop is None:
        return CheckResult(False, ["every swing trade requires a stop-loss - none was provided"])
    return CheckResult(True)


def check_position_size(
    position_value: float, account_size: float, limits: CharterLimits = DEFAULT_LIMITS
) -> CheckResult:
    """Charter section 3: per-position size cap."""
    if account_size <= 0:
        raise ValueError("account_size must be positive")
    pct = position_value / account_size * 100
    if pct > limits.max_position_pct:
        return CheckResult(
            False,
            [f"position would be {pct:.1f}% of account, above the {limits.max_position_pct}% charter cap"],
        )
    return CheckResult(True)


def check_daily_order_cap(
    todays_buys: int, todays_sells: int, is_buy: bool, limits: CharterLimits = DEFAULT_LIMITS
) -> CheckResult:
    """Charter section 3: daily order cap with a buy/sell split."""
    reasons = []
    if todays_buys + todays_sells >= limits.max_daily_orders:
        reasons.append(f"daily order cap of {limits.max_daily_orders} already reached")
    if is_buy and todays_buys >= limits.max_daily_buys:
        reasons.append(f"daily buy cap of {limits.max_daily_buys} already reached")
    if not is_buy and todays_sells >= limits.max_daily_sells:
        reasons.append(f"daily sell cap of {limits.max_daily_sells} already reached")
    return CheckResult(not reasons, reasons)


def check_circuit_breaker(
    account_drawdown_pct: float, limits: CharterLimits = DEFAULT_LIMITS
) -> CheckResult:
    """Charter section 3: circuit breaker halts NEW risk on a drawdown.

    account_drawdown_pct is expressed as a positive number (e.g. 6.0 means
    the account is down 6% from its last peak).
    """
    if account_drawdown_pct >= limits.drawdown_circuit_breaker_pct:
        return CheckResult(
            False,
            [
                f"account is down {account_drawdown_pct:.1f}% from peak - circuit breaker "
                f"halts new risk at {limits.drawdown_circuit_breaker_pct}%"
            ],
        )
    return CheckResult(True)


def check_emergency_stop(
    market_pct_change: float,
    vix_level: float | None = None,
    limits: CharterLimits = DEFAULT_LIMITS,
) -> CheckResult:
    """Charter section 3: no new buys if the market's down hard or vol spikes.

    market_pct_change is the broad market's intraday % change (negative = down).
    Only gates BUYS - selling out of a bad position is never blocked by this.
    """
    reasons = []
    if market_pct_change <= limits.market_emergency_stop_pct:
        reasons.append(
            f"broad market is down {market_pct_change:.1f}% - emergency stop blocks new buys"
        )
    if vix_level is not None and vix_level >= limits.vix_emergency_stop_level:
        reasons.append(
            f"VIX at {vix_level:.1f} is at/above the {limits.vix_emergency_stop_level} "
            f"emergency-stop level"
        )
    return CheckResult(not reasons, reasons)


def check_order(
    *,
    is_buy: bool,
    asset_type: str,
    uses_margin: bool,
    is_swing: bool,
    stop: float | None,
    position_value: float,
    account_size: float,
    todays_buys: int,
    todays_sells: int,
    account_drawdown_pct: float,
    market_pct_change: float,
    vix_level: float | None = None,
    limits: CharterLimits = DEFAULT_LIMITS,
) -> CheckResult:
    """Run every Charter gate relevant to a proposed order. All must pass.

    Sells are exempt from the position-size cap (selling down an oversized
    position is how you fix it, not something to block) and from the
    emergency-stop gate (section 3 only blocks new buys), but are still
    subject to every other gate.
    """
    checks = [
        check_universe(asset_type, uses_margin),
        check_daily_order_cap(todays_buys, todays_sells, is_buy, limits),
        check_circuit_breaker(account_drawdown_pct, limits),
        check_stop_required(is_swing, stop),
    ]
    if is_buy:
        checks.append(check_position_size(position_value, account_size, limits))
        checks.append(check_emergency_stop(market_pct_change, vix_level, limits))

    reasons = [r for c in checks for r in c.reasons]
    return CheckResult(allowed=not reasons, reasons=reasons)
