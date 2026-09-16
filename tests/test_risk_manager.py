import pytest

from cloudstream.modules import risk_manager


def test_position_size_basic():
    result = risk_manager.position_size(50000, 1, 100, 95, target=115)
    assert result.shares == 100
    assert result.dollar_risk == 500
    assert result.position_value == 10000
    assert result.position_pct_of_account == 20.0
    assert result.reward_risk == 3.0
    assert result.flags == []


def test_position_size_flags_over_leverage_and_low_rr():
    result = risk_manager.position_size(10000, 5, 100, 99, target=101)
    assert any("per-trade" in f for f in result.flags)
    assert result.reward_risk == 1.0
    assert any("risk:reward" in f for f in result.flags)


def test_position_size_zero_stop_distance():
    result = risk_manager.position_size(10000, 1, 100, 100)
    assert result.shares == 0
    assert "stop equals entry" in result.flags[0]


def test_position_size_rejects_bad_inputs():
    with pytest.raises(ValueError):
        risk_manager.position_size(-1, 1, 100, 95)
    with pytest.raises(ValueError):
        risk_manager.position_size(10000, 1, 0, 95)


def test_portfolio_exposure_aggregates_and_flags():
    positions = [
        {"ticker": "AAPL", "entry": 100, "stop": 95, "size": 100},
        {"ticker": "TSLA", "entry": 200, "stop": 190, "size": 50},
    ]
    result = risk_manager.portfolio_exposure(positions, account_size=20000)
    assert result.total_open_risk == 100 * 5 + 50 * 10
    assert result.total_position_value == 100 * 100 + 200 * 50
    assert len(result.per_position) == 2
    # AAPL position value (10000) is 50% of a 20000 account -> over the 25% guideline
    assert any("AAPL" in f for f in result.flags)
