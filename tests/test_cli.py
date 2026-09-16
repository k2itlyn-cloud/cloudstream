from cloudstream.cli import main


def test_charter_check_allowed_returns_zero(capsys):
    code = main([
        "charter", "check", "--side", "buy", "--asset-type", "equity", "--swing",
        "--stop", "95", "--position-value", "5000", "--account", "50000",
    ])
    assert code == 0
    assert "ALLOWED" in capsys.readouterr().out


def test_charter_check_blocked_returns_nonzero(capsys):
    code = main([
        "charter", "check", "--side", "buy", "--asset-type", "option",
        "--position-value", "5000", "--account", "50000",
    ])
    assert code == 1
    out = capsys.readouterr().out
    assert "BLOCKED" in out
    assert "options" in out


def test_journal_decision_rejected(isolated_data_dir, capsys):
    code = main([
        "journal", "decision", "--ticker", "TSLA", "--decision", "rejected",
        "--thesis", "short into earnings", "--red-team-notes", "reward:risk too thin",
    ])
    assert code == 0
    assert "rejected decision" in capsys.readouterr().out


def test_journal_decision_approved_requires_entry_and_stop(isolated_data_dir, capsys):
    code = main([
        "journal", "decision", "--ticker", "NVDA", "--decision", "approved", "--direction", "long",
    ])
    assert code == 1
    assert "Error" in capsys.readouterr().err


def test_coaching_review_and_promote_roundtrip(isolated_data_dir, tmp_path, monkeypatch, capsys):
    main(["journal", "add", "--ticker", "AAPL", "--direction", "long", "--entry", "100", "--stop", "95", "--size", "10"])
    from cloudstream.storage import journal_store
    journal_id = journal_store.list_entries()[0]["id"]

    code = main(["coaching", "review", journal_id, "--grade", "mistake", "--lesson", "chased an extended move"])
    assert code == 0
    assert "Logged review" in capsys.readouterr().out

    playbook = tmp_path / "PLAYBOOK.md"
    playbook.write_text(
        "<!-- cloudstream:banked-lessons:start -->\n_(none yet)_\n<!-- cloudstream:banked-lessons:end -->\n"
    )
    from cloudstream.modules import coaching as coaching_module
    monkeypatch.setattr(coaching_module, "PLAYBOOK_PATH", playbook)

    code = main(["coaching", "promote", "Don't chase extended moves."])
    assert code == 0
    assert "Don't chase extended moves." in playbook.read_text()
