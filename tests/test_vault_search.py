import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import vault_search  # noqa: E402


def test_plain_folder_indexes_markdown():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "README.md").write_text("hello", encoding="utf-8")
        names = [p.name for p in vault_search.iter_markdown(root)]
        assert names == ["README.md"], names


def _note(root: Path, name: str, text: str) -> None:
    (root / name).write_text(text, encoding="utf-8")


def test_multi_word_query_needs_all_words_in_one_file():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _note(root, "hit.md", "secret\n\nnothing here\n\nthe rules say so\n")
        _note(root, "miss.md", "the rules say so\n")
        hits = vault_search.search("secret rules", root, limit=10)
        assert [h["path"] for h in hits] == ["hit.md"], hits


def test_multi_word_query_still_finds_one_line_match():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _note(root, "same-line.md", "the secret rules are here\n")
        hits = vault_search.search("secret rules", root, limit=10)
        assert [h["path"] for h in hits] == ["same-line.md"], hits


def test_multi_word_query_filters_fuzzy_channel_to_files_with_every_word():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        # Fuzzy filename match ("secret rules") but the body holds neither word.
        _note(root, "secret-rules-notes.md", "unrelated content only\n")
        hits = vault_search.search("secret rules", root, limit=10)
        assert [h["path"] for h in hits] == [], hits


def test_multi_word_intersection_ignores_the_row_cap():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for i in range(450):
            _note(root, f"f{i:03d}.md", "alpha\n")
        _note(root, "zzz-target.md", "alpha\nbeta\n")

        conn = vault_search.connect(vault_search.db_path_for(root))
        try:
            vault_search.update_index(conn, root)
            files = vault_search._files_with_term(conn, "alpha")
        finally:
            conn.close()
        assert "zzz-target.md" in files
        assert len(files) == 451, len(files)

        hits = vault_search.search("alpha beta", root, limit=10)
        assert "zzz-target.md" in [h["path"] for h in hits], hits


def test_standard_vault_uses_known_roots_only():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "raw").mkdir()
        (root / "raw" / "note.md").write_text("hello", encoding="utf-8")
        (root / "outside.md").write_text("skip", encoding="utf-8")
        names = [p.name for p in vault_search.iter_markdown(root)]
        assert names == ["note.md"], names
