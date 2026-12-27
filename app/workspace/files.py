"""Workspace file operations. Every path is validated to stay inside the workspace.

Each write or delete first stores the previous content in a backup folder so the
change can be rolled back. Diffs are produced before a write so the user can review them.
"""

from __future__ import annotations

import difflib
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from app.security.validation import PathValidator

MAX_READ_BYTES = 2 * 1024 * 1024
SKIP_DIRS = {".git", "__pycache__", ".venv", ".venv-build", "node_modules"}


@dataclass
class TreeEntry:
    relpath: str
    is_dir: bool
    size: int


@dataclass
class Backup:
    relpath: str
    backup_file: Optional[Path]   # None when the file did not exist before
    created_at: float


class WorkspaceFiles:
    def __init__(self, root: str | Path, backup_dir: str | Path) -> None:
        self.validator = PathValidator(root)
        self.root = self.validator.root
        self.backup_dir = Path(backup_dir)
        self.history: List[Backup] = []

    # ------------------------------------------------------------------
    def tree(self, limit: int = 5000) -> List[TreeEntry]:
        entries: List[TreeEntry] = []
        for path in sorted(self.root.rglob("*")):
            rel = path.relative_to(self.root)
            if any(part in SKIP_DIRS for part in rel.parts):
                continue
            if path.is_dir():
                entries.append(TreeEntry(rel.as_posix(), True, 0))
            elif path.is_file():
                entries.append(TreeEntry(rel.as_posix(), False, path.stat().st_size))
            if len(entries) >= limit:
                break
        return entries

    def read(self, relpath: str) -> str:
        target = self.validator.validate_relative(relpath)
        if not target.is_file():
            raise FileNotFoundError(relpath)
        if target.stat().st_size > MAX_READ_BYTES:
            raise ValueError(f"file larger than {MAX_READ_BYTES // 1024 // 1024} MB is not opened in the editor")
        data = target.read_bytes()
        if b"\x00" in data[:8000]:
            raise ValueError("binary file: not opened in the text editor")
        return data.decode("utf-8", errors="replace")

    def diff(self, relpath: str, new_text: str) -> str:
        target = self.validator.validate_relative(relpath)
        old = target.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True) if target.is_file() else []
        return "".join(difflib.unified_diff(old, new_text.splitlines(keepends=True),
                                            fromfile=f"a/{relpath}", tofile=f"b/{relpath}"))

    # ------------------------------------------------------------------
    def _backup(self, target: Path, relpath: str) -> Backup:
        stamp = f"{time.time_ns()}"
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        if target.is_file():
            dest = self.backup_dir / f"{stamp}-{relpath.replace('/', '__')}"
            shutil.copy2(target, dest)
            entry = Backup(relpath, dest, time.time())
        else:
            entry = Backup(relpath, None, time.time())
        self.history.append(entry)
        return entry

    def write(self, relpath: str, text: str) -> Backup:
        target = self.validator.validate_relative(relpath)
        target.parent.mkdir(parents=True, exist_ok=True)
        entry = self._backup(target, relpath)
        tmp = target.with_name(target.name + ".sonuai-tmp")
        tmp.write_text(text, encoding="utf-8", newline="\n")
        tmp.replace(target)
        return entry

    def create(self, relpath: str, text: str = "") -> Backup:
        target = self.validator.validate_relative(relpath)
        if target.exists():
            raise FileExistsError(relpath)
        return self.write(relpath, text)

    def delete(self, relpath: str) -> Backup:
        target = self.validator.validate_relative(relpath)
        if not target.is_file():
            raise FileNotFoundError(relpath)
        entry = self._backup(target, relpath)
        target.unlink()
        return entry

    def rollback_last(self) -> Backup:
        if not self.history:
            raise RuntimeError("nothing to roll back")
        entry = self.history.pop()
        target = self.validator.validate_relative(entry.relpath)
        if entry.backup_file is None:
            if target.is_file():
                target.unlink()
        else:
            shutil.copy2(entry.backup_file, target)
        return entry

    def search(self, needle: str, limit: int = 200) -> List[tuple]:
        """Return (relpath, line_number, line) for case-insensitive matches in text files."""
        if not needle:
            return []
        hits: List[tuple] = []
        for path in self.root.rglob("*"):
            rel = path.relative_to(self.root)
            if any(part in SKIP_DIRS for part in rel.parts) or not path.is_file():
                continue
            if path.stat().st_size > MAX_READ_BYTES:
                continue
            try:
                data = path.read_bytes()
            except OSError:
                continue
            if b"\x00" in data[:8000]:
                continue
            for number, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
                if needle.lower() in line.lower():
                    hits.append((rel.as_posix(), number, line.strip()[:200]))
                    if len(hits) >= limit:
                        return hits
        return hits
