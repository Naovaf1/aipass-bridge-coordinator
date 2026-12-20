import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import ai_bridge_coordinator as coord  # noqa: E402
import single_flight  # noqa: E402
from test_coordinator import _cfg, _worker  # noqa: E402


def test_second_acquire_for_same_ticket_is_refused(tmp_path):
    assert single_flight.acquire(tmp_path, "T-0325")
    assert not single_flight.acquire(tmp_path, "T-0325")
    assert single_flight.holder(tmp_path, "T-0325") == os.getpid()
    assert single_flight.acquire(tmp_path, "T-0326"), "another ticket is never blocked"
    single_flight.release(tmp_path, "T-0325")
    assert single_flight.acquire(tmp_path, "T-0325")


def test_dead_owner_lock_is_taken_over(tmp_path):
    (tmp_path / "T-0325.lock").write_text("999999 2026-12-20T20:00:00", encoding="utf-8")
    assert single_flight.holder(tmp_path, "T-0325", alive=lambda p: False) == 0
    assert single_flight.acquire(tmp_path, "T-0325", alive=lambda p: False)
    (tmp_path / "T-0326.lock").write_text("garbage", encoding="utf-8")
    assert single_flight.acquire(tmp_path, "T-0326")


def test_worker_is_not_started_twice_for_one_ticket():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        cfg = _cfg(tmp_path, _worker(tmp_path))
        inbox = tmp_path / "inbox"
        inbox.mkdir(parents=True)
        task = inbox / "T-0325_repack.md"
        task.write_text("งานสะอาด ภาษาไทย", encoding="utf-8")
        work_root = tmp_path / "working"
        assert single_flight.acquire(work_root / ".locks", "T-0325_repack")  # a live worker owns it

        res = coord._run_worker(task, cfg, work_root, tmp_path / "outbox")

        assert res["status"] == "skipped_duplicate_inflight", res
        assert task.exists(), "the ticket stays in inbox for the next scan"
        assert not (work_root / "T-0325_repack").exists(), "no second worker directory was opened"


def test_lock_is_released_after_the_worker_finishes():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        cfg = _cfg(tmp_path, _worker(tmp_path))
        inbox = tmp_path / "inbox"
        inbox.mkdir(parents=True)
        (inbox / "clean.md").write_text("งานสะอาด ภาษาไทย ✨", encoding="utf-8")

        summary = coord.scan_once(cfg)

        assert summary["accepted"] == ["clean.md"], summary
        assert single_flight.holder(tmp_path / "working" / ".locks", "clean") == 0
