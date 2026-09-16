import pytest

from cloudstream.modules import coaching
from cloudstream.storage import journal_store


def test_unreviewed_entries_excludes_already_graded(isolated_data_dir):
    e1 = journal_store.add(ticker="aapl", direction="long", entry=100, stop=95, size=10)
    e2 = journal_store.add(ticker="tsla", direction="short", entry=200, stop=210, size=5)

    assert {e["id"] for e in coaching.unreviewed_entries()} == {e1["id"], e2["id"]}

    coaching.log_review(e1["id"], grade="good", lesson="let winners run")
    assert {e["id"] for e in coaching.unreviewed_entries()} == {e2["id"]}


def test_log_review_rejects_unknown_journal_id(isolated_data_dir):
    with pytest.raises(KeyError):
        coaching.log_review("does-not-exist", grade="good")


def test_log_review_validates_grade(isolated_data_dir):
    e1 = journal_store.add(ticker="aapl", direction="long", entry=100, stop=95, size=10)
    with pytest.raises(ValueError):
        coaching.log_review(e1["id"], grade="amazing")


def test_compute_facts_skips_rejections():
    rejected = {"decision": "rejected", "ticker": "aapl"}
    assert coaching.compute_facts(rejected) == {}


def test_compute_facts_uses_realized_pnl_for_closed_trades(isolated_data_dir):
    e1 = journal_store.add(ticker="aapl", direction="long", entry=100, stop=95, size=10)
    closed = journal_store.close(e1["id"], exit_price=110)
    facts = coaching.compute_facts(closed)
    assert facts["realized_pnl"] == 100
    assert facts["exit_price"] == 110


def test_promote_lesson_appends_between_markers(tmp_path, isolated_data_dir):
    playbook = tmp_path / "PLAYBOOK.md"
    playbook.write_text(
        "# Playbook\n\n"
        "<!-- cloudstream:banked-lessons:start -->\n"
        "_(none yet - lessons appear here as the coaching review promotes them)_\n"
        "<!-- cloudstream:banked-lessons:end -->\n"
    )

    e1 = journal_store.add(ticker="aapl", direction="long", entry=100, stop=95, size=10)
    review = coaching.log_review(e1["id"], grade="mistake", lesson="don't chase extended breakouts")

    coaching.promote_lesson(
        "Don't chase a breakout more than 2 ATR above the trigger level.",
        review_id=review["id"],
        playbook_path=playbook,
    )

    text = playbook.read_text()
    assert "none yet" not in text
    assert "Don't chase a breakout" in text
    assert text.index("cloudstream:banked-lessons:start") < text.index("Don't chase a breakout")
    assert text.index("Don't chase a breakout") < text.index("cloudstream:banked-lessons:end")


def test_promote_lesson_appends_a_second_lesson_without_clobbering_the_first(tmp_path, isolated_data_dir):
    playbook = tmp_path / "PLAYBOOK.md"
    playbook.write_text(
        "<!-- cloudstream:banked-lessons:start -->\n"
        "_(none yet)_\n"
        "<!-- cloudstream:banked-lessons:end -->\n"
    )
    coaching.promote_lesson("Lesson one.", playbook_path=playbook)
    coaching.promote_lesson("Lesson two.", playbook_path=playbook)

    text = playbook.read_text()
    assert "Lesson one." in text
    assert "Lesson two." in text


def test_promote_lesson_requires_markers(tmp_path):
    playbook = tmp_path / "PLAYBOOK.md"
    playbook.write_text("# Playbook\n\nno markers here\n")
    with pytest.raises(ValueError):
        coaching.promote_lesson("some lesson", playbook_path=playbook)
