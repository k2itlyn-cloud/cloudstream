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
