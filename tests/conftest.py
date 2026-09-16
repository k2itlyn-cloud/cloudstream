import pytest

from cloudstream import config


@pytest.fixture
def isolated_data_dir(tmp_path, monkeypatch):
    """Point the journal/paper-order stores at a throwaway directory."""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "JOURNAL_PATH", tmp_path / "journal.json")
    monkeypatch.setattr(config, "PAPER_ORDERS_PATH", tmp_path / "paper_orders.json")
    return tmp_path
