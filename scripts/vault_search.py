#!/usr/bin/env python3
"""vault_search.py — local-first SQLite hybrid note search (FTS5 + trigram + RRF).

Public, path-sanitised copy of a real Obsidian vault search module. Indexes only
Markdown files under ``raw/``, ``archive/Daily/``, ``wiki/`` and a projects folder
into ``.system/runtime/vault_search/index.db`` (WAL mode). Source notes are opened
read-only; they are never modified. Pass ``--vault`` to point at your own vault.

- Incremental: a file is re-read only when its mtime or size changed.
- Skips ``*.sync-conflict*`` files and any hidden (dot) folder.
- English + Thai via FTS5; when FTS5 finds nothing (contiguous Thai text has no
  word boundaries for the unicode61 tokenizer) it falls back to the trigram index
  then a LIKE scan.
- Multi-word queries use AND across a file: every word must appear in the same
  note, not on the same line. The words may sit far apart in that note.
- Three channels (exact, fuzzy title/heading, synonyms) fused with Reciprocal
  Rank Fusion for sub-0.1 s search on a personal vault, no vector DB required.

CLI
    python scripts/vault_search.py คำค้น --limit 10 --vault .
    python scripts/vault_search.py --index-only --vault .   # build / update only
    python scripts/vault_search.py --rebuild --vault .      # drop and rebuild
    python scripts/vault_search.py portfolio --json --vault .  # machine readable

Only the Python standard library (sqlite3) is used — no AI models, no heavy deps.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path, PurePosixPath

ROOTS = ("raw", "archive/Daily", "wiki", "งานที่ทำอยู่")
DB_REL = Path(".system") / "runtime" / "vault_search" / "index.db"
SYNC_CONFLICT_MARK = ".sync-conflict"
THAI_RE = re.compile(r"[\u0e00-\u0e7f]")

# Channel 3: bilingual Thai/English synonyms for the vault's main work areas.
SYNONYM_GROUPS = (
    ("ขดลวด-เยื้องศูนย์", "ขดลวดเยื้องศูนย์", "coil-misalignment",
     "coil misalignment", "misalignment", "eccentricity", "เยื้องศูนย์"),
    ("สะพาน-ใบงาน", "สะพานใบงาน", "bridge-task", "bridge task", "aipass", "ใบงาน"),
    ("พอร์ต-หุ้น", "พอร์ตหุ้น", "portfolio-holdings", "portfolio",
     "holdings", "พอร์ตการลงทุน", "หุ้น"),
    ("รายจ่าย", "ค่าใช้จ่าย", "expense", "expenses"),
    ("ประชุม", "meeting", "meetings"),
)

RRF_K = 60
CHANNEL_WEIGHTS = (1.0, 0.85, 0.75)  # direct, synonyms, fuzzy title/heading
FUZZY_MIN_RATIO = 0.72
_TITLE_CACHE: dict[str, tuple] = {}


def _norm(text: str) -> str:
    """Casefold and drop separators so ``coil-misalignment`` == ``coil misalignment``."""
    return re.sub(r"[^\w]+", "", text.casefold())


def _bigrams(text: str) -> set[str]:
    return _grams(text, 2)


def _grams(text: str, n: int) -> set[str]:
    if len(text) < n:
        return {text}
    return {text[i:i + n] for i in range(len(text) - n + 1)}


def _synonym_expansions(query: str) -> list[str]:
    qn = _norm(query)
    if not qn:
        return []
    candidates: list[tuple[str, str]] = []
    for group in SYNONYM_GROUPS:
        norms = [_norm(term) for term in group]
        if not any(len(n) >= 2 and (n in qn or qn in n) for n in norms):
            continue
        for term in group:
            n = _norm(term)
            if n and n != qn:
                candidates.append((n, term))
    # Keep the shortest representative so one LIKE scan covers longer variants.
    candidates.sort(key=lambda item: (len(item[0]), item[0]))
    kept: list[tuple[str, str]] = []
    for n, term in candidates:
        if any(kn == n or kn in n for kn, _ in kept):
            continue
        kept.append((n, term))
    return [term for _, term in kept][:12]

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS files(
    path  TEXT PRIMARY KEY,
    mtime REAL NOT NULL,
    size  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS lines(
    id     INTEGER PRIMARY KEY,
    path   TEXT NOT NULL,
    lineno INTEGER NOT NULL,
    text   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS lines_path ON lines(path);
CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(
    text, content='lines', content_rowid='id', tokenize='unicode61'
);
CREATE TRIGGER IF NOT EXISTS lines_ai AFTER INSERT ON lines BEGIN
    INSERT INTO fts(rowid, text) VALUES (new.id, new.text);
END;
CREATE TRIGGER IF NOT EXISTS lines_ad AFTER DELETE ON lines BEGIN
    INSERT INTO fts(fts, rowid, text) VALUES ('delete', old.id, old.text);
END;
CREATE TRIGGER IF NOT EXISTS lines_au AFTER UPDATE ON lines BEGIN
    INSERT INTO fts(fts, rowid, text) VALUES ('delete', old.id, old.text);
    INSERT INTO fts(rowid, text) VALUES (new.id, new.text);
END;
CREATE VIRTUAL TABLE IF NOT EXISTS fts_tri USING fts5(
    text, content='lines', content_rowid='id', tokenize='trigram'
);
CREATE TRIGGER IF NOT EXISTS lines_tri_ai AFTER INSERT ON lines BEGIN
    INSERT INTO fts_tri(rowid, text) VALUES (new.id, new.text);
END;
CREATE TRIGGER IF NOT EXISTS lines_tri_ad AFTER DELETE ON lines BEGIN
    INSERT INTO fts_tri(fts_tri, rowid, text) VALUES ('delete', old.id, old.text);
END;
CREATE TRIGGER IF NOT EXISTS lines_tri_au AFTER UPDATE ON lines BEGIN
    INSERT INTO fts_tri(fts_tri, rowid, text) VALUES ('delete', old.id, old.text);
    INSERT INTO fts_tri(rowid, text) VALUES (new.id, new.text);
END;
"""


