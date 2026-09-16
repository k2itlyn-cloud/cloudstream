import pytest

from cloudstream import charter


def test_check_universe_allows_equity_etf_no_margin():
    assert charter.check_universe("equity").allowed
    assert charter.check_universe("etf").allowed


def test_check_universe_blocks_options_crypto_and_margin():
    assert not charter.check_universe("option").allowed
    assert not charter.check_universe("crypto").allowed
    result = charter.check_universe("equity", uses_margin=True)
    assert not result.allowed
    assert "margin" in result.reasons[0]


def test_check_stop_required_blocks_swing_without_stop():
    result = charter.check_stop_required(is_swing=True, stop=None)
    assert not result.allowed
    assert charter.check_stop_required(is_swing=True, stop=95.0).allowed
    # Core/rebalance buys aren't swings - no stop required
    assert charter.check_stop_required(is_swing=False, stop=None).allowed


def test_check_position_size_cap():
    limits = charter.CharterLimits(max_position_pct=10.0)
    assert charter.check_position_size(5000, 50000, limits).allowed
    result = charter.check_position_size(6000, 50000, limits)
    assert not result.allowed
    assert "12.0%" in result.reasons[0]


def test_check_daily_order_cap_buy_and_sell_split():
    limits = charter.CharterLimits(max_daily_orders=6, max_daily_buys=3, max_daily_sells=3)
    assert charter.check_daily_order_cap(2, 2, is_buy=True, limits=limits).allowed
    blocked = charter.check_daily_order_cap(3, 1, is_buy=True, limits=limits)
    assert not blocked.allowed
    assert "buy cap" in blocked.reasons[0]
    blocked_total = charter.check_daily_order_cap(3, 3, is_buy=False, limits=limits)
    assert not blocked_total.allowed


def test_check_circuit_breaker_halts_at_threshold():
    limits = charter.CharterLimits(drawdown_circuit_breaker_pct=5.0)
    assert charter.check_circuit_breaker(4.9, limits).allowed
    assert not charter.check_circuit_breaker(5.0, limits).allowed


def test_check_emergency_stop_blocks_on_market_drop_or_vix_spike():
    limits = charter.CharterLimits(market_emergency_stop_pct=-3.0, vix_emergency_stop_level=30.0)
    assert charter.check_emergency_stop(-1.0, vix_level=18.0, limits=limits).allowed
    assert not charter.check_emergency_stop(-3.5, vix_level=18.0, limits=limits).allowed
    assert not charter.check_emergency_stop(-1.0, vix_level=31.0, limits=limits).allowed


def test_check_order_aggregates_all_gates_for_a_buy():
    result = charter.check_order(
        is_buy=True, asset_type="equity", uses_margin=False, is_swing=True, stop=95.0,
        position_value=5000, account_size=50000, todays_buys=0, todays_sells=0,
        account_drawdown_pct=1.0, market_pct_change=-0.5, vix_level=15.0,
    )
    assert result.allowed


def test_check_order_blocks_swing_buy_without_stop_even_if_everything_else_passes():
    result = charter.check_order(
        is_buy=True, asset_type="equity", uses_margin=False, is_swing=True, stop=None,
        position_value=5000, account_size=50000, todays_buys=0, todays_sells=0,
        account_drawdown_pct=1.0, market_pct_change=-0.5,
    )
    assert not result.allowed
    assert any("stop-loss" in r for r in result.reasons)


def test_check_order_sells_exempt_from_emergency_stop_and_position_cap():
    # A crashing market never blocks getting OUT of a position...
    result = charter.check_order(
        is_buy=False, asset_type="equity", uses_margin=False, is_swing=False, stop=None,
        position_value=5000, account_size=50000, todays_buys=0, todays_sells=0,
        account_drawdown_pct=1.0, market_pct_change=-10.0, vix_level=50.0,
    )
    assert result.allowed

    # ...and selling down an oversized legacy position is exactly how you'd
    # fix it - the position-size cap must not block that sell.
    result_oversized_sell = charter.check_order(
        is_buy=False, asset_type="equity", uses_margin=False, is_swing=False, stop=None,
        position_value=30000, account_size=50000, todays_buys=0, todays_sells=0,
        account_drawdown_pct=1.0, market_pct_change=-10.0,
    )
    assert result_oversized_sell.allowed

    # But the equivalent BUY that would create that oversized position is blocked.
    result_oversized_buy = charter.check_order(
        is_buy=True, asset_type="equity", uses_margin=False, is_swing=False, stop=None,
        position_value=30000, account_size=50000, todays_buys=0, todays_sells=0,
        account_drawdown_pct=1.0, market_pct_change=-0.5,
    )
    assert not result_oversized_buy.allowed
