"""Portable path resolution.

The application must never hardcode a drive letter or a user profile path.
Every persistent location is resolved relative to the directory that contains
the running executable (``SonuAI.exe`` in a deployed portable install, or the
repository root when running from source).

An explicit override is supported through the ``SONUAI_PORTABLE_ROOT``
environment variable.  It is intended for development and automated tests and
is never required in normal use.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Dict, Iterable


class PortablePaths:
    """Resolved, absolute locations for the portable application."""

    #: Top-level folders that must exist in a portable installation.
    REQUIRED_DIRS: Iterable[str] = (
        "Models",
        "Models/GGUF",
        "Models/Safetensors",
        "Models/ONNX",
        "Models/Custom",
        "Models/ModelRegistry",
        "Runtime",
        "Runtime/Inference",
        "Runtime/Vulkan",
        "Runtime/Python",
        "Runtime/Dependencies",
        "Projects",
        "Workspace",
        "Config",
        "Database",
        "Logs",
        "Cache",
        "Exports",
        "Backups",
    )

    def __init__(self, root: os.PathLike[str] | str | None = None) -> None:
        self.root: Path = Path(self._resolve_root(root)).resolve()
        self.models = self.root / "Models"
        self.model_dirs: Dict[str, Path] = {
            "GGUF": self.models / "GGUF",
            "Safetensors": self.models / "Safetensors",
            "ONNX": self.models / "ONNX",
            "Custom": self.models / "Custom",
        }
        self.model_registry_dir = self.models / "ModelRegistry"
        self.runtime = self.root / "Runtime"
        self.runtime_inference = self.runtime / "Inference"
        self.runtime_vulkan = self.runtime / "Vulkan"
        self.runtime_python = self.runtime / "Python"
        self.runtime_dependencies = self.runtime / "Dependencies"
        self.projects = self.root / "Projects"
        self.workspace = self.root / "Workspace"
        self.config = self.root / "Config"
        self.database = self.root / "Database"
        self.logs = self.root / "Logs"
        self.cache = self.root / "Cache"
        self.exports = self.root / "Exports"
        self.backups = self.root / "Backups"

    # ------------------------------------------------------------------
    @staticmethod
    def _resolve_root(explicit: os.PathLike[str] | str | None) -> str:
        if explicit is not None:
            return str(explicit)
        env_root = os.environ.get("SONUAI_PORTABLE_ROOT")
        if env_root:
            return env_root
        if getattr(sys, "frozen", False):
            # PyInstaller onedir: sys.executable is <portable-root>/SonuAI.exe
            return str(Path(sys.executable).resolve().parent)
        # Running from source: app/core/paths.py -> repository root
        return str(Path(__file__).resolve().parents[2])

    # ------------------------------------------------------------------
    def ensure_structure(self) -> None:
        """Create every required folder if it does not already exist."""
        for relative in self.REQUIRED_DIRS:
            (self.root / relative).mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    def resolve(self, relative: os.PathLike[str] | str) -> Path:
        """Resolve a path relative to the portable root."""
        candidate = Path(relative)
        if not candidate.is_absolute():
            candidate = self.root / candidate
        return candidate.resolve()

    def is_within(self, child: os.PathLike[str] | str, parent: os.PathLike[str] | str) -> bool:
        """True when *child* is *parent* or lives underneath it."""
        try:
            child_path = Path(child).resolve()
            parent_path = Path(parent).resolve()
            child_path.relative_to(parent_path)
            return True
        except (ValueError, OSError):
            return False

    def is_within_root(self, path: os.PathLike[str] | str) -> bool:
        return self.is_within(path, self.root)

    # ------------------------------------------------------------------
    def describe(self) -> Dict[str, str]:
        return {
            "root": str(self.root),
            "models": str(self.models),
            "projects": str(self.projects),
            "workspace": str(self.workspace),
            "config": str(self.config),
            "database": str(self.database),
            "logs": str(self.logs),
            "frozen": str(getattr(sys, "frozen", False)),
        }


def bundle_root() -> Path:
    """Where read-only bundled resources live: PyInstaller's extraction folder, or the repo root."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parents[2]


_DEFAULT: PortablePaths | None = None


def get_paths() -> PortablePaths:
    """Return the process-wide path resolver, creating it on first use."""
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = PortablePaths()
    return _DEFAULT


def set_paths(paths: PortablePaths) -> None:
    global _DEFAULT
    _DEFAULT = paths
