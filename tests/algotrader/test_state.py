from datetime import date

from algotrader import state


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "state.json"
    s = state.EngineState(day_start_equity=100_000, orders_today=3)
    state.save(s, path)

    loaded = state.load(path)
    assert loaded.day_start_equity == 100_000
    assert loaded.orders_today == 3


def test_load_missing_file_returns_defaults(tmp_path):
    loaded = state.load(tmp_path / "does_not_exist.json")
    assert loaded.orders_today == 0
    assert loaded.halted is False


def test_roll_to_new_day_resets_counters():
    s = state.EngineState(trading_date="2020-01-01", orders_today=5, halted=True, halt_reason="x")
    rolled = s.roll_to_new_day_if_needed(current_equity=50_000)
    assert rolled is True
    assert s.trading_date == date.today().isoformat()
    assert s.orders_today == 0
    assert s.halted is False
    assert s.day_start_equity == 50_000


def test_roll_to_new_day_noop_same_day():
    s = state.EngineState(trading_date=date.today().isoformat(), orders_today=5)
    rolled = s.roll_to_new_day_if_needed(current_equity=50_000)
    assert rolled is False
    assert s.orders_today == 5


def test_note_order_resets_per_minute_counter():
    s = state.EngineState()
    s.note_order("2024-01-02T14:30")
    s.note_order("2024-01-02T14:30")
    assert s.orders_this_minute == 2
    assert s.orders_today == 2

    s.note_order("2024-01-02T14:31")
    assert s.orders_this_minute == 1
    assert s.orders_today == 3


def test_record_error_trips_halt_at_threshold():
    s = state.EngineState()
    tripped = [s.record_error(max_consecutive=3) for _ in range(3)]
    assert tripped == [False, False, True]
    assert s.halted is True
    assert "3 consecutive errors" in s.halt_reason


def test_record_success_resets_error_count():
    s = state.EngineState(consecutive_errors=2)
    s.record_success()
    assert s.consecutive_errors == 0