def default_vault_root() -> Path:
    """Vault root used when ``--vault`` is not given: the current directory."""
    return Path.cwd()


def db_path_for(vault: Path | str) -> Path:
    return Path(vault).resolve() / DB_REL


def iter_markdown(vault: Path | str):
    """Yield every indexable .md path (hidden folders and sync-conflicts skipped)."""
    vault = Path(vault)
    bases = [vault / root for root in ROOTS if (vault / root).is_dir()]
    if not bases:  # plain folder (e.g. cloned repo): index every .md under it
        bases = [vault]
    for base in bases:
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for name in filenames:
                if not name.endswith(".md") or SYNC_CONFLICT_MARK in name:
                    continue
                yield Path(dirpath) / name


def connect(db_path: Path | str) -> sqlite3.Connection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executescript(SCHEMA_SQL)
    _backfill_trigram(conn)
    return conn


def _backfill_trigram(conn: sqlite3.Connection) -> None:
    """One-time fill for DBs indexed before the trigram table existed."""
    try:
        if not conn.execute("SELECT 1 FROM fts_tri LIMIT 1").fetchone() and conn.execute(
            "SELECT 1 FROM lines LIMIT 1"
        ).fetchone():
            conn.execute("INSERT INTO fts_tri(fts_tri) VALUES('rebuild')")
            conn.commit()
    except sqlite3.OperationalError:
        pass


def rebuild_index(vault: Path | str) -> None:
    """Delete the index files so the next connect() recreates an empty DB."""
    db = db_path_for(vault)
    for suffix in ("", "-wal", "-shm"):
        try:
            os.remove(str(db) + suffix)
        except FileNotFoundError:
            pass


