"""Heuristic command risk classification.

This is a safety aid, not a sandbox.  It identifies destructive, system-wide,
or clearly high-risk commands so the UI can ask for confirmation before the
terminal executes them.  The classifier is intentionally conservative: an
unrecognised command is treated as *medium* risk when it can affect the
filesystem outside the workspace.
"""

from __future__ import annotations

import os
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from app.core.paths import PortablePaths


class RiskLevel:
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    BLOCKED = "blocked"


@dataclass
class CommandRisk:
    level: str
    reasons: List[str] = field(default_factory=list)
    categories: List[str] = field(default_factory=list)

    @property
    def needs_confirmation(self) -> bool:
        return self.level in (RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.BLOCKED)

    def __bool__(self) -> bool:  # convenient: truthy when risky
        return self.needs_confirmation


_SHELL_SEPARATORS = re.compile(r"&&|\|\||[;\n]|(?<!\|)\|(?!\|)")

_DESTRUCTIVE = [
    (re.compile(r"\brm\b.*(-[a-zA-Z]*[rfRF][a-zA-Z]*|--force|--recursive)"), "forceful recursive delete"),
    (re.compile(r"\brm\b(?!.*-)"), "delete files"),
    (re.compile(r"\brmdir\b.*\s/[sSqQ]\b", re.I), "recursive directory delete"),
    (re.compile(r"\bdel\b.*\s/[fFqQsS]\b", re.I), "forced delete"),
    (re.compile(r"\bformat\b", re.I), "disk formatting"),
    (re.compile(r"\bdiskpart\b", re.I), "partition editing"),
    (re.compile(r"\bshutdown\b", re.I), "system shutdown"),
    (re.compile(r"\btaskkill\b", re.I), "process termination"),
    (re.compile(r"\bkill\b(?!.*pytest)"), "process termination"),
    (re.compile(r"\bgit\s+clean\b"), "git clean"),
    (re.compile(r"\bgit\s+reset\s+--hard\b"), "hard git reset"),
    (re.compile(r"\bgit\s+checkout\s+(--\s*\.|\.\s*$)"), "discard working tree"),
    (re.compile(r"\bgit\s+push\s+.*(--force|-f)\b"), "force push"),
    (re.compile(r"\bfsutil\b", re.I), "filesystem utility"),
    (re.compile(r"\bmkfs\b", re.I), "filesystem creation"),
    (re.compile(r"\bdd\b.*of="), "raw disk write"),
    (re.compile(r"\breg\s+(delete|add)\b", re.I), "registry modification"),
    (re.compile(r"\bnetsh\b", re.I), "network configuration"),
    (re.compile(r"\bsc\s+(delete|stop)\b", re.I), "service control"),
    (re.compile(r"\bpip3?\s+uninstall\b"), "package uninstall"),
    (re.compile(r"\bnpm\s+(unpublish|deprecate)\b"), "package registry change"),
    (re.compile(r"\bcargo\s+clean\b"), "cargo clean"),
    (re.compile(r"\bRemove-Item\b.*-Recurse"), "recursive PowerShell delete"),
]

_NETWORK = re.compile(
    r"\b(curl|wget|ssh|sftp|ftp|telnet|nc|ncat|netcat|scp|rsync|git\s+(push|fetch|pull|clone)|"
    r"pip\s+install|pip3\s+install|npm\s+(install|i|ci)|yarn\s+add|pnpm\s+add|cargo\s+install|"
    r"dotnet\s+add\s+package|composer\s+(require|install))\b"
)

_OUTSIDE_WRITE = re.compile(
    r"(?P<path>(?:[A-Za-z]:[\\/][^\s\"']+)|(?:/[^\s\"']+)|(?:~\/[^\s\"']+))"
)


def split_commands(command: str) -> List[str]:
    return [part.strip() for part in _SHELL_SEPARATORS.split(command or "") if part.strip()]


def _classify_segment(segment: str, workspace: Path | None, blocked: List[str]) -> CommandRisk:
    reasons: List[str] = []
    categories: List[str] = []
    level = RiskLevel.LOW

    lowered = segment.lower().strip()

    for blocked_cmd in blocked or []:
        if blocked_cmd and blocked_cmd.lower() in lowered:
            return CommandRisk(RiskLevel.BLOCKED, [f"matches blocked command: {blocked_cmd}"], ["blocked"])

    for pattern, label in _DESTRUCTIVE:
        if pattern.search(segment):
            reasons.append(label)
            categories.append("destructive")
            level = RiskLevel.HIGH

    if _NETWORK.search(segment):
        reasons.append("network or package download")
        categories.append("network")
        if level == RiskLevel.LOW:
            level = RiskLevel.MEDIUM

    # Detect write/delete arguments that point outside the workspace.
    if workspace is not None:
        try:
            tokens = shlex.split(segment, posix=(os.name != "nt"))
        except ValueError:
            tokens = segment.split()
        for token in tokens[1:]:
            match = _OUTSIDE_WRITE.search(token)
            if not match:
                continue
            raw = match.group("path")
            candidate = Path(raw).expanduser()
            if not candidate.is_absolute():
                continue
            try:
                candidate.resolve().relative_to(workspace.resolve())
            except (ValueError, OSError):
                reasons.append(f"targets a path outside the workspace: {raw}")
                categories.append("outside-workspace")
                level = RiskLevel.HIGH
                break

    if not reasons:
        reasons.append("routine command")
    return CommandRisk(level, reasons, categories)


def classify_command(
    command: str,
    workspace: os.PathLike[str] | str | None = None,
    blocked: List[str] | None = None,
) -> CommandRisk:
    """Return the highest risk across all shell segments in *command*."""
    segments = split_commands(command)
    if not segments:
        return CommandRisk(RiskLevel.LOW, ["empty command"], [])
    workspace_path = Path(workspace) if workspace else None
    worst = CommandRisk(RiskLevel.LOW)
    order = {RiskLevel.LOW: 0, RiskLevel.MEDIUM: 1, RiskLevel.HIGH: 2, RiskLevel.BLOCKED: 3}
    for segment in segments:
        risk = _classify_segment(segment, workspace_path, blocked or [])
        if order[risk.level] > order[worst.level]:
            worst = risk
        elif risk.level == worst.level:
            for reason in risk.reasons:
                if reason not in worst.reasons:
                    worst.reasons.append(reason)
            for category in risk.categories:
                if category not in worst.categories:
                    worst.categories.append(category)
    return worst
