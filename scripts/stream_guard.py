"""T-0268: one answer to "may this Paseo tab be archived?" for STREAM sessions.

A tab that is still `stream_sessions.last_session_id` of its STREAM is the chat the
next ticket of that stream will continue (prompt-cache saving), so NO cleaner may
archive it — the bridge reaper, paseo_archive_idle.ps1 and the dispatcher TAB_GUARD
all ask this module. The only exits are a real expiry: older than STREAM_TTL_HOURS
since the stream last touched it (2 h: past that the server prompt cache is cold, so a clean chat is cheaper), a broken last round (exitN /
blocked / stuck: the next ticket opens a fresh chat for it, so there is nothing to keep warm),
or the owner closing the stream (T-0287 Close-on-Done: `close` below, or a `[CLOSE_STREAM: x]`
ticket). There is NO reuse-count ceiling (T-0286) and no context gate (T-0287): OpenCode
compacts the context itself, so a stream chat is continued for any number of rounds.

Standalone (sqlite3 + stdlib only) so the PowerShell callers can run it in ~50 ms:
    python stream_guard.py --db state.db [--ttl-hours 2] [--max-reuse 0]
prints one `<session_id>\t<last_tid>\t<stream>` line per protected tab, and
    python stream_guard.py close "<stream name>" [--db state.db] [--no-archive]
marks the stream closed and archives its tab at once (frees the RAM), and
    python stream_guard.py expire [--db state.db] [--no-archive]
archives every tab idle past the TTL and clears its warm state (next ticket = clean session).
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

STREAM_TTL_HOURS = 2.0  # 120 min idle: cache is cold after that, a fresh chat is cheaper than waking an old one
STREAM_MAX_REUSE = 0  # 0 = no ceiling (T-0286); pass N>0 only to test a cap
BKK = timezone(timedelta(hours=7))
CLOSED_STATE = "closed"  # owner signed the stream off (T-0287): never protected, never reused
BROKEN_STATES = ("blocked", "stuck", "cancelled", "superseded", CLOSED_STATE)
DEFAULT_DB = Path(__file__).resolve().parents[2] / "runtime" / "aipass_bridge" / "state.db"
TAB_TITLE_SEP = " · "


def tab_title(tid, stream=""):
    """T-0295 · ระบบสะพานและ AI — ticket first so mobile never truncates the code."""
    code = str(tid or "").strip()
    if code.upper().startswith("T-"):
        code = code[2:]
    label = " ".join(str(stream or "").split()).strip()
    return f"T-{code}{TAB_TITLE_SEP}{label}" if label else (f"T-{code}" if code else "")


def tab_tid(name):
    """Ticket id from new `T-XXXX · label` or legacy `AI - ... งานย่อย T-XXXX` names."""
    m = re.search(r"T-(\d{3,})(?!\d)", str(name or ""))
    return m.group(1) if m else None


def is_new_tab_title(name):
    return bool(re.match(r"^\s*T-\d{3,}\s*·", str(name or "")))


def agent_workspace_map(paseo_home=None):
    """{agent id: workspaceId} from ~/.paseo/agents/*/*.json (empty on any problem)."""
    import json
    out = {}
    try:
        for p in (_paseo_home(paseo_home) / "agents").glob("*/*.json"):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            wid = str(data.get("workspaceId") or "")
            if not wid:
                continue
            for aid in (data.get("id"), p.stem):
                if aid:
                    out[str(aid)] = wid
    except Exception:  # noqa: BLE001
        pass
    return out


def is_broken_state(state):
    state = str(state or "").lower()
    return state.startswith("exit") or state in BROKEN_STATES


def _norm_stream(name):
    return " ".join(str(name or "").split())[:48]


def _parse_updated(text):
    """'YYYY-MM-DD HH:MM' (Bangkok) -> epoch seconds, None when unreadable."""
    try:
        return datetime.strptime(str(text).strip()[:16], "%Y-%m-%d %H:%M").replace(tzinfo=BKK).timestamp()
    except (ValueError, TypeError):
        return None


def id_matches(a, b):
    """True when two session ids are the same, or one is an 8+ char prefix of the other."""
    a, b = str(a or "").strip(), str(b or "").strip()
    if not a or not b:
        return False
    if a == b:
        return True
    short, full = (a, b) if len(a) < len(b) else (b, a)
    return len(short) >= 8 and full.startswith(short)