def update_index(conn: sqlite3.Connection, vault: Path | str) -> dict:
    """Bring the index up to date. Returns counts of what actually changed."""
    vault = Path(vault).resolve()
    prefix = vault.as_posix().rstrip("/") + "/"
    known = {
        row[0]: (row[1], row[2])
        for row in conn.execute("SELECT path, mtime, size FROM files")
    }
    seen: set[str] = set()
    updated = removed = line_count = 0

    for path in iter_markdown(vault):
        rel = path.as_posix()
        if rel.startswith(prefix):
            rel = rel[len(prefix):]
        seen.add(rel)
        try:
            st = path.stat()
        except OSError:
            continue
        sig = (st.st_mtime, st.st_size)
        if known.get(rel) == sig:
            continue

        text = path.read_text(encoding="utf-8", errors="replace")
        rows = [
            (rel, lineno, line)
            for lineno, line in enumerate(text.splitlines(), 1)
            if line.strip()
        ]
        conn.execute("DELETE FROM lines WHERE path = ?", (rel,))
        if rows:
            conn.executemany(
                "INSERT INTO lines(path, lineno, text) VALUES (?, ?, ?)", rows
            )
        conn.execute(
            "INSERT INTO files(path, mtime, size) VALUES (?, ?, ?) "
            "ON CONFLICT(path) DO UPDATE SET mtime=excluded.mtime, size=excluded.size",
            (rel, st.st_mtime, st.st_size),
        )
        updated += 1
        line_count += len(rows)

    for rel in set(known) - seen:
        conn.execute("DELETE FROM lines WHERE path = ?", (rel,))
        conn.execute("DELETE FROM files WHERE path = ?", (rel,))
        removed += 1

    conn.commit()
    return {
        "files": len(seen),
        "updated": updated,
        "removed": removed,
        "lines": line_count,
    }


def _fts_expression(query: str) -> str | None:
    terms = [t for t in query.split() if t]
    if not terms:
        return None
    return " AND ".join('"' + t.replace('"', '""') + '"' for t in terms)


def _query_terms(query: str) -> list[str]:
    return [term for term in re.split(r"\s+", query.strip()) if term]


def _term_rows(
    conn: sqlite3.Connection, term: str, cap: int
) -> dict[str, list[tuple[int, int, str]]]:
    """Whole lines that hold one term: path -> [(line id, lineno, text)]."""
    expr = '"' + term.replace('"', '""') + '"'
    rows: list[tuple] = []
    for sql in (
        "SELECT l.id, l.path, l.lineno, l.text "
        "FROM fts JOIN lines l ON l.id = fts.rowid "
        "WHERE fts MATCH ? ORDER BY bm25(fts) LIMIT ?",
        "SELECT l.id, l.path, l.lineno, l.text "
        "FROM fts_tri JOIN lines l ON l.id = fts_tri.rowid "
        "WHERE fts_tri MATCH ? ORDER BY bm25(fts_tri) LIMIT ?",
    ):
        try:
            rows = list(conn.execute(sql, (expr, cap)))
        except sqlite3.OperationalError:
            rows = []
        if rows:
            break
    if not rows:
        rows = list(
            conn.execute(
                "SELECT id, path, lineno, text FROM lines "
                "WHERE text LIKE ? ORDER BY path, lineno LIMIT ?",
                (f"%{term}%", cap),
            )
        )
    by_path: dict[str, list[tuple[int, int, str]]] = {}
    for rid, path, lineno, text in rows:
        by_path.setdefault(path, []).append((rid, lineno, text))
    return by_path


def _files_with_term(conn: sqlite3.Connection, term: str) -> set[str]:
    """Every file holding ``term``, with no row cap before the AND intersection."""
    expr = '"' + term.replace('"', '""') + '"'
    for sql in (
        "SELECT DISTINCT path FROM fts WHERE fts MATCH ?",
        "SELECT DISTINCT path FROM fts_tri WHERE fts_tri MATCH ?",
    ):
        try:
            paths = {row[0] for row in conn.execute(sql, (expr,))}
        except sqlite3.OperationalError:
            paths = set()
        if paths:
            return paths
    return {
        row[0]
        for row in conn.execute(
            "SELECT DISTINCT path FROM lines WHERE text LIKE ?", (f"%{term}%",)
        )
    }


def _first_term_line(
    conn: sqlite3.Connection, path: str, term: str
) -> tuple[int, int, str] | None:
    """One matching ``(id, lineno, text)`` in ``path`` for a term the cap skipped."""
    row = conn.execute(
        "SELECT id, lineno, text FROM lines "
        "WHERE path = ? AND text LIKE ? ORDER BY lineno LIMIT 1",
        (path, f"%{term}%"),
    ).fetchone()
    return (row[0], row[1], row[2]) if row else None


