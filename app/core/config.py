"""Portable application configuration.

Configuration lives in ``Config/config.json`` inside the portable directory.
Writes are atomic (temp file + ``os.replace``) and a corrupted file is never
silently discarded: it is moved to ``Backups/`` and a fresh default config is
created, so a bad shutdown cannot leave the application unstartable.
"""

from __future__ import annotations

import json
import os
import shutil
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict

from app.core.paths import PortablePaths


@dataclass
class InferenceSettings:
    context_size: int = 2048
    max_tokens: int = 2048
    temperature: float = 0.7
    top_p: float = 0.95
    top_k: int = 40
    repeat_penalty: float = 1.1
    threads: int = 0  # 0 = let the backend choose
    n_gpu_layers: int = -1  # -1 = automatic, 0 = CPU only
    batch_size: int = 512
    gpu_acceleration: str = "auto"  # auto | vulkan | cuda | cpu
    backend_preference: str = "auto"  # auto | llama-server | llama-cpp | onnx | transformers


@dataclass
class SecuritySettings:
    confirm_destructive_commands: bool = True
    confirm_high_risk_commands: bool = True
    block_outside_workspace_writes: bool = True
    allow_network_commands: bool = False
    max_attachment_mb: int = 25
    allowed_archive_extensions: list = field(
        default_factory=lambda: [".zip"]
    )
    blocked_commands: list = field(
        default_factory=lambda: [
            "format", "diskpart", "reg delete", "reg add", "netsh",
            "sc delete", "sc stop", "shutdown", "taskkill /f /im system",
            "del /f /q /s c:\\", "rd /s /q c:\\",
        ]
    )


@dataclass
class PrivacySettings:
    telemetry_enabled: bool = False
    crash_reports: bool = False
    share_diagnostics: bool = False


@dataclass
class UISettings:
    theme: str = "dark"  # dark | light
    font_size: int = 10
    show_welcome: bool = True
    last_project_id: str = ""


@dataclass
class APISettings:
    enabled: bool = False
    bind_host: str = "127.0.0.1"
    port: int = 0  # 0 = ephemeral
    require_auth: bool = True


@dataclass
class AppConfig:
    version: int = 1
    first_run: bool = True
    inference: InferenceSettings = field(default_factory=InferenceSettings)
    security: SecuritySettings = field(default_factory=SecuritySettings)
    privacy: PrivacySettings = field(default_factory=PrivacySettings)
    ui: UISettings = field(default_factory=UISettings)
    api: APISettings = field(default_factory=APISettings)
    model_overrides: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    recent_models: list = field(default_factory=list)

    # ------------------------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AppConfig":
        data = dict(data or {})
        known = {
            "inference": InferenceSettings,
            "security": SecuritySettings,
            "privacy": PrivacySettings,
            "ui": UISettings,
            "api": APISettings,
        }
        kwargs: Dict[str, Any] = {}
        for key, value in data.items():
            if key in known and isinstance(value, dict):
                kwargs[key] = known[key](**value)
            else:
                kwargs[key] = value
        # Drop unknown top-level keys from older/newer versions gracefully.
        valid = set(cls.__dataclass_fields__.keys())
        return cls(**{k: v for k, v in kwargs.items() if k in valid})


class ConfigStore:
    """Thread-safe JSON config with atomic persistence."""

    def __init__(self, paths: PortablePaths) -> None:
        self.paths = paths
        self.path: Path = paths.config / "config.json"
        self._lock = threading.RLock()
        self._config = AppConfig()
        self._loaded = False

    # ------------------------------------------------------------------
    @property
    def config(self) -> AppConfig:
        return self._config

    def load(self) -> AppConfig:
        with self._lock:
            if not self.path.exists():
                self._config = AppConfig()
                self._loaded = True
                return self._config
            try:
                raw = self.path.read_text(encoding="utf-8")
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise ValueError("configuration root must be an object")
                self._config = AppConfig.from_dict(data)
            except (json.JSONDecodeError, ValueError, OSError, TypeError) as exc:
                self._recover_corrupt(exc)
            self._loaded = True
            return self._config

    def save(self, config: AppConfig | None = None) -> None:
        with self._lock:
            if config is not None:
                self._config = config
            self.paths.config.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".json.tmp")
            payload = json.dumps(self._config.to_dict(), indent=2, sort_keys=True)
            with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self.path)

    def update(self, mutator) -> AppConfig:
        with self._lock:
            mutator(self._config)
            self.save(self._config)
            return self._config

    # ------------------------------------------------------------------
    def _recover_corrupt(self, exc: Exception) -> None:
        backup_dir = self.paths.backups
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = ""
        try:
            from datetime import datetime

            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        except Exception:
            pass
        target = backup_dir / f"config.corrupt-{stamp or 'unknown'}.json"
        try:
            if self.path.exists():
                shutil.copy2(self.path, target)
        except OSError:
            target = None
        self._config = AppConfig()
        try:
            self.save(self._config)
        except OSError:
            pass
        # The caller installs the logger later; keep a marker for diagnostics.
        self.last_recovery = f"{exc.__class__.__name__}: {exc}; backup={target}"

    # ------------------------------------------------------------------
    def model_override(self, model_key: str) -> Dict[str, Any]:
        return dict(self._config.model_overrides.get(model_key, {}))

    def set_model_override(self, model_key: str, values: Dict[str, Any]) -> None:
        with self._lock:
            overrides = dict(self._config.model_overrides)
            merged = dict(overrides.get(model_key, {}))
            merged.update(values)
            overrides[model_key] = merged
            self._config.model_overrides = overrides
            self.save(self._config)
