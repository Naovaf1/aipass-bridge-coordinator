"""Single-flight ticket lock: one live worker per task id.

A ticket that is already being worked must never get a second worker (two tabs
writing the same files). ``acquire`` creates ``<lock_dir>/<task_id>.lock``
atomically and holds the pid; a lock whose pid is dead is stale and is taken over.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path


def pid_alive(pid: int) -> bool:
    if not pid or pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(0x1000, False, int(pid))
            if not handle:
                return False
            try:
                code = ctypes.c_ulong()
                if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return False
                return code.value == 259  # STILL_ACTIVE
            finally:
                kernel32.CloseHandle(handle)
        except Exception:  # noqa: BLE001
            return False
    try:
        os.kill(int(pid), 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def _lock_path(lock_dir: Path, task_id: str) -> Path:
    safe = re.sub(r"[^\w.-]+", "_", str(task_id)).strip("._") or "task"
    return Path(lock_dir) / f"{safe}.lock"


def holder(lock_dir: Path, task_id: str, alive=pid_alive) -> int:
    """Pid of the live worker that owns ``task_id``, else 0 (no lock or stale)."""
    try:
        pid = int(_lock_path(lock_dir, task_id).read_text(encoding="utf-8").split()[0])
    except (OSError, ValueError, IndexError):
        return 0
    return pid if alive(pid) else 0


def acquire(lock_dir: Path, task_id: str, alive=pid_alive) -> bool:
    """Take the lock for ``task_id``. False = another live worker already owns it."""
    path = _lock_path(lock_dir, task_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if holder(lock_dir, task_id, alive):
                return False
            try:
                path.unlink()  # stale lock: its owner is gone
            except FileNotFoundError:
                pass
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(f"{os.getpid()} {time.strftime('%Y-%m-%dT%H:%M:%S')}")
        return True
    return False


def release(lock_dir: Path, task_id: str) -> None:
    try:
        _lock_path(lock_dir, task_id).unlink()
    except FileNotFoundError:
        pass