def _file_and_hits(
    conn: sqlite3.Connection, q: str, need: int
) -> tuple[list[dict], set[str] | None]:
    """Channel 1: every query term appears somewhere in the same file.

    FTS5 stores one row per line, so a plain AND expression only matches lines
    that hold all the words. This channel matches each term on its own, then
    keeps the files that occur in every term's result set, so ``secret rules``
    still finds a note with "secret" in the title and "rules" in the body.

    Returns the ranked hits and the set of files that hold every term, so the
    wider channels can stay inside that set. The set is None for a one-word
    query, where no AND rule applies.
    """
    terms = _query_terms(q)
    if len(terms) < 2:
        return [], None
    cap = max(need * 40, 400)
    per_term = [_term_rows(conn, term, cap) for term in terms]
    # Intersect file sets from uncapped queries, so a term on line 401+ still
    # contributes its file instead of being lost at the row cap.
    shared = _files_with_term(conn, terms[0])
    for term in terms[1:]:
        shared &= _files_with_term(conn, term)
    if not shared:
        return [], shared
    # Backfill a representative line for any shared file the capped rows missed.
    for term, rows in zip(terms, per_term):
        for path in shared - set(rows):
            line = _first_term_line(conn, path, term)
            if line is not None:
                rows[path] = [line]

    ranked: list[tuple[int, str, int, str]] = []
    for path in shared:
        lines: dict[int, list] = {}
        for index, rows in enumerate(per_term):
            for rid, lineno, text in rows.get(path, ()):
                entry = lines.setdefault(rid, [lineno, text, set()])
                entry[2].add(index)
        _rid, (lineno, text, covered) = max(
            lines.items(), key=lambda kv: (len(kv[1][2]), -kv[1][0])
        )
        ranked.append((len(covered), path, lineno, text))

    ranked.sort(key=lambda item: (-item[0], item[1], item[2]))
    hits = [
        {"path": path, "line": lineno, "snippet": _snippet(text, q)}
        for _covered, path, lineno, text in ranked[:need]
    ]
    return hits, shared


def _snippet(text: str, query: str, width: int = 50) -> str:
    flat = " ".join(text.split())
    low = flat.casefold()
    pos = low.find(query.casefold())
    needle = query
    if pos < 0:
        for term in query.split():
            pos = low.find(term.casefold())
            if pos >= 0:
                needle = term
                break
    if pos < 0:
        pos, needle = 0, ""
    start = max(0, pos - width)
    end = min(len(flat), pos + len(needle) + width)
    body = flat[start:end]
    return ("…" if start > 0 else "") + body + ("…" if end < len(flat) else "")


def _direct_hits(
    conn: sqlite3.Connection, q: str, need: int, seen_ids: set[int] | None = None
) -> list[dict]:
    """Channel 1: exact FTS5 (bm25) then substring LIKE fallback."""
    seen_ids = seen_ids if seen_ids is not None else set()
    hits: list[dict] = []

    expr = _fts_expression(q)
    if expr:
        try:
            for rid, path, lineno, text in conn.execute(
                "SELECT l.id, l.path, l.lineno, l.text "
                "FROM fts JOIN lines l ON l.id = fts.rowid "
                "WHERE fts MATCH ? ORDER BY bm25(fts) LIMIT ?",
                (expr, need),
            ):
                if rid in seen_ids:
                    continue
                seen_ids.add(rid)
                hits.append(
                    {"path": path, "line": lineno, "snippet": _snippet(text, q)}
                )
                if len(hits) >= need:
                    break
        except sqlite3.OperationalError:
            pass

    if len(hits) < need:
        tri_used = False
        if len(q) >= 3:
            tri_expr = '"' + q.replace('"', '""') + '"'
            try:
                for rid, path, lineno, text in conn.execute(
                    "SELECT l.id, l.path, l.lineno, l.text "
                    "FROM fts_tri JOIN lines l ON l.id = fts_tri.rowid "
                    "WHERE fts_tri MATCH ? ORDER BY bm25(fts_tri) LIMIT ?",
                    (tri_expr, need),
                ):
                    if rid in seen_ids:
                        continue
                    seen_ids.add(rid)
                    hits.append(
                        {"path": path, "line": lineno, "snippet": _snippet(text, q)}
                    )
                    if len(hits) >= need:
                        break
                tri_used = True
            except sqlite3.OperationalError:
                pass

        if not tri_used and len(hits) < need:
            like = f"%{q}%"
            for rid, path, lineno, text in conn.execute(
                "SELECT id, path, lineno, text FROM lines "
                "WHERE text LIKE ? ORDER BY path, lineno LIMIT ?",
                (like, need),
            ):
                if rid in seen_ids:
                    continue
                seen_ids.add(rid)
                hits.append({"path": path, "line": lineno, "snippet": _snippet(text, q)})
                if len(hits) >= need:
                    break
    return hits


