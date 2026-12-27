import sys
import time
import pytest
from app.terminal.runner import ApprovalRequired, CommandBlocked, CommandRunner


def test_runs_in_workspace_and_records_exit(tmp_path):
    runner = CommandRunner(tmp_path)
    rec = runner.run(f'"{sys.executable}" -c "import os;print(os.getcwd());raise SystemExit(3)"')
    assert rec.exit_code == 3
    assert rec.output and rec.output[0].strip().lower().endswith(tmp_path.name.lower())
    assert runner.history[-1] is rec


def test_risky_command_needs_approval(tmp_path):
    runner = CommandRunner(tmp_path)
    with pytest.raises(ApprovalRequired):
        runner.start("rm -rf somefolder")
    assert runner.history == []


def test_blocked_command_never_runs_even_when_approved(tmp_path):
    runner = CommandRunner(tmp_path, blocked=["format"])
    with pytest.raises(CommandBlocked):
        runner.start("format C:", approved=True)


def test_cwd_outside_workspace_rejected(tmp_path):
    runner = CommandRunner(tmp_path / "ws")
    with pytest.raises(Exception):
        runner.start("echo hi", cwd=str(tmp_path))


def test_cancel_long_running(tmp_path):
    runner = CommandRunner(tmp_path)
    code = "import time,sys;print('started',flush=True);time.sleep(60)"
    session = runner.start(f'"{sys.executable}" -c "{code}"', approved=True)
    deadline = time.time() + 10
    while not session.record.output and time.time() < deadline:
        time.sleep(0.1)
    assert runner.cancel(session)
    session.wait(15)
    assert session.record.cancelled
    assert session.record.exit_code != 0
    assert "started" in session.record.output
