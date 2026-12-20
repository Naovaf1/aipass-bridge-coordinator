"""Tests for the v0.8 proof queue: Hash URL + Inbox Zero move."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import proof_queue as pq  # noqa: E402


def test_hash_url_is_single_redirect_link_not_raw_obsidian():
    url = pq.hash_url("T-0001_proof.pdf")
    assert url.startswith("https://<PROOF_HOST>/#obsidian%3A%2F%2Fopen")
    assert "obsidian://" not in url
    assert "%3Fvault%3D%3CVAULT_NAME%3E%26file%3D" in url
    assert "T-0001_proof.pdf" in url
    assert "%252F" in url


def test_hash_url_drops_md_extension_and_encodes_space():
    url = pq.hash_url("งาน ที่ทำ.md", folder="wiki")
    assert url.endswith("%252F%25E0%25B8%2587%25E0%25B8%25B2%25E0%25B8%2599%2520%25E0%25B8%2597%25E0%25B8%25B5%25E0%25B9%2588%25E0%25B8%2597%25E0%25B8%25B3")
    assert not url.endswith(".md")


def test_to_attachments_url_repoints_queue_folder():
    url = pq.hash_url("T-0001_proof.pdf")
    moved = pq.to_attachments_url(url)
    assert "%26file%3Dattachments%252F" in moved
    assert pq.PENDING_FOLDER not in moved
    assert pq.to_attachments_url(None) is None


def test_archive_pending_moves_only_proof_by_default(tmp_path):
    pending, attach = tmp_path / "00_รอตรวจ", tmp_path / "attachments"
    pending.mkdir()
    (pending / "T-0001_proof.pdf").write_bytes(b"pdf")
    (pending / "T-0001_extra.pdf").write_bytes(b"x")
    (pending / "T-0002_proof.pdf").write_bytes(b"pdf")
    moved = pq.archive_pending(["0001"], pending_dir=pending, attach_dir=attach)
    assert moved == ["T-0001_proof.pdf"]
    assert (attach / "T-0001_proof.pdf").is_file()
    assert not (pending / "T-0001_proof.pdf").exists()
    assert (pending / "T-0001_extra.pdf").is_file()
    assert (pending / "T-0002_proof.pdf").is_file()


def test_archive_pending_all_pdfs_for_closed_stream(tmp_path):
    pending, attach = tmp_path / "00_รอตรวจ", tmp_path / "attachments"
    pending.mkdir()
    (pending / "T-0003_proof.pdf").write_bytes(b"pdf")
    (pending / "T-0003_round2.pdf").write_bytes(b"pdf")
    moved = pq.archive_pending("T-0003", only_proof=False, pending_dir=pending, attach_dir=attach)
    assert sorted(moved) == ["T-0003_proof.pdf", "T-0003_round2.pdf"]
    assert sorted(p.name for p in attach.iterdir()) == ["T-0003_proof.pdf", "T-0003_round2.pdf"]
