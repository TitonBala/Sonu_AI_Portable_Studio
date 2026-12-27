"""Exports a diagnostics ZIP into Exports/. Logs are re-redacted before writing."""

from __future__ import annotations

import json
import platform
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Optional

from app.core.logging import redact_text
from app.core.paths import PortablePaths
from app.version import version_string


def export_diagnostics(paths: PortablePaths, hardware_summary: Optional[str] = None) -> Path:
    paths.exports.mkdir(parents=True, exist_ok=True)
    target = paths.exports / f"diagnostics-{datetime.now():%Y%m%d-%H%M%S}.zip"
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        info = {
            "app": version_string(),
            "python": sys.version,
            "platform": platform.platform(),
            "portable_root": str(paths.root),
            "generated": datetime.now().isoformat(timespec="seconds"),
        }
        zf.writestr("system.json", json.dumps(info, indent=2))
        if hardware_summary:
            zf.writestr("hardware.txt", redact_text(hardware_summary))
        for log in sorted(paths.logs.glob("*.log*")):
            if log.is_file():
                text = log.read_text(encoding="utf-8", errors="replace")
                zf.writestr(f"logs/{log.name}", redact_text(text))
        config = paths.config / "config.json"
        if config.is_file():
            zf.writestr("config.json", redact_text(config.read_text(encoding="utf-8", errors="replace")))
    return target
