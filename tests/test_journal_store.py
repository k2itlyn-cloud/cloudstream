import pytest

from cloudstream.storage import journal_store


def test_add_and_get(isolated_data_dir):
    entry = journal_store.add(ticker="aapl", direction="long", entry=100, stop=95, target=110, size=10)
    assert entry["ticker"] == "AAPL"
    assert entry["status"] == "open"
    fetched = journal_store.get(entry["id"])
    assert fetched == entry


def test_add_rejects_bad_direction(isolated_data_dir):
    with pytest.raises(ValueError):
        journal_store.add(ticker="aapl", direction="sideways", entry=100, stop=95)


def test_close_computes_pnl_for_long_and_short(isolated_data_dir):
    long_entry = journal_store.add(ticker="aapl", direction="long", entry=100, stop=95, size=10)
    closed = journal_store.close(long_entry["id"], exit_price=110)
    assert closed["pnl"] == 100  # (110-100)*10
    assert closed["status"] == "closed"

    short_entry = journal_store.add(ticker="tsla", direction="short", entry=200, stop=210, size=5)
    closed_short = journal_store.close(short_entry["id"], exit_price=190)
    assert closed_short["pnl"] == 50  # (200-190)*5 for a short


def test_close_twice_raises(isolated_data_dir):
    entry = journal_store.add(ticker="aapl", direction="long", entry=100, stop=95, size=10)
    journal_store.close(entry["id"], exit_price=105)
    with pytest.raises(ValueError):
        journal_store.close(entry["id"], exit_price=106)


def test_close_missing_id_raises(isolated_data_dir):
    with pytest.raises(KeyError):
        journal_store.close("does-not-exist", exit_price=100)


def test_list_entries_filters_by_status(isolated_data_dir):
    e1 = journal_store.add(ticker="aapl", direction="long", entry=100, stop=95, size=10)
    journal_store.add(ticker="tsla", direction="short", entry=200, stop=210, size=5)
    journal_store.close(e1["id"], exit_price=105)

    assert len(journal_store.list_entries(status="open")) == 1
    assert len(journal_store.list_entries(status="closed")) == 1
    assert len(journal_store.list_entries()) == 2


def test_log_decision_approved_requires_direction_entry_stop(isolated_data_dir):
    entry = journal_store.log_decision(
        ticker="aapl", decision="approved", direction="long", entry=100, stop=95,
        target=115, size=10, thesis="breakout retest",
    )
    assert entry["decision"] == "approved"
    assert entry["status"] == "open"

    with pytest.raises(ValueError):
        journal_store.log_decision(ticker="aapl", decision="approved")


def test_log_decision_rejected_does_not_require_a_position(isolated_data_dir):
    entry = journal_store.log_decision(
        ticker="tsla", decision="rejected",
        thesis="wanted to short into earnings",
        research_notes="RSI oversold, but earnings in 2 days",
        red_team_notes="reward/risk too thin given IV crush risk",
        decision_reasoning="charter emergency-stop gate: VIX above threshold",
    )
    assert entry["status"] == "rejected"
    assert entry["decision"] == "rejected"
    assert entry["entry"] is None
    # rejections show up in the journal alongside fills
    assert journal_store.get(entry["id"]) is not None


def test_log_decision_overridden_links_back_to_the_original_call(isolated_data_dir):
    rejection = journal_store.log_decision(
        ticker="nvda", decision="rejected", thesis="morning call: skip, too extended",
    )
    override = journal_store.log_decision(
        ticker="nvda", decision="overridden", direction="long", entry=120, stop=112,
        overrides_id=rejection["id"],
        decision_reasoning="overrode the morning rejection - red-team later graded this a mistake",
    )
    assert override["overrides_id"] == rejection["id"]
    assert override["status"] == "open"


def test_log_decision_rejects_bad_decision_value(isolated_data_dir):
    with pytest.raises(ValueError):
        journal_store.log_decision(ticker="aapl", decision="maybe")
