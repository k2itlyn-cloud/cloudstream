from algotrader.risk import EngineRiskState, RiskConfig, RiskManager


def _manager(**overrides):
    cfg = RiskConfig(**overrides)
    return RiskManager(cfg)


def test_position_size_uses_smaller_of_risk_and_cap():
    rm = _manager(risk_per_trade_pct=1.0, max_position_pct=10.0)
    # $100k equity, 1% risk = $1000 risk budget, $1 stop distance -> 1000 shares by risk
    # but max position pct caps it at $10k / $100 entry = 100 shares
    qty = rm.position_size(equity=100_000, entry_price=100, stop_price=99)
    assert qty == 100


def test_position_size_zero_on_zero_stop_distance():
    rm = _manager()
    assert rm.position_size(equity=100_000, entry_price=100, stop_price=100) == 0


def test_position_size_zero_on_nonpositive_inputs():
    rm = _manager()
    assert rm.position_size(equity=0, entry_price=100, stop_price=95) == 0
    assert rm.position_size(equity=100_000, entry_price=0, stop_price=95) == 0


def test_stop_and_take_profit_percentages():
    rm = _manager(stop_loss_pct=0.5, take_profit_pct=1.0)
    stop, take = rm.stop_and_take_profit(100.0)
    assert stop == 99.5
    assert take == 101.0


def test_allow_new_entry_blocks_on_daily_loss_breaker():
    rm = _manager(max_daily_loss_pct=3.0)
    state = EngineRiskState(
        equity=96_000, day_start_equity=100_000, open_position_count=0,
        orders_today=0, orders_this_minute=0, halted=False,
    )
    decision = rm.allow_new_entry(state)
    assert not decision.allowed
    assert any("circuit breaker" in r for r in decision.reasons)


def test_allow_new_entry_blocks_on_max_positions():
    rm = _manager(max_open_positions=2)
    state = EngineRiskState(
        equity=100_000, day_start_equity=100_000, open_position_count=2,
        orders_today=0, orders_this_minute=0, halted=False,
    )
    decision = rm.allow_new_entry(state)
    assert not decision.allowed
    assert any("max open positions" in r for r in decision.reasons)


def test_allow_new_entry_blocks_on_order_throttle():
    rm = _manager(max_orders_per_minute=1, max_orders_per_day=10)
    state = EngineRiskState(
        equity=100_000, day_start_equity=100_000, open_position_count=0,
        orders_today=1, orders_this_minute=1, halted=False,
    )
    decision = rm.allow_new_entry(state)
    assert not decision.allowed
    assert any("per minute" in r for r in decision.reasons)


def test_allow_new_entry_blocks_when_halted():
    rm = _manager()
    state = EngineRiskState(
        equity=100_000, day_start_equity=100_000, open_position_count=0,
        orders_today=0, orders_this_minute=0, halted=True, halt_reason="test halt",
    )
    decision = rm.allow_new_entry(state)
    assert not decision.allowed
    assert any("halted" in r for r in decision.reasons)


def test_allow_new_entry_passes_clean_state():
    rm = _manager()
    state = EngineRiskState(
        equity=100_000, day_start_equity=100_000, open_position_count=0,
        orders_today=0, orders_this_minute=0, halted=False,
    )
    assert rm.allow_new_entry(state)