def is_protected(session_id, protected):
    """Look up session_id in a {id: info} map (or set), tolerating short vs full ids."""
    if not session_id or not protected:
        return False
    if session_id in protected:
        return True
    return any(id_matches(session_id, k) for k in protected)


def _paseo_home(paseo_home=None):
    import os
    return Path(paseo_home or os.environ.get("PASEO_HOME") or (Path.home() / ".paseo"))


def workspace_of(session_id, paseo_home=None):
    """workspaceId stored in ~/.paseo/agents/*/<session>.json ('' when unknown). Short ids ok."""
    sid = str(session_id or "").strip()
    if len(sid) < 8:
        return ""
    try:
        for p in (_paseo_home(paseo_home) / "agents").glob(f"*/{sid}*.json"):
            import json
            return str(json.loads(p.read_text(encoding="utf-8")).get("workspaceId") or "")
    except Exception:  # noqa: BLE001 - unreadable store = unknown, never an error
        pass
    return ""


def workspace_archived(workspace_id, paseo_home=None):
    """True only when workspaces.json says that workspace carries an archivedAt stamp."""
    wid = str(workspace_id or "").strip()
    if not wid:
        return False
    try:
        import json
        rows = json.loads((_paseo_home(paseo_home) / "projects" / "workspaces.json").read_text(encoding="utf-8"))
        rows = rows if isinstance(rows, list) else list(rows.get("workspaces", rows).values())
        return any(r.get("workspaceId") == wid and r.get("archivedAt") for r in rows)
    except Exception:  # noqa: BLE001
        return False


def session_tab_hidden(session_id, paseo_home=None):
    """True when the tab's workspace is archived: Paseo hides every agent of an archived
    workspace, so a stream must NOT keep sending its next ticket into such a tab."""
    return workspace_archived(workspace_of(session_id, paseo_home), paseo_home)


def protected_workspaces(protected, paseo_home=None):
    """{workspaceId} owning a protected tab — the workspace cleaner must not archive these."""
    out = set()
    for sid in (protected or {}):
        wid = workspace_of(sid, paseo_home)
        if wid:
            out.add(wid)
    return out


def protected_sessions(db_path, now=None, ttl_hours=STREAM_TTL_HOURS, max_reuse=STREAM_MAX_REUSE):
    """{session_id: {"stream", "tid", "state"}} of every tab no cleaner may close.

    Unreadable db -> {} (cleaners then behave as before; never raises).
    """
    now = time.time() if now is None else now
    out = {}
    try:
        conn = sqlite3.connect(str(Path(db_path)), timeout=5)
        try:
            conn.execute("PRAGMA busy_timeout=5000")
            rows = conn.execute(
                "SELECT stream, last_session_id, last_tid, last_state, reuse_count, updated "
                "FROM stream_sessions WHERE last_session_id IS NOT NULL AND last_session_id != ''"
            ).fetchall()
        finally:
            conn.close()
    except Exception:  # noqa: BLE001 - a broken db must never break a cleaner
        return {}
    for stream, sid, tid, state, count, updated in rows:
        if is_broken_state(state):
            continue  # failed round: never reused, a fresh tab replaces it
        if max_reuse and int(count or 0) >= max_reuse:
            continue  # optional ceiling (off by default)
        stamp = _parse_updated(updated)
        if stamp is not None and now - stamp > ttl_hours * 3600:
            continue  # TTL: nobody touched this stream for hours
        out[sid] = {"stream": stream or "", "tid": str(tid or ""), "state": state or "",
                    "title": tab_title(tid, stream or "")}
    return out


