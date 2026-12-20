"""Proof links for the Obsidian vault review queue (``00_รอตรวจ/``).

Two helpers shared by the bridge and the public skill:

* ``hash_url`` — build the single cross-device Hash URL
  ``<PROOF_HOST>/#obsidian%3A%2F%2Fopen%3Fvault%3D<VAULT_NAME>%26file%3D...``
  (never a raw ``obsidian://`` link). The path is double-URL-encoded so ``/``
  becomes ``%252F`` and spaces become ``%2520``; ``.md`` notes drop the
  extension, proof media keep it.
* ``archive_pending`` — Inbox Zero: move a closed ticket's proof PDF from
  ``00_รอตรวจ/`` to ``attachments/`` so the review queue stays empty.

``PROOF_HOST`` and ``VAULT_NAME`` are placeholders: pass your own host/vault
(or replace the defaults) in your own setup. Never hardcode real identifiers.

CLI (optional quick check)::

    python scripts/proof_queue.py hash T-0001_proof.pdf
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path
from urllib.parse import quote

PENDING_FOLDER = "00_รอตรวจ"
ATTACH_FOLDER = "attachments"
DEFAULT_HOST = "https://<PROOF_HOST>/#"
DEFAULT_VAULT = "<VAULT_NAME>"


def hash_url(filename, folder=PENDING_FOLDER, host=DEFAULT_HOST, vault=DEFAULT_VAULT):
    """Return the Hash URL that opens ``<folder>/<filename>`` in Obsidian."""
    name = str(filename).strip()
    if name.lower().endswith(".md"):
        name = name[:-3]
    rel = f"{folder}%2F{quote(name, safe='')}"
    obs = f"obsidian://open?vault={vault}&file={rel}"
    return host.rstrip("#") + "#" + quote(obs, safe="")


def to_attachments_url(url):
    """Re-point a ``00_รอตรวจ/`` Hash URL at ``attachments/`` after the Inbox Zero move."""
    if not isinstance(url, str):
        return url
    old = "%26file%3D" + quote(PENDING_FOLDER, safe="")
    return url.replace(old, "%26file%3D" + ATTACH_FOLDER, 1)


def archive_pending(tids, only_proof=True, pending_dir=None, attach_dir=None):
    """Move each ticket's proof PDF(s) from the review queue to ``attachments/``.

    ``only_proof=True`` moves ``T-XXXX_proof.pdf``; ``False`` moves every
    ``T-XXXX_*.pdf``. Returns the list of moved filenames. Never deletes.
    """
    if pending_dir is None or attach_dir is None:
        raise ValueError("pending_dir and attach_dir are required")
    pending, attach = Path(pending_dir), Path(attach_dir)
    moved = []
    if not pending.is_dir():
        return moved
    if isinstance(tids, str):
        tids = [tids]
    for tid in tids:
        code = "T-" + str(tid).removeprefix("T-")
        pattern = f"{code}_proof.pdf" if only_proof else f"{code}_*.pdf"
        for f in sorted(pending.glob(pattern)):
            if not f.is_file():
                continue
            attach.mkdir(parents=True, exist_ok=True)
            shutil.move(str(f), str(attach / f.name))
            moved.append(f.name)
    return moved


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "hash" and len(argv) > 1:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        print(hash_url(argv[1]))
        return 0
    print("usage: python scripts/proof_queue.py hash <filename>")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