def _title_candidates(conn: sqlite3.Connection) -> list[tuple[str, int, str, str, set[str], set[str]]]:
    """Filename stems and Markdown headings, cached until the index changes."""
    signature = conn.execute(
        "SELECT COUNT(*), COALESCE(MAX(mtime), 0), COALESCE(SUM(size), 0) FROM files"
    ).fetchone()
    db_key = str(conn.execute("PRAGMA database_list").fetchone()[2])
    cached = _TITLE_CACHE.get(db_key)
    if cached and cached[0] == signature:
        return cached[1]

    rows: list[tuple[str, int, str, str, set[str], set[str]]] = []
    for (path,) in conn.execute("SELECT path FROM files"):
        title = PurePosixPath(path).stem
        tn = _norm(title)
        if tn:
            rows.append((path, 1, title, tn, _bigrams(tn), _grams(tn, 4)))
    for path, lineno, text in conn.execute(
        "SELECT path, lineno, text FROM lines WHERE text LIKE '#%'"
    ):
        title = text.lstrip("#").strip()
        tn = _norm(title)
        if tn:
            rows.append((path, lineno, title, tn, _bigrams(tn), _grams(tn, 4)))
    _TITLE_CACHE[db_key] = (signature, rows)
    return rows


def _fuzzy_ratio(qn: str, tn: str) -> float:
    """Similarity plus one aligned window so a typo inside a longer title still matches."""
    sm = difflib.SequenceMatcher(None, qn, tn)
    ratio = sm.ratio()
    match = sm.find_longest_match(0, len(qn), 0, len(tn))
    if len(qn) <= len(tn):
        start = max(0, match.b - match.a)
        window = tn[start:start + len(qn)]
        partner = qn
    else:
        start = max(0, match.a - match.b)
        window = qn[start:start + len(tn)]
        partner = tn
    if window:
        ratio = max(ratio, difflib.SequenceMatcher(None, partner, window).ratio())
    return ratio


def _fuzzy_title_hits(conn: sqlite3.Connection, query: str, need: int) -> list[dict]:
    """Channel 2: tolerant filename / heading match (typos and near words)."""
    qn = _norm(query)
    if len(qn) < 2:
        return []
    qb = _grams(qn, 4) if len(qn) >= 5 else _bigrams(qn)
    min_shared = 2 if len(qn) >= 5 else 1
    best: dict[str, tuple[float, int, str]] = {}
    for path, lineno, title, tn, tb, tg4 in _title_candidates(conn):
        inside = qn in tn or tn in qn
        if not inside:
            grams = tg4 if len(qn) >= 5 else tb
            if len(qb & grams) < min_shared:
                continue
            shorter, longer = sorted((len(qn), len(tn)))
            if longer and shorter / longer < 0.5:
                continue
        ratio = 0.95 if inside else _fuzzy_ratio(qn, tn)
        if ratio < FUZZY_MIN_RATIO:
            continue
        current = best.get(path)
        if current is None or ratio > current[0]:
            best[path] = (ratio, lineno, title)

    ranked = sorted(best.items(), key=lambda kv: (-kv[1][0], kv[0]))
    return [
        {"path": path, "line": info[1], "snippet": info[2]}
        for path, info in ranked[:need]
    ]


def _merge_rrf(channels: list[tuple[float, list[dict]]]) -> list[dict]:
    """Reciprocal Rank Fusion: score = sum(weight / (RRF_K + rank))."""
    scores: dict[tuple[str, int], float] = {}
    meta: dict[tuple[str, int], dict] = {}
    for weight, ranked in channels:
        for rank, hit in enumerate(ranked):
            key = (hit["path"], hit["line"])
            scores[key] = scores.get(key, 0.0) + weight / (RRF_K + rank + 1)
            meta.setdefault(key, hit)
    ordered = sorted(scores, key=lambda k: (-scores[k], meta[k]["path"], meta[k]["line"]))
    return [meta[key] for key in ordered]


