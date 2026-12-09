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


def test_standard_vault_uses_known_roots_only():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "raw").mkdir()
        (root / "raw" / "note.md").write_text("hello", encoding="utf-8")
        (root / "outside.md").write_text("skip", encoding="utf-8")
        names = [p.name for p in vault_search.iter_markdown(root)]
        assert names == ["note.md"], names
