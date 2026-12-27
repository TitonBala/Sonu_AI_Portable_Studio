"""Application entry point: portable startup, hardware detection, model selection."""

from __future__ import annotations

import faulthandler
import os
import sys
import traceback
from pathlib import Path

# Make the package importable both from source and from the frozen EXE.
_HERE = Path(__file__).resolve().parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))


def main(argv: list[str] | None = None) -> int:
    from app.core.paths import PortablePaths, set_paths
    from app.core.config import ConfigStore
    from app.core.logging import setup_logging, get_logger

    paths = PortablePaths()
    paths.ensure_structure()
    set_paths(paths)
    setup_logging(paths)
    log = get_logger("startup")
    log.info("Starting from %s", paths.root)

    crash_file = paths.logs / "crash.log"
    try:
        crash_handle = open(crash_file, "a", encoding="utf-8")
        faulthandler.enable(file=crash_handle)
    except OSError:
        pass

    store = ConfigStore(paths)
    store.load()
    if getattr(store, "last_recovery", None):
        log.warning("Config recovered: %s", store.last_recovery)

    from PySide6.QtWidgets import QApplication
    from app.hardware.detector import detect_hardware
    from app.ui.model_selection import ModelSelectionWindow

    app = QApplication.instance() or QApplication(sys.argv if argv is None else argv)
    app.setApplicationName("Sonu AI Portable Studio")

    hardware = detect_hardware(paths)
    window = ModelSelectionWindow(paths, hardware)
    window.show()
    return app.exec()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        # Show the real error instead of exiting silently.
        report = traceback.format_exc()
        try:
            from app.core.paths import PortablePaths
            logs = PortablePaths().logs
            logs.mkdir(parents=True, exist_ok=True)
            (logs / "fatal.log").write_text(report, encoding="utf-8")
        except Exception:
            pass
        print(report, file=sys.stderr)
        sys.exit(1)