def search(
    query: str,
    vault: Path | str,
    limit: int = 10,
    refresh: bool = True,
) -> list[dict]:
    """Return up to ``limit`` hits, each {path, line, snippet}.

    Three channels are fused with Reciprocal Rank Fusion: (1) exact FTS5 +
    substring, (2) tolerant filename/heading match, (3) Thai/English synonyms.
    """
    vault = Path(vault).resolve()
    q = (query or "").strip()
    if not q:
        return []
    conn = connect(db_path_for(vault))
    try:
        if refresh:
            update_index(conn, vault)

        need = limit * 4
        file_and, and_paths = _file_and_hits(conn, q, need)
        direct = _direct_hits(conn, q, need)

        synonym_seen: set[int] = set()
        synonym_hits: list[dict] = []
        for term in _synonym_expansions(q):
            synonym_hits.extend(_direct_hits(conn, term, need, synonym_seen))
            if len(synonym_hits) >= need:
                break
        if and_paths is not None:
            synonym_hits = [h for h in synonym_hits if h["path"] in and_paths]
        synonym_hits = synonym_hits[:need]

        fuzzy = _fuzzy_title_hits(conn, q, need)
        if and_paths is not None:
            fuzzy = [h for h in fuzzy if h["path"] in and_paths]

        merged = _merge_rrf(
            [
                (CHANNEL_WEIGHTS[0], file_and),
                (CHANNEL_WEIGHTS[0], direct),
                (CHANNEL_WEIGHTS[2], fuzzy),
                (CHANNEL_WEIGHTS[1], synonym_hits),
            ]
        )
        if and_paths is not None:
            # One hit per file: with several words the note itself is the match.
            per_file: list[dict] = []
            seen_paths: set[str] = set()
            for hit in merged:
                if hit["path"] in seen_paths:
                    continue
                seen_paths.add(hit["path"])
                per_file.append(hit)
            merged = per_file
        return merged[:limit]
    finally:
        conn.close()


def format_hit(hit: dict) -> str:
    return f"{hit['path']}:{hit['line']}: {hit['snippet']}"


def selftest() -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "a.md").write_text("secret\n\nthe rules are here\n", encoding="utf-8")
        (root / "b.md").write_text("the rules only\n", encoding="utf-8")
        hits = search("secret rules", root, limit=5)
        assert [h["path"] for h in hits] == ["a.md"], hits
    print("SELFTEST OK")


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="SQLite FTS5 fast search over the Simple Brain vault notes."
    )
    p.add_argument("query", nargs="*", help="คำค้น (Thai or English)")
    p.add_argument("--selftest", action="store_true", help="run built-in self-test")
    p.add_argument("--limit", type=int, default=10, help="max hits (default 10)")
    p.add_argument("--vault", default=None, help="vault root (default: auto)")
    p.add_argument("--json", action="store_true", help="print JSON results")
    p.add_argument(
        "--index-only", action="store_true", help="build/update the index, no search"
    )
    p.add_argument(
        "--no-update", action="store_true", help="search without refreshing the index"
    )
    p.add_argument(
        "--rebuild", action="store_true", help="drop the index and rebuild from scratch"
    )
    return p


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    args = _build_parser().parse_args(argv)
    if args.selftest:
        selftest()
        return 0
    vault = Path(args.vault).resolve() if args.vault else default_vault_root()

    if args.rebuild:
        rebuild_index(vault)

    if args.index_only or args.rebuild:
        conn = connect(db_path_for(vault))
        started = time.perf_counter()
        try:
            stats = update_index(conn, vault)
        finally:
            conn.close()
        elapsed = time.perf_counter() - started
        print(
            json.dumps(
                {"index": str(db_path_for(vault)), "seconds": round(elapsed, 3), **stats},
                ensure_ascii=False,
            )
        )
        if args.index_only and not args.query:
            return 0

    query = " ".join(args.query).strip()
    if not query:
        print("Usage: python scripts/vault_search.py คำค้น --limit 10 --vault .", file=sys.stderr)
        return 2

    started = time.perf_counter()
    hits = search(query, vault, limit=max(1, args.limit), refresh=not args.no_update)
    elapsed = time.perf_counter() - started

    if args.json:
        print(
            json.dumps(
                {"query": query, "seconds": round(elapsed, 3), "hits": hits},
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for hit in hits:
            print(format_hit(hit))
        if not hits:
            print("(no results)", file=sys.stderr)
    return 0 if hits else 1


if __name__ == "__main__":
    raise SystemExit(main())
