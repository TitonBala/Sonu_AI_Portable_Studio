"""PySide6 installer wizard.

Pages: 1) choose removable drive  2) read warning and type confirmation
3) install (format + copy) with real progress  4) result.
Nothing is formatted until the user types the exact confirmation text.
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication, QComboBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QProgressBar, QPushButton, QVBoxLayout, QWidget, QFileDialog,
)

from installer import installer_core as core

STYLE = """
QWidget { background:#0b0b0c; color:#e9e6e7; font-family:'Segoe UI',sans-serif; font-size:13px; }
QLabel#title { font-size:20px; font-weight:600; }
QLabel#warn { color:#f0b5c2; font-weight:600; }
QComboBox, QLineEdit { background:#141316; border:1px solid #2a2629; border-radius:6px; padding:6px; }
QPushButton { background:#1a181b; border:1px solid #332e32; border-radius:6px; padding:8px 14px; }
QPushButton:disabled { color:#5d5559; }
QPushButton#danger { background:#7a1f33; border-color:#9b2a43; color:#fbeef1; font-weight:600; }
QProgressBar { background:#141316; border:1px solid #2a2629; border-radius:6px; text-align:center; }
QProgressBar::chunk { background:#7a1f33; }
"""


class InstallWorker(QThread):
    progress = Signal(str, int)
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, drive: core.DriveInfo, payload: Path, filesystem: str) -> None:
        super().__init__()
        self.drive = drive
        self.payload = payload
        self.filesystem = filesystem

    def run(self) -> None:
        try:
            self.progress.emit(f"Formatting {self.drive.letter}: as {self.filesystem}", 5)
            core.format_drive(self.drive, self.filesystem)
            target = Path(self.drive.root)
            exe = core.install_payload(self.payload, target, lambda m, p: self.progress.emit(m, p))
            self.finished_ok.emit(str(exe))
        except Exception as exc:  # show the real error, never hide it
            self.failed.emit(f"{exc}\n\n{traceback.format_exc(limit=3)}")


class InstallerWindow(QWidget):
    def __init__(self, payload: Path) -> None:
        super().__init__()
        self.payload = payload
        self.drives: list[core.DriveInfo] = []
        self.worker: InstallWorker | None = None
        self.setWindowTitle("Sonu AI Portable Studio — Installer")
        self.resize(640, 460)
        self.setStyleSheet(STYLE)
        self._build()
        self.refresh_drives()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(10)
        title = QLabel("Install to USB drive")
        title.setObjectName("title")
        layout.addWidget(title)

        layout.addWidget(QLabel("1. Select the USB drive or pendrive:"))
        row = QHBoxLayout()
        self.drive_box = QComboBox()
        self.drive_box.currentIndexChanged.connect(self._update_state)
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.refresh_drives)
        row.addWidget(self.drive_box, 1)
        row.addWidget(self.refresh_btn)
        layout.addLayout(row)

        self.empty_note = QLabel("")
        self.empty_note.setWordWrap(True)
        layout.addWidget(self.empty_note)

        self.warning = QLabel(
            "WARNING: Installing will FORMAT the selected drive. All files on it will be permanently erased. "
            "Copy anything you need first."
        )
        self.warning.setObjectName("warn")
        self.warning.setWordWrap(True)
        layout.addWidget(self.warning)

        self.fs_box = QComboBox()
        self.fs_box.addItems(list(core.ALLOWED_FILESYSTEMS))
        layout.addWidget(QLabel("File system:"))
        layout.addWidget(self.fs_box)

        self.confirm_label = QLabel("")
        self.confirm_label.setWordWrap(True)
        layout.addWidget(self.confirm_label)
        self.confirm_edit = QLineEdit()
        self.confirm_edit.setPlaceholderText("Type the confirmation text shown above")
        self.confirm_edit.textChanged.connect(self._update_state)
        layout.addWidget(self.confirm_edit)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        layout.addStretch(1)
        buttons = QHBoxLayout()
        self.cancel_btn = QPushButton("Close")
        self.cancel_btn.clicked.connect(self.close)
        self.install_btn = QPushButton("Format and install")
        self.install_btn.setObjectName("danger")
        self.install_btn.clicked.connect(self._start_install)
        buttons.addStretch(1)
        buttons.addWidget(self.cancel_btn)
        buttons.addWidget(self.install_btn)
        layout.addLayout(buttons)

    # ------------------------------------------------------------------
    def refresh_drives(self) -> None:
        self.drives = core.list_drives_windows()
        self.drive_box.blockSignals(True)
        self.drive_box.clear()
        eligible = core.eligible_drives(self.drives)
        for drive in eligible:
            self.drive_box.addItem(drive.display, drive)
        self.drive_box.blockSignals(False)
        if not eligible:
            if sys.platform != "win32":
                self.empty_note.setText("Drive detection works only on Windows.")
            else:
                self.empty_note.setText(
                    "No eligible USB drive found. Plug in a pendrive or USB SSD (at least 8 GB) and press Refresh. "
                    "Fixed internal disks are never shown."
                )
        else:
            self.empty_note.setText("")
        self._update_state()

    def _selected(self) -> core.DriveInfo | None:
        if self.drive_box.count() == 0:
            return None
        return self.drive_box.currentData()

    def _update_state(self) -> None:
        drive = self._selected()
        busy = self.worker is not None and self.worker.isRunning()
        if drive is None:
            self.confirm_label.setText("")
            self.install_btn.setEnabled(False)
            return
        self.confirm_label.setText(f"To confirm, type exactly:  {core.confirmation_text(drive)}")
        ok = core.confirmation_matches(drive, self.confirm_edit.text())
        self.install_btn.setEnabled(ok and not busy)
        self.drive_box.setEnabled(not busy)
        self.refresh_btn.setEnabled(not busy)

    def _start_install(self) -> None:
        drive = self._selected()
        if drive is None or not core.confirmation_matches(drive, self.confirm_edit.text()):
            return
        fresh = next((d for d in core.list_drives_windows() if d.letter == drive.letter), None)
        if fresh is None or not core.eligibility(fresh)[0]:
            QMessageBox.critical(self, "Drive changed", "The selected drive is no longer eligible. Refresh and try again.")
            self.refresh_drives()
            return
        if fresh.total_bytes != drive.total_bytes or fresh.label != drive.label:
            QMessageBox.critical(self, "Drive changed", "The drive changed since you selected it. Refresh and confirm again.")
            self.refresh_drives()
            return
        if not self.payload.is_file():
            QMessageBox.critical(self, "Missing payload", f"Installer payload not found:\n{self.payload}")
            return
        self.worker = InstallWorker(fresh, self.payload, self.fs_box.currentText())
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.install_btn.setEnabled(False)
        self.worker.start()
        self._update_state()

    def _on_progress(self, message: str, percent: int) -> None:
        self.status.setText(message)
        self.progress.setValue(percent)

    def _on_done(self, exe: str) -> None:
        self.status.setText(f"Installed. Start the app with: {exe}")
        self.progress.setValue(100)
        self._update_state()
        QMessageBox.information(self, "Installed", f"Sonu AI Portable Studio is installed.\n\n{exe}\n\n"
                                "Copy your .gguf model into the Models\\GGUF folder on that drive.")

    def _on_failed(self, message: str) -> None:
        self.status.setText("Installation failed. See details below.")
        self.progress.setValue(0)
        QMessageBox.critical(self, "Installation failed", message)
        self._update_state()


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    payload = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "payload" / "SonuAI-payload.zip"
    if not payload.is_file():
        alt = Path(__file__).resolve().parent / "payload" / "SonuAI-payload.zip"
        payload = alt if alt.is_file() else payload
    window = InstallerWindow(payload)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
