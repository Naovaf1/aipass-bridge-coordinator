"""Shared detection rules for the AiPASS Bridge scripts.

Single source of truth for secret scanning, unsafe-command (prompt-injection)
screening and the HUMAN_AUTH_ONLY decision. Both ``scan_secrets.py`` (the public
pre-push gate) and ``ai_bridge_coordinator.py`` (the runtime bridge) import this
module, so the README, the scanner and the coordinator can never drift apart.

Patterns are kept deliberately narrow: they match credential-shaped values, not
ordinary prose, so normal Thai/English text about "รหัสผ่าน" is never flagged.
"""
from __future__ import annotations

import re

# (compiled pattern, label) — anything matched must never reach a public repo.
SECRET_PATTERNS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "private_key"),
    (re.compile(r"\b1[A-Za-z0-9_-]{32}\b"), "google_drive_folder_id"),
    (re.compile(r"\b(?:ghp|gho|ghs|ghu|github_pat)_[A-Za-z0-9_]{20,}\b"), "github_token"),
    (re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b"), "api_key"),
    (re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), "aws_access_key"),
    (re.compile(r"(?i)\bpassw(?:or)?d\s*[:=]\s*\S+"), "password"),
    (re.compile(
        r"(?i)\b(?:api[_-]?key|client[_-]?secret|access[_-]?token)\s*[:=]\s*[A-Za-z0-9_\-.]{12,}"
    ), "generic_secret"),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "email"),
    (re.compile(r"\b(?:10|172\.(?:1[6-9]|2\d|3[01])|192\.168)\.\d{1,3}\.\d{1,3}\b"), "private_ip"),
    (re.compile(r"\b[A-Za-z]:\\\\?Users\\\\?[^\\\s\"']+"), "windows_user_path"),
]

# Destructive shell/SQL instructions a task note must never smuggle in.
DANGEROUS_PATTERNS = [
    (re.compile(r"(?i)\brm\s+-[a-z]*r[a-z]*f|\brm\s+-[a-z]*f[a-z]*r"), "rm_force"),
    (re.compile(r"(?i)\b(?:del|erase)\s+/[fsq]|\b(?:rd|rmdir)\s+/s"), "windows_delete"),
    (re.compile(r"(?i)\bremove-item\b[^\n]*(?:-recurse[^\n]*-force|-force[^\n]*-recurse)"),
     "powershell_delete"),
    (re.compile(r"(?i)\bformat\s+[a-z]:|\bmkfs\b|\bdiskpart\b"), "format_disk"),
    (re.compile(r"(?i)\bshutdown\b[^\n]*\s(?:/s|/r|-h|-r)\b"), "shutdown"),
    (re.compile(r"(?i)\bdrop\s+(?:table|database|schema)\b|\btruncate\s+table\b"), "drop_database"),
    (re.compile(r"(?i)\bgit\s+push\b[^\n]*(?:--force\b|\s-f\b)"), "git_force_push"),
    (re.compile(r":\(\)\s*\{.*\}\s*;:"), "fork_bomb"),
]

# A real shell pipe has a command on its left. Checked separately so a Markdown
# table row (``| sh | ``) is not mistaken for ``something | sh``.
PIPE_TO_SHELL = re.compile(
    r"(?i)\|\s*(?:sudo\s+)?(?:sh|bash|zsh|dash|ksh|fish|python[0-9.]*|perl|ruby|node|"
    r"powershell|pwsh)\b"
)

# Markdown table rows (``| a | b |``) are prose, not commands: their pipes split
# cells, so they must not feed the command-context rules.
_TABLE_ROW = re.compile(r"^\s*\|.*\|")

# Tasks that genuinely need a human to type a password / solve a CAPTCHA.
HUMAN_AUTH_PATTERNS = [
    re.compile(
        r"(?i)\b(?:password|passwd|captcha|login required|sign in required|"
        r"two[- ]factor|2fa|one[- ]time code|verification code|otp)\b"
    ),
    re.compile(r"รหัสผ่าน|แคปชา|captcha|ยืนยันตัวตน|ยืนยันสองขั้น|รหัสยืนยัน|กรอกรหัส"),
]


