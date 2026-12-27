"""Model selection screen shown on every launch.

Lists models discovered in Models/ with real metadata. Nothing is selected
automatically: the user must click a row and press "Start Model". Starting the
model is not implemented yet, so the button reports that honestly.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QHeaderView,
)

from app.core.paths import PortablePaths
from app.hardware.detector import HardwareInfo
from app.model_manager.discovery import ModelEntry, scan_models
from app.version import APP_NAME, VERSION

EMPTY_MESSAGE = "No AI models found. Please copy your AI model into the Models folder."

STYLE = """
QWidget { background:#0b0b0c; color:#e9e6e7; font-family:'Segoe UI',sans-serif; font-size:13px; }
QLabel#title { font-size:20px; font-weight:600; color:#f1eded; }
QLabel#muted { color:#8d8489; }
QLabel#warn { color:#e7a6b4; font-size:14px; }
QTableWidget { background:#141316; border:1px solid #2a2629; gridline-color:#211f22; selection-background-color:#4a1d28; }
QHeaderView::section { background:#1a181b; color:#b9b0b4; border:none; border-bottom:1px solid #2a2629; padding:6px; }
QPushButton { background:#1a181b; border:1px solid #332e32; border-radius:6px; padding:8px 14px; }
QPushButton:hover { border-color:#8a2a3d; }
QPushButton:disabled { color:#5d5559; }
QPushButton#primary { background:#7a1f33; border-color:#9b2a43; color:#fbeef1; font-weight:600; }
QPushButton#primary:disabled { background:#2a1a1f; border-color:#2a1a1f; color:#6b5a60; }
"""

COLUMNS = ["Model file", "Format", "Size", "Quantization", "Architecture", "Compatibility"]


class ModelSelectionWindow(QWidget):
    def __init__(self, paths: PortablePaths, hardware: HardwareInfo | None = None) -> None:
        super().__init__()
        self.paths = paths
        self.hardware = hardware
        self.entries: list[ModelEntry] = []
        self.setWindowTitle(f"{APP_NAME} v{VERSION} — Select a model")
        self.resize(980, 600)
        self.setStyleSheet(STYLE)
        self._build()
        self.refresh()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        title = QLabel("Select a model")
        title.setObjectName("title")
        layout.addWidget(title)

        self.hw_label = QLabel()
        self.hw_label.setObjectName("muted")
        self.hw_label.setWordWrap(True)
        layout.addWidget(self.hw_label)

        self.empty_label = QLabel(EMPTY_MESSAGE)
        self.empty_label.setObjectName("warn")
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.empty_label)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._on_selection)
        layout.addWidget(self.table, 1)

        self.detail = QLabel("")
        self.detail.setObjectName("muted")
        self.detail.setWordWrap(True)
        layout.addWidget(self.detail)

        buttons = QHBoxLayout()
        self.open_btn = QPushButton("Open Models folder")
        self.open_btn.clicked.connect(self.open_models_folder)
        self.rescan_btn = QPushButton("Rescan")
        self.rescan_btn.clicked.connect(self.refresh)
        self.start_btn = QPushButton("Start Model")
        self.start_btn.setObjectName("primary")
        self.start_btn.setEnabled(False)
        self.start_btn.clicked.connect(self._start_model)
        self.studio_btn = QPushButton("Open Coding Studio without AI")
        self.studio_btn.setToolTip("Projects, files, terminal and settings work without a model. AI chat and the agent need a loaded model, which is not implemented yet.")
        self.studio_btn.clicked.connect(self._open_studio)
        buttons.addWidget(self.open_btn)
        buttons.addWidget(self.rescan_btn)
        buttons.addStretch(1)
        buttons.addWidget(self.studio_btn)
        buttons.addWidget(self.start_btn)
        layout.addLayout(buttons)

        if self.hardware is not None:
            gpu = self.hardware.primary_gpu
            gpu_text = gpu.name if gpu else "unknown"
            vulkan = "available" if (self.hardware.vulkan and self.hardware.vulkan.available) else "not available"
            ram_gb = self.hardware.memory_total / (1024 ** 3)
            self.hw_label.setText(
                f"CPU: {self.hardware.cpu.name} · RAM: {ram_gb:.1f} GB · GPU: {gpu_text} · Vulkan: {vulkan}"
            )

    # ------------------------------------------------------------------
    def refresh(self) -> None:
        self.entries = scan_models(self.paths)
        self.table.setRowCount(0)
        self.table.clearSelection()
        for row, entry in enumerate(self.entries):
            self.table.insertRow(row)
            values = [
                entry.path.name,
                entry.format,
                f"{entry.size_gib:.2f} GiB" if entry.size_bytes else "0",
                entry.quantization or "—",
                entry.architecture or "—",
                "Compatible (not yet loaded)" if entry.compatible else entry.status,
            ]
            for col, text in enumerate(values):
                item = QTableWidgetItem(text)
                item.setData(Qt.UserRole, row)
                self.table.setItem(row, col, item)
        has = bool(self.entries)
        self.empty_label.setVisible(not has)
        self.table.setVisible(has)
        self.detail.setText("" if has else "Models folder: " + str(self.paths.models))
        self.start_btn.setEnabled(False)

    def _on_selection(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            self.start_btn.setEnabled(False)
            self.detail.setText("")
            return
        entry = self.entries[rows[0].row()]
        self.start_btn.setEnabled(entry.compatible)
        notes = "; ".join(entry.errors) if entry.errors else entry.status
        self.detail.setText(f"{entry.path}\n{notes}")

    def selected_entry(self) -> ModelEntry | None:
        rows = self.table.selectionModel().selectedRows()
        return self.entries[rows[0].row()] if rows else None

    def _start_model(self) -> None:
        entry = self.selected_entry()
        if entry is None:
            return
        QMessageBox.information(
            self,
            "Model loading not implemented yet",
            f"'{entry.path.name}' was validated as a GGUF file with architecture '{entry.architecture}'.\n\n"
            "Loading through llama.cpp is not integrated in this build, so the model was not started. "
            "No other model was substituted.",
        )

    def _open_studio(self) -> None:
        from app.ui.studio import CodingStudio
        from app.hardware.detector import HardwareInfo

        summary = ""
        if self.hardware is not None:
            gpu = self.hardware.primary_gpu
            summary = (f"CPU: {self.hardware.cpu.name}\n"
                       f"RAM: {self.hardware.memory_total / (1024 ** 3):.1f} GB\n"
                       f"GPU: {gpu.name if gpu else 'unknown'}\n"
                       f"Vulkan: {'available' if (self.hardware.vulkan and self.hardware.vulkan.available) else 'not available'}\n"
                       f"Model: none loaded")
        self.studio = CodingStudio(self.paths, summary)
        self.studio.resize(1280, 800)
        self.studio.show()

    def open_models_folder(self) -> None:
        folder = str(self.paths.models)
        try:
            if sys.platform == "win32":
                os.startfile(folder)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
        except OSError as exc:
            QMessageBox.warning(self, "Could not open folder", f"{folder}\n\n{exc}")
