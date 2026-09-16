from scripts import heartbeat, lock


def test_lock_acquire_then_blocks_second_acquire(tmp_path, monkeypatch):
    monkeypatch.setattr(lock, "LOCK_DIR", tmp_path)
    assert lock.acquire("trading_loop") is True
    assert lock.acquire("trading_loop") is False  # already held, not stale


def test_lock_release_allows_reacquire(tmp_path, monkeypatch):
    monkeypatch.setattr(lock, "LOCK_DIR", tmp_path)
    assert lock.acquire("trading_loop") is True
    lock.release("trading_loop")
    assert lock.acquire("trading_loop") is True


def test_lock_stale_lock_is_taken_over(tmp_path, monkeypatch):
    monkeypatch.setattr(lock, "LOCK_DIR", tmp_path)
    assert lock.acquire("trading_loop", stale_timeout=0) is True
    # stale_timeout=0 means any existing lock (age >= 0) is immediately stale
    assert lock.acquire("trading_loop", stale_timeout=0) is True


def test_lock_release_missing_lock_is_a_noop(tmp_path, monkeypatch):
    monkeypatch.setattr(lock, "LOCK_DIR", tmp_path)
    lock.release("never_acquired")  # must not raise


def test_lock_cli_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(lock, "LOCK_DIR", tmp_path)
    assert lock.main(["acquire", "loop"]) == 0
    assert lock.main(["acquire", "loop"]) == 1
    assert lock.main(["release", "loop"]) == 0
    assert lock.main(["acquire", "loop"]) == 0


def test_heartbeat_noop_success_when_unconfigured(monkeypatch):
    monkeypatch.delenv("CLOUDSTREAM_HEALTHCHECK_URL", raising=False)
    assert heartbeat.ping() is True
    assert heartbeat.ping("start") is True
    assert heartbeat.main([]) == 0
    assert heartbeat.main(["start"]) == 0
