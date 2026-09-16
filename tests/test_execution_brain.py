from cloudstream.modules import execution_brain as eb
from cloudstream.storage import journal_store


def _plan(**overrides):
    defaults = dict(
        ticker="nvda", direction="long", entry=120, stop=112, target=145,
        size=50, rationale="pullback to support",
    )
    defaults.update(overrides)
    return eb.TradePlan(**defaults)


def test_build_checklist_mentions_key_fields():
    text = eb.build_checklist(_plan())
    assert "NVDA" in text
    assert "120" in text and "112" in text and "145" in text
    assert "SIMULATED" in text  # never claims to place a real order


def test_build_checklist_omits_target_step_when_no_target():
    text = eb.build_checklist(_plan(target=None))
    assert "take-profit" not in text


def test_simulate_execution_writes_paper_order_and_journal_entry(isolated_data_dir):
    plan = _plan()
    result = eb.simulate_execution(plan)

    assert result["paper_order"]["status"] == "SIMULATED_FILLED"
    assert result["paper_order"]["ticker"] == "NVDA"

    journal_entry = journal_store.get(result["journal_entry"]["id"])
    assert journal_entry is not None
    assert journal_entry["source"] == "checklist"
    assert journal_entry["status"] == "open"
