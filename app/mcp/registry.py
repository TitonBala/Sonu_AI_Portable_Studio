"""Starts, tracks and calls the MCP servers listed in Config/mcp_servers.json.

* Servers marked enabled are started automatically when a project opens.
* A server that fails to start is reported with its real error; others keep working.
* Secrets come only from environment variables named in the config (never stored in files).
* {workspace} in args is replaced with the open project folder.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from app.core.logging import get_logger
from app.core.paths import PortablePaths
from app.mcp.client import MCPClient, MCPError

log = get_logger("mcp.registry")
CONFIG_NAME = "mcp_servers.json"


@dataclass
class ServerSpec:
    id: str
    description: str
    command: str
    args: List[str]
    enabled: bool = False
    optional_env: List[str] = field(default_factory=list)
    required_env: List[str] = field(default_factory=list)
    license: str = ""
    verified: str = ""


@dataclass
class ServerStatus:
    id: str
    state: str          # running | stopped | failed | missing-env | missing-node
    detail: str
    tools: List[str] = field(default_factory=list)


class MCPRegistry:
    def __init__(self, paths: PortablePaths, workspace: Optional[str] = None) -> None:
        self.paths = paths
        self.workspace = workspace or ""
        self.config_file = paths.config / CONFIG_NAME
        self.specs: Dict[str, ServerSpec] = self._load_specs()
        self.clients: Dict[str, MCPClient] = {}
        self.status: Dict[str, ServerStatus] = {
            sid: ServerStatus(sid, "stopped", "not started") for sid in self.specs
        }
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ config
    def _load_specs(self) -> Dict[str, ServerSpec]:
        if not self.config_file.exists():
            from app.core.paths import bundle_root

            default = bundle_root() / "packaging" / "mcp_servers.default.json"
            if default.exists():
                self.config_file.parent.mkdir(parents=True, exist_ok=True)
                self.config_file.write_text(default.read_text(encoding="utf-8"), encoding="utf-8")
        if not self.config_file.exists():
            return {}
        try:
            raw = json.loads(self.config_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            log.error("MCP config unreadable: %s", exc)
            return {}
        specs: Dict[str, ServerSpec] = {}
        for sid, item in (raw.get("servers") or {}).items():
            specs[sid] = ServerSpec(
                id=sid,
                description=item.get("description", ""),
                command=item.get("command", ""),
                args=list(item.get("args", [])),
                enabled=bool(item.get("enabled", False)),
                optional_env=list(item.get("optional_env", [])),
                required_env=list(item.get("required_env", [])),
                license=item.get("license", ""),
                verified=item.get("verified", ""),
            )
        return specs

    def set_workspace(self, workspace: str) -> None:
        """Switch to another project. Running servers are stopped first."""
        self.stop_all()
        self.workspace = workspace

    # ------------------------------------------------------------------ control
    def _resolved_args(self, spec: ServerSpec) -> List[str]:
        return [a.replace("{workspace}", self.workspace) for a in spec.args]

    def _env_for(self, spec: ServerSpec) -> Optional[str]:
        missing = [name for name in spec.required_env if not os.environ.get(name)]
        return ", ".join(missing) if missing else None

    def start_one(self, sid: str) -> ServerStatus:
        spec = self.specs.get(sid)
        if spec is None:
            raise KeyError(f"unknown MCP server: {sid}")
        if sid in self.clients and self.clients[sid].running:
            return self.status[sid]
        if shutil.which(spec.command) is None:
            status = ServerStatus(sid, "missing-node",
                                  f"'{spec.command}' was not found. Install Node.js LTS and restart the app.")
            self.status[sid] = status
            return status
        missing = self._env_for(spec)
        if missing:
            status = ServerStatus(sid, "missing-env", f"Set these environment variables first: {missing}")
            self.status[sid] = status
            return status
        if "{workspace}" in " ".join(spec.args) and not self.workspace:
            status = ServerStatus(sid, "failed", "open a project first (this server needs a workspace folder)")
            self.status[sid] = status
            return status
        env = {name: os.environ[name] for name in spec.optional_env if os.environ.get(name)}
        client = MCPClient(sid, spec.command, self._resolved_args(spec), env=env,
                           cwd=self.workspace or None, request_timeout=120)
        try:
            client.start()
            client.list_tools()
        except (MCPError, OSError, ValueError) as exc:
            client.close()
            tail = " | ".join(client.stderr_tail[-3:])
            status = ServerStatus(sid, "failed", f"{exc}" + (f" — {tail}" if tail else ""))
            self.status[sid] = status
            log.error("MCP %s failed to start: %s", sid, status.detail)
            return status
        self.clients[sid] = client
        status = ServerStatus(sid, "running", f"{len(client.tools)} tools", [t["name"] for t in client.tools])
        self.status[sid] = status
        log.info("MCP %s running with %d tools", sid, len(client.tools))
        return status

    def start_enabled(self, on_status: Optional[Callable[[ServerStatus], None]] = None) -> List[ServerStatus]:
        results = []
        with self._lock:
            for sid, spec in self.specs.items():
                if not spec.enabled:
                    continue
                status = self.start_one(sid)
                results.append(status)
                if on_status:
                    on_status(status)
        return results

    def stop_one(self, sid: str) -> None:
        client = self.clients.pop(sid, None)
        if client:
            client.close()
        self.status[sid] = ServerStatus(sid, "stopped", "stopped")

    def stop_all(self) -> None:
        for sid in list(self.clients):
            self.stop_one(sid)

    # ------------------------------------------------------------------ use
    def call(self, sid: str, tool: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        client = self.clients.get(sid)
        if client is None or not client.running:
            raise MCPError(f"MCP server {sid} is not running")
        return client.call_tool(tool, arguments)

    def find_tool(self, tool: str) -> List[str]:
        return [sid for sid, st in self.status.items() if tool in st.tools]
