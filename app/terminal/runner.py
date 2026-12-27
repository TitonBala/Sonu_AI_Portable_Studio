"""Runs shell commands inside a project workspace.

Rules:
  * cwd must be inside the workspace (validated).
  * Commands classified BLOCKED never run.
  * Commands classified MEDIUM/HIGH run only when the caller passes approved=True.
  * Output is streamed line by line; exit code is recorded; cancel() kills the whole process tree.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

from app.security.commands import CommandRisk, RiskLevel, classify_command
from app.security.validation import PathValidator, UnsafePathError

OutputCallback = Callable[[str], None]


class ApprovalRequired(PermissionError):
    def __init__(self, risk: CommandRisk) -> None:
        super().__init__("approval required: " + "; ".join(risk.reasons))
        self.risk = risk


class CommandBlocked(PermissionError):
    pass


@dataclass
class CommandRecord:
    command: str
    cwd: str
    started: float
    finished: Optional[float] = None
    exit_code: Optional[int] = None
    cancelled: bool = False
    risk: str = RiskLevel.LOW
    output: List[str] = field(default_factory=list)

    @property
    def succeeded(self) -> bool:
        return self.exit_code == 0 and not self.cancelled


class CommandSession:
    def __init__(self, record: CommandRecord, process: subprocess.Popen) -> None:
        self.record = record
        self.process = process
        self._thread: Optional[threading.Thread] = None

    @property
    def running(self) -> bool:
        return self.process.poll() is None

    def wait(self, timeout: Optional[float] = None) -> Optional[int]:
        if self._thread:
            self._thread.join(timeout)
        return self.record.exit_code


class CommandRunner:
    def __init__(self, workspace: str | Path, blocked: Optional[List[str]] = None,
                 default_timeout: Optional[float] = None) -> None:
        self.validator = PathValidator(workspace)
        self.workspace = self.validator.root
        self.blocked = blocked or []
        self.default_timeout = default_timeout
        self.history: List[CommandRecord] = []
        self._active: Optional[CommandSession] = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    def assess(self, command: str) -> CommandRisk:
        return classify_command(command, self.workspace, self.blocked)

    def start(self, command: str, on_output: Optional[OutputCallback] = None,
              approved: bool = False, cwd: Optional[str] = None) -> CommandSession:
        command = (command or "").strip()
        if not command:
            raise ValueError("empty command")
        with self._lock:
            if self._active is not None and self._active.running:
                raise RuntimeError("another command is still running; cancel it first")
        target_cwd = self.validator.assert_inside(cwd) if cwd else self.workspace
        risk = self.assess(command)
        if risk.level == RiskLevel.BLOCKED:
            raise CommandBlocked("; ".join(risk.reasons))
        if risk.needs_confirmation and not approved:
            raise ApprovalRequired(risk)

        popen_kwargs = dict(
            shell=True, cwd=str(target_cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", bufsize=1,
        )
        if sys.platform == "win32":
            popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        else:
            popen_kwargs["start_new_session"] = True
        process = subprocess.Popen(command, **popen_kwargs)
        record = CommandRecord(command=command, cwd=str(target_cwd), started=time.time(), risk=risk.level)
        self.history.append(record)
        session = CommandSession(record, process)

        def pump() -> None:
            assert process.stdout is not None
            for line in process.stdout:
                text = line.rstrip("\n")
                record.output.append(text)
                if on_output:
                    try:
                        on_output(text)
                    except Exception:
                        pass
            code = process.wait()
            record.exit_code = code
            record.finished = time.time()

        session._thread = threading.Thread(target=pump, name="command-pump", daemon=True)
        session._thread.start()
        with self._lock:
            self._active = session
        return session

    def run(self, command: str, approved: bool = False, timeout: Optional[float] = None,
            on_output: Optional[OutputCallback] = None) -> CommandRecord:
        session = self.start(command, on_output=on_output, approved=approved)
        limit = timeout if timeout is not None else self.default_timeout
        if session.wait(limit) is None:
            self.cancel(session)
            session.wait(10)
        return session.record

    def cancel(self, session: Optional[CommandSession] = None) -> bool:
        session = session or self._active
        if session is None or not session.running:
            return False
        session.record.cancelled = True
        pid = session.process.pid
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            import signal
            try:
                os.killpg(os.getpgid(pid), signal.SIGTERM)
            except ProcessLookupError:
                pass
        try:
            session.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            session.process.kill()
        return True