def find_secrets(text: str) -> list[tuple[str, str]]:
    """Return ``(label, matched_text)`` for every secret-shaped value found."""
    hits: list[tuple[str, str]] = []
    for pattern, label in SECRET_PATTERNS:
        for match in pattern.finditer(text):
            hits.append((label, match.group(0)))
    return hits


# Flags that mean the same thing as a short letter, folded before matching so
# ``rm --recursive --force`` cannot slip past a pattern written for ``rm -rf``.
LONG_FLAGS = {"--recursive": "r", "--force": "f"}
_FLAG_WORD = re.compile(r"^-[A-Za-z]+$")
_SEGMENT_SPLIT = re.compile(r"\|\||&&|[;\n|]")
_LEADING_WORDS = {"sudo", "doas", "env", "command", "nohup", "time", "xargs"}


def _segments(text: str) -> list[str]:
    """Split a command line into the individual commands it chains."""
    return [seg.strip() for seg in _SEGMENT_SPLIT.split(text) if seg.strip()]


def _flag_letters(segment: str) -> set[str]:
    """Lower-case short flags plus the letters of any long flags in a segment."""
    letters: set[str] = set()
    for token in segment.split():
        token = token.strip("\"'")
        if token in LONG_FLAGS:
            letters.add(LONG_FLAGS[token])
        elif _FLAG_WORD.match(token):
            letters.update(char.lower() for char in token[1:])
    return letters


def _command_context(text: str) -> str:
    """Drop Markdown table rows so cell pipes are not read as shell commands."""
    return "\n".join(
        line for line in text.splitlines() if not _TABLE_ROW.match(line)
    )


def _structural_danger(text: str) -> list[tuple[str, str]]:
    """Catch destructive commands however their flags are spelled or ordered.

    ``rm -r -f``, ``rm --recursive --force``, ``rm -Rf``, ``rm -f -r`` and
    ``sudo rm -fr`` all mean the same thing; ``shred`` deletes with no flag.
    Only lowercase command words count, so a sentence that starts with "Shred"
    stays prose instead of a false positive.
    """
    hits: list[tuple[str, str]] = []
    for segment in _segments(_command_context(text)):
        words = [word.strip("\"'") for word in segment.split()]
        head = [word for word in words[:4] if word not in _LEADING_WORDS]
        if not head:
            continue
        command = head[0].replace("\\", "/").rsplit("/", 1)[-1]
        if command == "rm" and {"r", "f"} <= _flag_letters(segment):
            hits.append(("rm_force", segment))
        elif command == "shred":
            hits.append(("shred_delete", segment))
    return hits


def _pipe_to_shell_hits(text: str) -> list[tuple[str, str]]:
    """Flag ``cmd | sh`` pipes only in command context (not Markdown tables)."""
    hits: list[tuple[str, str]] = []
    for line in _command_context(text).splitlines():
        for match in PIPE_TO_SHELL.finditer(line):
            if line[: match.start()].strip():  # need a command before the pipe
                hits.append(("pipe_to_shell", match.group(0)))
    return hits


def find_dangerous(text: str) -> list[tuple[str, str]]:
    """Return ``(label, matched_text)`` for destructive instructions found."""
    hits: list[tuple[str, str]] = []
    for pattern, label in DANGEROUS_PATTERNS:
        for match in pattern.finditer(text):
            hits.append((label, match.group(0)))
    hits.extend(_structural_danger(text))
    hits.extend(_pipe_to_shell_hits(text))
    seen: set[tuple[str, str]] = set()
    unique: list[tuple[str, str]] = []
    for label, matched in hits:
        if (label, matched) in seen:
            continue
        seen.add((label, matched))
        unique.append((label, matched))
    return unique


def needs_human_auth(text: str) -> bool:
    """True when the task needs a human to log in / pass a CAPTCHA."""
    return any(pattern.search(text) for pattern in HUMAN_AUTH_PATTERNS)
