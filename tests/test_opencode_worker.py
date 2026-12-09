import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / "scripts" / "opencode_worker.py"


def _fake_opencode(tmp: Path, body: str) -> Path:
    """Fake CLI; body is Python source (portable to Windows via a .cmd launcher)."""
    script = tmp / "bin" / "fake_opencode.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("import sys, json, time\n" + body, encoding="utf-8")
    if sys.platform == "win32":
        exe = tmp / "bin" / "opencode.cmd"
        exe.write_text(f'@"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")
    else:
        exe = tmp / "bin" / "opencode"
        exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        exe.chmod(0o755)
    return exe


def _ev(text: str) -> str:
    return f"print(json.dumps({{'part': {{'type': 'text', 'text': {text!r}}}}}))\n"


def _workspace(tmp: Path) -> tuple[Path, Path]:
    task = tmp / "working" / "task 1" / "task.md"
    task.parent.mkdir(parents=True, exist_ok=True)
    task.write_text("# Task\nSay OK\n", encoding="utf-8")
    return task, task.parent / "outbox"


def _run(tmp: Path, task: Path, outbox: Path, exe: Path, *extra: str):
    return subprocess.run(
        [sys.executable, str(WORKER), str(task), str(outbox), "--opencode", str(exe), *extra],
        cwd=str(tmp),
        text=True,
        encoding="utf-8",
        capture_output=True,
    )


def test_writes_report_from_json_events():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        task, outbox = _workspace(tmp_path)
        exe = _fake_opencode(tmp_path, "print('not json')\n" + _ev("# Report") + _ev("tests pass"))

        proc = _run(tmp_path, task, outbox, exe)

        assert proc.returncode == 0, proc.stderr
        assert (outbox / "result.md").read_text(encoding="utf-8") == "# Report\n\ntests pass\n"
        assert "not json" in (task.parent / "opencode.log").read_text(encoding="utf-8")


def test_provenance_marks_a_report_the_agent_wrote():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        task, outbox = _workspace(tmp_path)
        exe = _fake_opencode(
            tmp_path,
            "open('outbox/result.md', 'w', encoding='utf-8')"
            ".write('# Report\\ntests pass\\n')\n" + _ev("chatter"),
        )

        proc = _run(tmp_path, task, outbox, exe, "--model", "provider/model#low")

        assert proc.returncode == 0, proc.stderr
        assert (outbox / "result.md").read_text(encoding="utf-8") == "# Report\ntests pass\n"
        prov = json.loads((outbox / "provenance.json").read_text(encoding="utf-8"))
        assert prov["source"] == "agent-file", prov
        assert prov["model"] == "provider/model#low", prov


def test_provenance_marks_a_report_recovered_from_the_log():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        task, outbox = _workspace(tmp_path)
        exe = _fake_opencode(tmp_path, _ev("# Report") + _ev("tests pass"))

        proc = _run(tmp_path, task, outbox, exe)

        assert proc.returncode == 0, proc.stderr
        prov = json.loads((outbox / "provenance.json").read_text(encoding="utf-8"))
        assert prov["source"] == "agent-log", prov


def test_provenance_marks_a_report_that_was_already_there():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        task, outbox = _workspace(tmp_path)
        outbox.mkdir(parents=True)
        (outbox / "result.md").write_text("kept\n", encoding="utf-8")
        exe = _fake_opencode(tmp_path, _ev("ignored"))

        proc = _run(tmp_path, task, outbox, exe)

        assert proc.returncode == 0, proc.stderr
        prov = json.loads((outbox / "provenance.json").read_text(encoding="utf-8"))
        assert prov["source"] == "pre-existing", prov


def test_forwards_model_and_task_to_opencode():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        task, outbox = _workspace(tmp_path)
        exe = _fake_opencode(
            tmp_path,
            "open('opencode-args.txt', 'w', encoding='utf-8').write('\\n'.join(sys.argv[1:]))\n"
            + _ev("ok"),
        )

        proc = _run(tmp_path, task, outbox, exe, "--model", "provider/model#low")

        assert proc.returncode == 0, proc.stderr
        args = (task.parent / "opencode-args.txt").read_text(encoding="utf-8").splitlines()
        assert args[0] == "run"
        assert "--format" in args and "json" in args
        # opencode v2.1.4 rejects this flag ("Unrecognized flag: --archived"),
        # so the worker must not send it.
        assert "--archived" not in args
        assert "--file" in args and str(task.resolve()) in args
        assert "--model" in args and "provider/model#low" in args
        assert args[-1].startswith("Execute the task in the attached Markdown file")


def test_nonzero_exit_keeps_log_and_no_report():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        task, outbox = _workspace(tmp_path)
        exe = _fake_opencode(tmp_path, "print('boom', file=sys.stderr)\nsys.exit(3)\n")

        proc = _run(tmp_path, task, outbox, exe)

        assert proc.returncode == 3
        assert "exited with status 3" in proc.stderr
        assert not (outbox / "result.md").exists()
        assert "boom" in (task.parent / "opencode.log").read_text(encoding="utf-8")


def test_existing_report_is_not_overwritten():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        task, outbox = _workspace(tmp_path)
        outbox.mkdir(parents=True)
        (outbox / "result.md").write_text("kept\n", encoding="utf-8")
        exe = _fake_opencode(tmp_path, _ev("ignored"))

        proc = _run(tmp_path, task, outbox, exe)

        assert proc.returncode == 0, proc.stderr
        assert (outbox / "result.md").read_text(encoding="utf-8") == "kept\n"


def test_success_without_text_fails_evidence_gate():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        task, outbox = _workspace(tmp_path)
        exe = _fake_opencode(tmp_path, "pass\n")

        proc = _run(tmp_path, task, outbox, exe)

        assert proc.returncode == 1
        assert "without producing" in proc.stderr
        assert not (outbox / "result.md").exists()


def test_opencode_child_gets_a_pwd_matching_the_workspace():
    if sys.platform == "win32":
        return  # PWD is a POSIX variable
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        task, outbox = _workspace(tmp_path)
        exe = _fake_opencode(
            tmp_path,
            "import os\n"
            "open('env.txt', 'w', encoding='utf-8')"
            ".write(os.getcwd() + '|' + os.environ.get('PWD', ''))\n"
            + _ev("ok"),
        )

        proc = _run(tmp_path, task, outbox, exe)

        assert proc.returncode == 0, proc.stderr
        cwd, pwd = (task.parent / "env.txt").read_text(encoding="utf-8").split("|")
        assert cwd == str(task.parent), cwd
        assert pwd == cwd, f"child PWD {pwd!r} would send opencode outside the workspace"


def test_missing_task_is_a_usage_error():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        exe = _fake_opencode(tmp_path, "pass\n")

        proc = _run(tmp_path, tmp_path / "missing.md", tmp_path / "outbox", exe)

        assert proc.returncode == 2
        assert "task file not found" in proc.stderr


def test_missing_opencode_binary_is_reported():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        task, outbox = _workspace(tmp_path)

        proc = _run(tmp_path, task, outbox, tmp_path / "no-such-opencode")

        assert proc.returncode == 126
        assert "failed to start opencode" in proc.stderr
        assert not (outbox / "result.md").exists()


def test_whitespace_result_is_replaced_from_events():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        task, outbox = _workspace(tmp_path)
        outbox.mkdir(parents=True)
        (outbox / "result.md").write_text("  \n\n", encoding="utf-8")
        exe = _fake_opencode(tmp_path, _ev("real"))

        proc = _run(tmp_path, task, outbox, exe)

        assert proc.returncode == 0, proc.stderr
        assert (outbox / "result.md").read_text(encoding="utf-8") == "real\n"


def test_whitespace_result_without_text_fails():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        task, outbox = _workspace(tmp_path)
        outbox.mkdir(parents=True)
        (outbox / "result.md").write_text("   ", encoding="utf-8")
        exe = _fake_opencode(tmp_path, "pass\n")

        assert _run(tmp_path, task, outbox, exe).returncode == 1


def test_failed_run_with_leftover_result_exits_nonzero():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        task, outbox = _workspace(tmp_path)
        outbox.mkdir(parents=True)
        (outbox / "result.md").write_text("partial", encoding="utf-8")
        exe = _fake_opencode(tmp_path, "sys.exit(5)\n")

        assert _run(tmp_path, task, outbox, exe).returncode == 5


def test_missing_opencode_on_path_is_127():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        task, outbox = _workspace(tmp_path)
        env = {"PATH": str(tmp_path), "SystemRoot": os.environ.get("SystemRoot", "")}

        proc = subprocess.run(
            [sys.executable, str(WORKER), str(task), str(outbox)],
            cwd=str(tmp_path), text=True, capture_output=True, env=env,
        )

        assert proc.returncode == 127
        assert not (outbox / "result.md").exists()


def test_timeout_kills_and_fails():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        task, outbox = _workspace(tmp_path)
        exe = _fake_opencode(tmp_path, "time.sleep(30)\n")

        proc = _run(tmp_path, task, outbox, exe, "--timeout", "1")

        assert proc.returncode == 124
        assert "timed out" in proc.stderr
        assert not (outbox / "result.md").exists()


def test_stale_result_with_prior_provenance_is_rebuilt_from_log():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        task, outbox = _workspace(tmp_path)
        outbox.mkdir(parents=True)
        (outbox / "result.md").write_text("old leftover from an earlier round\n", encoding="utf-8")
        (outbox / "provenance.json").write_text('{"source": "agent-file"}\n', encoding="utf-8")
        exe = _fake_opencode(tmp_path, _ev("# New Report") + _ev("fresh evidence here"))

        proc = _run(tmp_path, task, outbox, exe)

        assert proc.returncode == 0, proc.stderr
        assert (outbox / "result.md").read_text(encoding="utf-8") == "# New Report\n\nfresh evidence here\n"
        prov = json.loads((outbox / "provenance.json").read_text(encoding="utf-8"))
        assert prov["source"] == "agent-log", prov


def test_large_output_does_not_deadlock():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        task, outbox = _workspace(tmp_path)
        exe = _fake_opencode(
            tmp_path,
            "for _ in range(3000):\n    print(json.dumps({'x': 'a' * 200}))\n" + _ev("done"),
        )

        proc = _run(tmp_path, task, outbox, exe)

        assert proc.returncode == 0, proc.stderr
