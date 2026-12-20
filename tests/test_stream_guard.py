"""Tests for v0.8 warm stream guard (TTL 2h, Close-on-Done, T-0308 tab sweep)."""
import sqlite3
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import stream_guard as sg  # noqa: E402

BKK = timezone(timedelta(hours=7))
SCHEMA = (
    "CREATE TABLE stream_sessions (stream TEXT PRIMARY KEY, last_session_id TEXT, "
    "last_tid TEXT, last_state TEXT, reuse_count INTEGER NOT NULL DEFAULT 0, updated TEXT)"
)


def _ago(hours):
    return (datetime.now(BKK) - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M")


def _db(tmp_path, rows):
    db = tmp_path / "state.db"
    conn = sqlite3.connect(str(db))
    conn.execute(SCHEMA)
    for r in rows:
        conn.execute("INSERT INTO stream_sessions VALUES (?,?,?,?,?,?)", r)
    conn.commit()
    conn.close()
    return db


def test_ttl_is_two_hours_and_closed_is_never_protected(tmp_path):
    assert sg.STREAM_TTL_HOURS == 2.0
    db = _db(tmp_path, [
        ("สตรีมอุ่น", "sid-1h", "0001", "done", 12, _ago(1.9)),
        ("สตรีมเก่า", "sid-3h", "0002", "done", 0, _ago(2.1)),
        ("สตรีมปิด", "sid-closed", "0003", "closed", 0, _ago(0.5)),
    ])
    assert set(sg.protected_sessions(db)) == {"sid-1h"}


def test_close_stream_marks_closed_archives_and_is_idempotent(tmp_path):
    db = _db(tmp_path, [("สตรีม A", "sid-a", "0001", "done", 7, _ago(1)),
                        ("สตรีม B", "sid-b", "0002", "done", 0, _ago(1))])
    archived = []
    res = sg.close_stream(db, "สตรีม A", archive_fn=lambda sid: archived.append(sid) or True)
    assert res == {"stream": "สตรีม A", "closed": True, "session_id": "sid-a",
                   "archived": True, "reason": "ok"}
    assert archived == ["sid-a"]
    res2 = sg.close_stream(db, "สตรีม A", archive_fn=lambda sid: archived.append(sid) or True)
    assert res2["reason"] == "already_closed" and archived == ["sid-a"]
    assert set(sg.protected_sessions(db)) == {"sid-b"}
    assert sg.close_stream(db, "ไม่มีสตรีม", archive_fn=lambda sid: True)["reason"] == "no_stream"


def test_expire_stale_archives_and_clears_warm_state(tmp_path):
    db = _db(tmp_path, [("อุ่น", "sid-1h", "0001", "done", 3, _ago(1)),
                        ("เก่า", "sid-3h", "0002", "done", 3, _ago(3))])
    gone = []
    res = sg.expire_stale(db, now=time.time(), archive_fn=lambda sid: gone.append(sid) or True)
    assert [r["session_id"] for r in res] == ["sid-3h"] and gone == ["sid-3h"]


def test_tab_title_is_ticket_first(tmp_path):
    assert sg.tab_title("0308", "รีโป GitHub") == "T-0308 · รีโป GitHub"
    assert sg.tab_tid("T-0308 · รีโป GitHub") == "0308"


def test_sweep_closed_stream_tabs_only_hides_closed_live_tabs(tmp_path):
    db = _db(tmp_path, [
        ("ปิดแล้ว", "sid-closed", "0301", "closed", 1, _ago(1)),
        ("ยังอุ่น", "sid-warm", "0307", "done", 3, _ago(1)),
    ])
    archived = []
    done = sg.sweep_closed_stream_tabs(
        db, archive_fn=lambda sid: archived.append(sid) or None,
        live_ids={"sid-closed", "sid-warm"})
    assert done == ["sid-closed"] and archived == ["sid-closed"]
    assert sg.sweep_closed_stream_tabs(db, archive_fn=lambda sid: archived.append(sid),
                                       live_ids=set()) == []
    assert archived == ["sid-closed"]


def test_sweep_tolerates_missing_db(tmp_path):
    assert sg.sweep_closed_stream_tabs(tmp_path / "nope.db", live_ids={"sid-x"}) == []