def live_agent_ids():
    """Set of agent ids Paseo still lists (`paseo ls -g --json`), None when Paseo can't be asked."""
    import json
    import shutil
    import subprocess
    exe = shutil.which("paseo")
    if not exe:
        return None
    try:
        r = subprocess.run([exe, "ls", "-g", "--json"], capture_output=True, timeout=30,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            return None
        data = json.loads(r.stdout.decode("utf-8", "replace") or "[]")
        if isinstance(data, dict):
            data = data.get("agents", [])
        return {str(a.get("id") or "") for a in data if isinstance(a, dict) and a.get("id")}
    except Exception:  # noqa: BLE001
        return None


def tab_status(db_path, now=None, live_ids=None):
    """{stream: 'warm' | 'closed'} for the status.md Auto-Stream table (absent = no live tab).

    `live_ids` (agent ids Paseo still lists): a stream whose tab is gone from Paseo is NOT warm,
    even if state.db still names it — the db may lag behind a tab closed by hand or by Paseo.
    """
    out = {}
    for sid, info in protected_sessions(db_path, now=now).items():
        if live_ids is not None and not any(id_matches(sid, k) for k in live_ids):
            out[info["stream"]] = "closed"
        else:
            out[info["stream"]] = "warm"
    try:
        conn = sqlite3.connect(str(Path(db_path)), timeout=5)
        try:
            for stream, state in conn.execute("SELECT stream, last_state FROM stream_sessions"):
                if str(state or "").lower() == CLOSED_STATE:
                    out[stream or ""] = "closed"
        finally:
            conn.close()
    except Exception:  # noqa: BLE001 - status column is cosmetic
        pass
    return out


def _paseo_archive(session_id):
    """`paseo archive <id>` -> True on exit 0. Never raises."""
    import shutil
    import subprocess
    exe = shutil.which("paseo")
    if not exe or not session_id:
        return False
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        r = subprocess.run([exe, "archive", session_id], capture_output=True, timeout=30,
                           creationflags=flags)
        return r.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def close_stream(db_path, stream, archive=True, archive_fn=None, now=None):
    """Close-on-Done: mark STREAM closed in state.db and archive its tab right away.

    -> {"stream", "closed", "session_id", "archived", "reason"}; reason is
    ok | already_closed | no_stream | no_db. Never raises; idempotent (a second close
    does not archive again). Streams that were never closed stay protected up to the TTL.
    """
    name = _norm_stream(stream)
    res = {"stream": name, "closed": False, "session_id": "", "archived": False, "reason": "no_stream"}
    if not name:
        return res
    stamp = datetime.fromtimestamp(time.time() if now is None else now, BKK).strftime("%Y-%m-%d %H:%M")
    try:
        conn = sqlite3.connect(str(Path(db_path)), timeout=5)
    except Exception:  # noqa: BLE001
        res["reason"] = "no_db"
        return res
    try:
        conn.execute("PRAGMA busy_timeout=5000")
        rows = conn.execute("SELECT stream, last_session_id, last_state FROM stream_sessions").fetchall()
        hit = next((r for r in rows if _norm_stream(r[0]) == name), None) or             next((r for r in rows if _norm_stream(r[0]).lower() == name.lower()), None)
        if not hit:
            return res
        res["stream"], res["session_id"] = hit[0], str(hit[1] or "")
        if str(hit[2] or "").lower() == CLOSED_STATE:
            res.update(closed=True, reason="already_closed")
            return res
        with conn:
            conn.execute("UPDATE stream_sessions SET last_state=?, updated=? WHERE stream=?",
                         (CLOSED_STATE, stamp, hit[0]))
        res.update(closed=True, reason="ok")
    except Exception:  # noqa: BLE001 - a broken db must never crash the caller
        res["reason"] = "no_db"
        return res
    finally:
        conn.close()
    if archive and res["session_id"]:
        try:
            out = (archive_fn or _paseo_archive)(res["session_id"])
            res["archived"] = out is not False
        except Exception:  # noqa: BLE001
            res["archived"] = False
    return res


def expire_stale(db_path, now=None, ttl_hours=STREAM_TTL_HOURS, archive=True, archive_fn=None):
    """Idle past the TTL: archive the stream tab and clear its warm state in state.db.

    -> list of {"stream", "session_id", "archived"}. The next ticket of that stream finds no
    session and opens a clean one (never `paseo send` into an expired/closed agent). Never raises.
    """
    now = time.time() if now is None else now
    done = []
    try:
        conn = sqlite3.connect(str(Path(db_path)), timeout=5)
    except Exception:  # noqa: BLE001
        return done
    try:
        conn.execute("PRAGMA busy_timeout=5000")
        rows = conn.execute(
            "SELECT stream, last_session_id, last_state, updated FROM stream_sessions "
            "WHERE last_session_id IS NOT NULL AND last_session_id != ''").fetchall()
        for stream, sid, state, updated in rows:
            if str(state or "").lower() == CLOSED_STATE:
                continue
            stamp = _parse_updated(updated)
            if stamp is None or now - stamp <= ttl_hours * 3600:
                continue
            ok = False
            if archive:
                try:
                    ok = (archive_fn or _paseo_archive)(sid) is not False
                except Exception:  # noqa: BLE001
                    ok = False
            with conn:
                conn.execute("UPDATE stream_sessions SET last_session_id='' WHERE stream=?", (stream,))
            done.append({"stream": stream or "", "session_id": sid, "archived": ok})
    except Exception:  # noqa: BLE001
        pass
    finally:
        conn.close()
    return done


def _expire_cli(argv):
    ap = argparse.ArgumentParser(prog="stream_guard.py expire", description="archive stream tabs idle past the TTL")
    ap.add_argument("--db", default=str(DEFAULT_DB))
    ap.add_argument("--ttl-hours", type=float, default=STREAM_TTL_HOURS)
    ap.add_argument("--no-archive", action="store_true")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    for r in expire_stale(a.db, ttl_hours=a.ttl_hours, archive=not a.no_archive):
        print(f"EXPIRED stream={r['stream']!r} session={r['session_id']} archived={int(r['archived'])}")
    return 0


def _close_cli(argv):
    ap = argparse.ArgumentParser(prog="stream_guard.py close", description="close a STREAM + archive its tab")
    ap.add_argument("stream")
    ap.add_argument("--db", default=str(DEFAULT_DB))
    ap.add_argument("--no-archive", action="store_true")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # Thai stream names on a cp874 console
    except Exception:  # noqa: BLE001
        pass
    res = close_stream(a.db, a.stream, archive=not a.no_archive)
    print(f"CLOSE_STREAM stream={res['stream']!r} reason={res['reason']} "
          f"session={res['session_id'] or '-'} archived={int(res['archived'])}")
    return 0 if res["closed"] else 1


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "close":
        return _close_cli(argv[1:])
    if argv and argv[0] == "expire":
        return _expire_cli(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db")
    ap.add_argument("--ttl-hours", type=float, default=STREAM_TTL_HOURS)
    ap.add_argument("--max-reuse", type=int, default=STREAM_MAX_REUSE)
    ap.add_argument("--workspaces", action="store_true",
                    help="print the workspace id of each protected tab instead of the tabs")
    ap.add_argument("--hidden", metavar="SESSION", help="print 1 if SESSION's workspace is archived, else 0")
    ap.add_argument("--workspace-map", action="store_true",
                    help="print <agent id>\\t<workspaceId> from the Paseo agent store")
    ap.add_argument("--paseo-home")
    a = ap.parse_args(argv)
    if a.hidden:
        print(1 if session_tab_hidden(a.hidden, a.paseo_home) else 0)
        return 0
    if a.workspace_map:
        for aid, wid in agent_workspace_map(a.paseo_home).items():
            print(f"{aid}\t{wid}")
        return 0
    if not a.db:
        ap.error("--db is required")
    prot = protected_sessions(a.db, ttl_hours=a.ttl_hours, max_reuse=a.max_reuse)
    if a.workspaces:
        for wid in sorted(protected_workspaces(prot, a.paseo_home)):
            print(wid)
        return 0
    for sid, info in prot.items():
        print(f"{sid}\t{info['tid']}\t{info['stream']}")
    return 0


def sweep_closed_stream_tabs(db_path, archive_fn=None, live_ids=None):
    """T-0308: archive Paseo tabs still listed for streams marked closed in state.db."""
    if live_ids is None:
        live_ids = live_agent_ids()
    if not live_ids:
        return []
    try:
        conn = sqlite3.connect(str(Path(db_path)), timeout=5)
        try:
            rows = conn.execute(
                "SELECT stream, last_session_id FROM stream_sessions WHERE lower(last_state)='closed'"
            ).fetchall()
        finally:
            conn.close()
    except Exception:  # noqa: BLE001
        return []
    arch = archive_fn or _paseo_archive
    done = []
    for _stream, sid in rows:
        sid = str(sid or "").strip()
        if not sid or not any(id_matches(sid, live) for live in live_ids):
            continue
        try:
            out = arch(sid)
        except Exception:  # noqa: BLE001
            out = False
        if out is not False:
            done.append(sid)
    return done


if __name__ == "__main__":
    raise SystemExit(main())
