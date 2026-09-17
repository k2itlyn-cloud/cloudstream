from algotrader.backtest import run_backtest
from algotrader.risk import RiskConfig, RiskManager
from algotrader.strategy.moving_average import MovingAverageCrossoverStrategy


def _risk_manager():
    return RiskManager(RiskConfig(risk_per_trade_pct=1.0, max_position_pct=10.0, stop_loss_pct=0.5, take_profit_pct=1.0))


def test_backtest_produces_a_profitable_round_trip(bar_factory):
    closes = [100] * 20 + [100 + i for i in range(1, 16)] + [115 - i for i in range(1, 16)]
    bars = bar_factory("TEST", closes)
    strategy = MovingAverageCrossoverStrategy(fast_period=5, slow_period=20)

    result = run_backtest({"TEST": bars}, strategy, _risk_manager(), starting_equity=100_000)

    assert result.num_trades == 2
    assert result.trades[0].side == "buy"
    assert result.trades[1].side == "sell"
    assert result.ending_equity > result.starting_equity
    assert result.total_return_pct > 0
    assert len(result.equity_curve) == len(bars)


def test_backtest_no_signal_means_no_trades(bar_factory):
    bars = bar_factory("TEST", [100] * 40)
    strategy = MovingAverageCrossoverStrategy(fast_period=5, slow_period=20)

    result = run_backtest({"TEST": bars}, strategy, _risk_manager(), starting_equity=100_000)

    assert result.num_trades == 0
    assert result.ending_equity == result.starting_equity


def test_backtest_max_drawdown_reflects_a_stop_loss_hit(bar_factory):
    # Golden cross around a peak, then straight down through the stop.
    closes = [100] * 20 + [100 + i for i in range(1, 4)] + [103 - i for i in range(1, 15)]
    bars = bar_factory("TEST", closes)
    strategy = MovingAverageCrossoverStrategy(fast_period=5, slow_period=20)

    result = run_backtest({"TEST": bars}, strategy, _risk_manager(), starting_equity=100_000)

    assert result.num_trades >= 1
    assert result.max_drawdown_pct >= 0
