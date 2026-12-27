"""Filesystem containment checks.

All agent and terminal file operations must stay inside the selected project
workspace unless the user explicitly grants an exception.  These helpers are
the single enforcement point for that rule.
"""

from __future__ import annotations

import os
import re
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Iterable

_DRIVE_RE = re.compile(r"^[A-Za-z]:[\\/]")
_UNC_RE = re.compile(r"^\\\\")
_TRAVERSAL_RE = re.compile(r"(^|[\\/])\.\.([\\/]|$)")


class UnsafePathError(PermissionError):
    """Raised when a path escapes the permitted workspace."""


class PathValidator:
    def __init__(self, workspace_root: os.PathLike[str] | str) -> None:
        self.root = Path(workspace_root).resolve()
        if not self.root.exists():
            self.root.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    def is_inside(self, path: os.PathLike[str] | str) -> bool:
        try:
            candidate = Path(path).resolve()
        except OSError:
            return False
        try:
            candidate.relative_to(self.root)
            return True
        except ValueError:
            return False

    def assert_inside(self, path: os.PathLike[str] | str) -> Path:
        candidate = Path(path)
        if not candidate.is_absolute():
            candidate = self.root / candidate
        candidate = candidate.resolve()
        if not self.is_inside(candidate):
            raise UnsafePathError(f"path escapes workspace: {path}")
        return candidate

    def validate_relative(self, relative: str) -> Path:
        """Validate a user/agent supplied relative path and return its target."""
        if not isinstance(relative, str) or not relative.strip():
            raise UnsafePathError("empty path")
        if "\x00" in relative:
            raise UnsafePathError("path contains NUL byte")
        if _DRIVE_RE.match(relative) or _UNC_RE.match(relative) or relative.startswith("/"):
            raise UnsafePathError(f"absolute paths are not allowed: {relative}")
        if _TRAVERSAL_RE.search(relative):
            raise UnsafePathError(f"path traversal is not allowed: {relative}")
        # Normalise both separators so Windows-style input is safe on POSIX.
        normalised = relative.replace("\\", "/")
        parts = [part for part in normalised.split("/") if part not in ("", ".")]
        if not parts or any(part == ".." for part in parts):
            raise UnsafePathError(f"invalid relative path: {relative}")
        return self.assert_inside(self.root.joinpath(*parts))

    # ------------------------------------------------------------------
    def safe_join(self, *parts: str) -> Path:
        return self.assert_inside(self.root.joinpath(*parts))

    def iter_safe_files(self, root: os.PathLike[str] | str | None = None) -> Iterable[Path]:
        base = self.assert_inside(root) if root is not None else self.root
        if not base.exists():
            return []
        for path in sorted(base.rglob("*")):
            if path.is_file():
                yield path

    def relative_name(self, path: os.PathLike[str] | str) -> str:
        target = self.assert_inside(path)
        return target.relative_to(self.root).as_posix()


def looks_like_absolute(path: str) -> bool:
    return bool(_DRIVE_RE.match(path) or _UNC_RE.match(path) or path.startswith("/"))
