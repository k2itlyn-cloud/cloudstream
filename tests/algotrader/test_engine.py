from collections import deque

from algotrader.broker.paper import PaperBroker
from algotrader.data_feed.base import DataFeed
from algotrader.engine import TradingEngine
from algotrader.risk import RiskConfig, RiskManager
from algotrader.strategy.moving_average import MovingAverageCrossoverStrategy


class ScriptedDataFeed(DataFeed):
    """Serves one additional bar per call, simulating a new 1-minute bar
    arriving each tick, without needing real time to pass in the test."""

    def __init__(self, bars: list):
        self.bars = bars
        self.cursor = 0

    def advance(self) -> None:
        self.cursor = min(self.cursor + 1, len(self.bars))

    def get_recent_bars(self, symbol: str, limit: int) -> list:
        return self.bars[max(0, self.cursor - limit): self.cursor]


def _build_engine(bars, seed_bars, tmp_path):
    strategy = MovingAverageCrossoverStrategy(fast_period=5, slow_period=20)
    risk_manager = RiskManager(
        RiskConfig(risk_per_trade_pct=1.0, max_position_pct=10.0, stop_loss_pct=0.5, take_profit_pct=1.0)
    )
    broker = PaperBroker(starting_cash=100_000)
    feed = ScriptedDataFeed(bars)

    engine = TradingEngine(
        symbols=["TEST"], strategy=strategy, risk_manager=risk_manager, broker=broker, data_feed=feed,
        state_path=tmp_path / "state.json", kill_switch_path=tmp_path / "STOP",
    )
    engine.history["TEST"] = deque(seed_bars, maxlen=strategy.required_history() + 50)
    engine.state.day_start_equity = 100_000
    return engine, feed, broker


def test_engine_enters_and_eventually_exits_a_position(bar_factory, tmp_path):
    closes = [100] * 20 + [100 + i for i in range(1, 16)] + [115 - i for i in range(1, 16)]
    bars = bar_factory("TEST", closes)
    seed_bars, remaining = bars[:20], bars[20:]

    engine, feed, broker = _build_engine(bars, seed_bars, tmp_path)

    entered = False
    for _ in remaining:
        feed.advance()
        engine.process_tick()
        if "TEST" in engine.positions:
            entered = True

    assert entered, "expected the golden cross to open a position at some point"
    assert "TEST" not in engine.positions, "position should have closed via exit signal or bracket order"
    assert broker.get_account().equity != 100_000
    assert engine.state.orders_today >= 2


def test_engine_never_double_enters_while_position_open(bar_factory, tmp_path):
    closes = [100] * 20 + [101] * 30  # cross once, then flat - only one entry should ever happen
    bars = bar_factory("TEST", closes)
    seed_bars, remaining = bars[:20], bars[20:]

    engine, feed, broker = _build_engine(bars, seed_bars, tmp_path)

    for _ in remaining:
        feed.advance()
        engine.process_tick()

    assert engine.state.orders_today <= 1


def test_engine_respects_daily_loss_circuit_breaker(bar_factory, tmp_path):
    closes = [100] * 20 + [100 + i for i in range(1, 5)]
    bars = bar_factory("TEST", closes)
    seed_bars, remaining = bars[:20], bars[20:]

    engine, feed, broker = _build_engine(bars, seed_bars, tmp_path)
    engine.state.halted = True
    engine.state.halt_reason = "test-forced-halt"

    for _ in remaining:
        feed.advance()
        engine.process_tick()

    assert "TEST" not in engine.positions
    assert engine.state.orders_today == 0
