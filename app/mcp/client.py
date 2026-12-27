"""Minimal MCP client over stdio (newline-delimited JSON-RPC 2.0).

Implements the parts a coding agent needs: initialize, tools/list and tools/call.
Each request has a timeout. Stderr is captured for diagnostics and never echoed raw
into logs without redaction.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
from typing import Any, Dict, List, Optional, Sequence

from app.core.logging import get_logger, redact_text

PROTOCOL_VERSION = "2024-11-05"
log = get_logger("mcp")


class MCPError(RuntimeError):
    pass


class MCPClient:
    def __init__(self, name: str, command: str, args: Sequence[str], env: Optional[Dict[str, str]] = None,
                 cwd: Optional[str] = None, request_timeout: float = 60.0) -> None:
        self.name = name
        self.command = command
        self.args = list(args)
        self.env = env or {}
        self.cwd = cwd
        self.request_timeout = request_timeout
        self.process: Optional[subprocess.Popen] = None
        self.server_info: Dict[str, Any] = {}
        self.tools: List[Dict[str, Any]] = []
        self.stderr_tail: List[str] = []
        self._next_id = 1
        self._pending: Dict[int, Dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()

    # ------------------------------------------------------------------ process
    def _argv(self) -> List[str]:
        resolved = shutil.which(self.command) or self.command
        if sys.platform == "win32" and resolved.lower().endswith((".cmd", ".bat")):
            return ["cmd", "/c", resolved, *self.args]
        return [resolved, *self.args]

    def start(self) -> None:
        env = dict(os.environ)
        env.update(self.env)
        self.process = subprocess.Popen(
            self._argv(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=self.cwd, env=env, text=True, encoding="utf-8", errors="replace", bufsize=1,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        threading.Thread(target=self._read_stdout, name=f"mcp-{self.name}-out", daemon=True).start()
        threading.Thread(target=self._read_stderr, name=f"mcp-{self.name}-err", daemon=True).start()
        result = self.request("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "sonu-ai-portable-studio", "version": "1.0.0"},
        })
        self.server_info = result.get("serverInfo", {})
        self._notify("notifications/initialized", {})
        log.info("MCP %s initialized (%s)", self.name, self.server_info.get("name", "unknown"))

    def list_tools(self) -> List[Dict[str, Any]]:
        result = self.request("tools/list", {})
        self.tools = list(result.get("tools", []))
        return self.tools

    def call_tool(self, tool: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        known = {t.get("name") for t in self.tools}
        if self.tools and tool not in known:
            raise MCPError(f"server {self.name} has no tool named {tool!r}")
        return self.request("tools/call", {"name": tool, "arguments": arguments or {}})

    def close(self) -> None:
        proc = self.process
        if proc is None:
            return
        try:
            if proc.stdin:
                proc.stdin.close()
        except OSError:
            pass
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        except OSError:
            pass
        self.process = None

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    # ------------------------------------------------------------------ io
    def _send(self, message: Dict[str, Any]) -> None:
        if not self.running or self.process is None or self.process.stdin is None:
            raise MCPError(f"server {self.name} is not running")
        line = json.dumps(message, ensure_ascii=False)
        with self._write_lock:
            self.process.stdin.write(line + "\n")
            self.process.stdin.flush()

    def _notify(self, method: str, params: Dict[str, Any]) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def request(self, method: str, params: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            request_id = self._next_id
            self._next_id += 1
            waiter = {"event": threading.Event(), "result": None, "error": None}
            self._pending[request_id] = waiter
        try:
            self._send({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
            if not waiter["event"].wait(self.request_timeout):
                raise MCPError(f"{method} timed out after {self.request_timeout:.0f}s on {self.name}")
        finally:
            with self._lock:
                self._pending.pop(request_id, None)
        if waiter["error"] is not None:
            raise MCPError(f"{method} failed on {self.name}: {waiter['error']}")
        return waiter["result"] or {}

    def _read_stdout(self) -> None:
        assert self.process and self.process.stdout
        try:
            for line in self.process.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    message = json.loads(line)
                except json.JSONDecodeError:
                    log.debug("MCP %s non-JSON stdout ignored", self.name)
                    continue
                if not isinstance(message, dict):
                    continue
                if "id" in message and ("result" in message or "error" in message):
                    with self._lock:
                        waiter = self._pending.get(message["id"])
                    if waiter is None:
                        continue
                    if "error" in message:
                        err = message["error"]
                        detail = err.get("message", err) if isinstance(err, dict) else err
                        waiter["error"] = redact_text(str(detail))
                    else:
                        waiter["result"] = message.get("result") or {}
                    waiter["event"].set()
        except (OSError, ValueError) as exc:
            log.debug("MCP %s stdout closed: %s", self.name, exc)
        finally:
            # Process ended or pipe broke: release every waiter with a real error.
            with self._lock:
                for waiter in self._pending.values():
                    if waiter["error"] is None and waiter["result"] is None:
                        waiter["error"] = "server exited before replying"
                    waiter["event"].set()

    def _read_stderr(self) -> None:
        assert self.process and self.process.stderr
        for line in self.process.stderr:
            self.stderr_tail.append(redact_text(line.rstrip()))
            del self.stderr_tail[:-200]


def is_error(result: Dict[str, Any]) -> bool:
    """MCP reports tool failures inside the result (isError=true), not as exceptions."""
    return bool(result.get("isError"))


def result_text(result: Dict[str, Any]) -> str:
    parts = []
    for item in result.get("content", []) or []:
        if isinstance(item, dict) and item.get("type") == "text":
            parts.append(str(item.get("text", "")))
    return "\n".join(parts)
