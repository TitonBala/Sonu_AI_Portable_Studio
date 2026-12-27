"""Coding Studio: project manager, file explorer + editor, terminal, settings, info panel.

Only features that are implemented are shown. AI chat, the agent and model
loading are NOT present yet, and the info panel says so.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QObject, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QStackedWidget,
    QTextEdit, QVBoxLayout, QWidget, QFormLayout, QGroupBox,
)

from app.core.logging import get_logger
from app.core.paths import PortablePaths
from app.diagnostics.export import export_diagnostics
from app.security.commands import RiskLevel
from app.terminal.runner import ApprovalRequired, CommandBlocked, CommandRunner
from app.ui.highlighter import CodeHighlighter, language_for
from app.version import APP_NAME, VERSION
from app.workspace.files import WorkspaceFiles
from app.workspace.projects import ProjectError, ProjectStore
from app.mcp.registry import MCPRegistry
from app.mcp.client import MCPError

log = get_logger("studio")

STUDIO_STYLE = """
QWidget { background:#0b0b0c; color:#e9e6e7; font-family:'Segoe UI',sans-serif; font-size:13px; }
QListWidget { background:#121114; border:1px solid #2a2629; border-radius:6px; padding:4px; }
QListWidget::item { padding:7px 8px; border-radius:4px; }
QListWidget::item:selected { background:#4a1d28; color:#fbeef1; }
QPlainTextEdit, QTextEdit, QLineEdit { background:#121114; border:1px solid #2a2629; border-radius:6px; padding:6px;
  font-family:'Cascadia Mono','Consolas',monospace; }
QPushButton { background:#1a181b; border:1px solid #332e32; border-radius:6px; padding:7px 12px; }
QPushButton:hover { border-color:#8a2a3d; }
QPushButton:disabled { color:#5d5559; }
QPushButton#primary { background:#7a1f33; border-color:#9b2a43; color:#fbeef1; font-weight:600; }
QGroupBox { border:1px solid #2a2629; border-radius:8px; margin-top:14px; padding:10px; }
QGroupBox::title { subcontrol-origin: margin; left:10px; padding:0 4px; color:#b9b0b4; }
QLabel#muted { color:#8d8489; }
QLabel#heading { font-size:16px; font-weight:600; }
"""


class Signals(QObject):
    output = Signal(str)
    finished = Signal(int)
    mcp_status = Signal(object)
    mcp_done = Signal()


class CodingStudio(QWidget):
    NAV = ["Projects", "File Explorer", "Terminal", "MCP Servers", "Settings"]

    def __init__(self, paths: PortablePaths, hardware_summary: str = "") -> None:
        super().__init__()
        self.paths = paths
        self.hardware_summary = hardware_summary
        self.store = ProjectStore(paths)
        self.project = None
        self.files: Optional[WorkspaceFiles] = None
        self.runner: Optional[CommandRunner] = None
        self.current_file: Optional[str] = None
        self.signals = Signals()
        self.signals.output.connect(self._append_terminal)
        self.signals.finished.connect(self._terminal_done)
        self.signals.mcp_status.connect(self._on_mcp_status)
        self.signals.mcp_done.connect(self._refresh_mcp_page)
        self.mcp = MCPRegistry(paths)
        self.setWindowTitle(f"{APP_NAME} {VERSION} — Coding Studio")
        self.setStyleSheet(STUDIO_STYLE)
        self._build()
        self._refresh_projects()
        self._refresh_info()

    # ------------------------------------------------------------------ layout
    def _build(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        splitter = QSplitter(Qt.Horizontal)

        self.nav = QListWidget()
        self.nav.setFixedWidth(170)
        for name in self.NAV:
            self.nav.addItem(QListWidgetItem(name))
        self.nav.currentRowChanged.connect(self._switch_page)

        self.pages = QStackedWidget()
        self.pages.addWidget(self._projects_page())
        self.pages.addWidget(self._files_page())
        self.pages.addWidget(self._terminal_page())
        self.pages.addWidget(self._mcp_page())
        self.pages.addWidget(self._settings_page())

        left = QWidget()
        left_l = QVBoxLayout(left)
        left_l.setContentsMargins(0, 0, 0, 0)
        left_l.addWidget(self.nav)
        self.active_label = QLabel("No project open")
        self.active_label.setObjectName("muted")
        self.active_label.setWordWrap(True)
        left_l.addWidget(self.active_label)

        splitter.addWidget(left)
        splitter.addWidget(self.pages)
        splitter.addWidget(self._info_panel())
        splitter.setSizes([190, 680, 250])
        root.addWidget(splitter)
        self.nav.setCurrentRow(0)

    # ------------------------------------------------------------- projects
    def _projects_page(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        self.project_list = QListWidget()
        self.project_list.currentRowChanged.connect(self._select_project_row)
        layout.addWidget(self.project_list, 1)

        form_box = QGroupBox("Project")
        form = QFormLayout(form_box)
        self.title_edit = QLineEdit()
        self.intro_edit = QPlainTextEdit()
        self.intro_edit.setPlaceholderText("Describe the project: goals, stack, constraints…")
        self.intro_edit.setMinimumHeight(120)
        self.new_workspace_label = QLabel("Default: a new folder inside Workspace/")
        self.new_workspace_label.setObjectName("muted")
        self.new_workspace_label.setWordWrap(True)
        self.new_workspace = ""
        pick_ws = QPushButton("Choose workspace folder…")
        pick_ws.clicked.connect(self._choose_workspace)
        create = QPushButton("Create project")
        create.setObjectName("primary")
        create.clicked.connect(self._create_project)
        save = QPushButton("Save changes")
        save.clicked.connect(self._save_project)
        form.addRow("Title", self.title_edit)
        form.addRow("Introduction", self.intro_edit)
        form.addRow(pick_ws, self.new_workspace_label)
        row = QHBoxLayout()
        row.addWidget(create)
        row.addWidget(save)
        form.addRow(row)

        att_box = QGroupBox("Attachments")
        att_l = QVBoxLayout(att_box)
        self.attach_list = QListWidget()
        att_l.addWidget(self.attach_list)
        btns = QHBoxLayout()
        add_file = QPushButton("Add file…")
        add_file.clicked.connect(self._add_attachment)
        add_zip = QPushButton("Import ZIP…")
        add_zip.clicked.connect(self._import_zip)
        open_ws = QPushButton("Open workspace folder")
        open_ws.clicked.connect(self._open_workspace_folder)
        delete = QPushButton("Delete project record")
        delete.clicked.connect(self._delete_project)
        for b in (add_file, add_zip, open_ws, delete):
            btns.addWidget(b)
        att_l.addLayout(btns)
        self.attach_note = QLabel("Attachments are copied into the portable folder. Deleting a project removes its record and copies, never workspace files.")
        self.attach_note.setObjectName("muted")
        self.attach_note.setWordWrap(True)
        att_l.addWidget(self.attach_note)

        right = QWidget()
        right_l = QVBoxLayout(right)
        right_l.setContentsMargins(0, 0, 0, 0)
        right_l.addWidget(form_box)
        right_l.addWidget(att_box, 1)
        layout.addWidget(right, 2)
        return page

    def _refresh_projects(self, select_id: Optional[str] = None) -> None:
        self.project_list.blockSignals(True)
        self.project_list.clear()
        for project in self.store.list():
            item = QListWidgetItem(project.title)
            item.setData(Qt.UserRole, project.id)
            self.project_list.addItem(item)
        self.project_list.blockSignals(False)
        target = select_id or (self.project.id if self.project else None)
        for row in range(self.project_list.count()):
            if self.project_list.item(row).data(Qt.UserRole) == target:
                self.project_list.setCurrentRow(row)
                break

    def _select_project_row(self, row: int) -> None:
        if row < 0:
            return
        project_id = self.project_list.item(row).data(Qt.UserRole)
        self._open_project(project_id)

    def _open_project(self, project_id: str) -> None:
        project = self.store.get(project_id)
        self.project = project
        self.files = WorkspaceFiles(project.workspace, self.paths.backups / project.id)
        self.runner = CommandRunner(project.workspace, blocked=_blocked_commands())
        self._start_mcp_for(project.workspace)
        self.title_edit.setText(project.title)
        self.intro_edit.setPlainText(project.intro)
        self.attach_list.clear()
        for att in project.attachments:
            self.attach_list.addItem(f"{att.name}  [{att.kind}, {att.size} bytes]")
        self.current_file = None
        self.editor.clear()
        self.editor_title.setText("No file open")
        self._refresh_files()
        self._refresh_info()
        self.active_label.setText(f"Open: {project.title}\n{project.workspace}")
        log.info("Opened project %s at %s", project.id, project.workspace)

    def _create_project(self) -> None:
        try:
            project = self.store.create(self.title_edit.text(), self.intro_edit.toPlainText(),
                                        workspace=self.new_workspace or None)
        except ProjectError as exc:
            QMessageBox.warning(self, "Cannot create project", str(exc))
            return
        self.new_workspace = ""
        self.new_workspace_label.setText("Default: a new folder inside Workspace/")
        self._refresh_projects(select_id=project.id)
        self._open_project(project.id)

    def _save_project(self) -> None:
        if not self.project:
            QMessageBox.information(self, "No project", "Create or select a project first.")
            return
        try:
            self.store.update(self.project.id, title=self.title_edit.text(), intro=self.intro_edit.toPlainText())
        except ProjectError as exc:
            QMessageBox.warning(self, "Cannot save", str(exc))
            return
        self._refresh_projects(select_id=self.project.id)
        self._refresh_info()

    def _choose_workspace(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose workspace folder")
        if folder:
            self.new_workspace = folder
            self.new_workspace_label.setText(f"Workspace: {folder}")

    def _need_project(self) -> bool:
        if not self.project:
            QMessageBox.information(self, "No project", "Create or select a project first.")
            return False
        return True

    def _add_attachment(self) -> None:
        if not self._need_project():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Add attachment",
                                              filter="Supported (*.png *.jpg *.jpeg *.gif *.bmp *.webp *.pdf *.txt *.md *.py *.php *.js *.html *.css *.json *.yaml *.yml *.xml *.sql *.csv *.env *.ini *.toml *.cfg *.ts *.tsx *.jsx);;All files (*)")
        if not path:
            return
        try:
            self.store.add_attachment(self.project.id, path)
        except (ProjectError, ValueError) as exc:
            QMessageBox.warning(self, "Attachment rejected", str(exc))
            return
        self._open_project(self.project.id)

    def _import_zip(self) -> None:
        if not self._need_project():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Import ZIP", filter="ZIP archive (*.zip)")
        if not path:
            return
        try:
            files = self.store.import_zip(self.project.id, path)
        except ProjectError as exc:
            QMessageBox.warning(self, "ZIP rejected", str(exc))
            return
        QMessageBox.information(self, "ZIP imported", f"{len(files)} file(s) extracted into workspace/imports/.")
        self._refresh_files()

    def _open_workspace_folder(self) -> None:
        if not self._need_project():
            return
        _open_in_explorer(self.project.workspace)

    def _delete_project(self) -> None:
        if not self._need_project():
            return
        answer = QMessageBox.question(
            self, "Delete project record",
            f"Remove '{self.project.title}' from Sonu AI Studio?\n\n"
            "Its record and copied attachments are deleted. Your workspace folder and its files are NOT deleted.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.store.delete(self.project.id)
        self.project = None
        self.files = None
        self.runner = None
        self.active_label.setText("No project open")
        self._refresh_projects()
        self._refresh_info()

    # --------------------------------------------------------------- files
    def _files_page(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        left = QWidget()
        left_l = QVBoxLayout(left)
        left_l.setContentsMargins(0, 0, 0, 0)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search project files…")
        self.search_edit.returnPressed.connect(self._search)
        self.file_list = QListWidget()
        self.file_list.itemDoubleClicked.connect(lambda item: self._open_file(item.data(Qt.UserRole)))
        self.file_list.itemClicked.connect(lambda item: self._open_file(item.data(Qt.UserRole)) if item.data(Qt.UserRole) else None)
        self.search_results = QListWidget()
        self.search_results.itemDoubleClicked.connect(self._open_search_hit)
        btns = QHBoxLayout()
        new_btn = QPushButton("New file")
        new_btn.clicked.connect(self._new_file)
        del_btn = QPushButton("Delete file")
        del_btn.clicked.connect(self._delete_file)
        for b in (new_btn, del_btn):
            btns.addWidget(b)
        left_l.addWidget(self.search_edit)
        left_l.addWidget(self.file_list, 3)
        left_l.addWidget(QLabel("Search results"))
        left_l.addWidget(self.search_results, 1)
        left_l.addLayout(btns)

        center = QWidget()
        center_l = QVBoxLayout(center)
        center_l.setContentsMargins(0, 0, 0, 0)
        head = QHBoxLayout()
        self.editor_title = QLabel("No file open")
        self.editor_title.setObjectName("heading")
        head.addWidget(self.editor_title, 1)
        self.diff_btn = QPushButton("Preview changes")
        self.diff_btn.clicked.connect(self._preview_diff)
        self.save_btn = QPushButton("Save (review diff)")
        self.save_btn.setObjectName("primary")
        self.save_btn.clicked.connect(self._save_file)
        self.rollback_btn = QPushButton("Roll back last change")
        self.rollback_btn.clicked.connect(self._rollback)
        for b in (self.diff_btn, self.save_btn, self.rollback_btn):
            head.addWidget(b)
        self.editor = QPlainTextEdit()
        self.editor.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.editor.setFont(QFont("Consolas", 10))
        self.highlighter = None
        self.diff_view = QTextEdit()
        self.diff_view.setReadOnly(True)
        self.diff_view.setVisible(False)
        self.diff_view.setFont(QFont("Consolas", 9))
        center_l.addLayout(head)
        center_l.addWidget(self.editor, 3)
        center_l.addWidget(QLabel("Diff preview (what the save will change)"))
        center_l.addWidget(self.diff_view, 2)
        layout.addWidget(left, 1)
        layout.addWidget(center, 3)
        return page

    def _refresh_files(self) -> None:
        self.file_list.clear()
        if not self.files:
            return
        for entry in self.files.tree(limit=3000):
            if entry.is_dir:
                continue
            item = QListWidgetItem(entry.relpath)
            item.setData(Qt.UserRole, entry.relpath)
            self.file_list.addItem(item)

    def _open_file(self, relpath) -> None:
        if not self.files or not relpath:
            return
        try:
            text = self.files.read(relpath)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Cannot open file", str(exc))
            return
        self.current_file = relpath
        self.editor.setPlainText(text)
        self.editor_title.setText(relpath)
        lang = language_for(relpath)
        if self.highlighter:
            self.highlighter.setDocument(None)
        self.highlighter = CodeHighlighter(self.editor.document(), lang or "python")
        self.diff_view.setVisible(False)

    def _new_file(self) -> None:
        if not self.files:
            QMessageBox.information(self, "No project", "Create or select a project first.")
            return
        name, ok = QInputDialog.getText(self, "New file", "Relative path inside the workspace (e.g. src/app.py):")
        if not ok or not name.strip():
            return
        try:
            self.files.create(name.strip(), "")
        except (ValueError, FileExistsError, PermissionError) as exc:
            QMessageBox.warning(self, "Cannot create file", str(exc))
            return
        self._refresh_files()
        self._open_file(name.strip())

    def _delete_file(self) -> None:
        if not self.files or not self.current_file:
            QMessageBox.information(self, "No file", "Open a file first.")
            return
        answer = QMessageBox.question(self, "Delete file",
                                      f"Delete {self.current_file}?\nA backup is kept so you can roll back.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.files.delete(self.current_file)
        except (ValueError, FileNotFoundError) as exc:
            QMessageBox.warning(self, "Cannot delete", str(exc))
            return
        self.current_file = None
        self.editor.clear()
        self.editor_title.setText("No file open")
        self._refresh_files()

    def _preview_diff(self) -> None:
        if not self.files or not self.current_file:
            QMessageBox.information(self, "No file", "Open a file first.")
            return
        diff = self.files.diff(self.current_file, self.editor.toPlainText())
        self.diff_view.setPlainText(diff or "No changes.")
        self.diff_view.setVisible(True)

    def _save_file(self) -> None:
        if not self.files or not self.current_file:
            QMessageBox.information(self, "No file", "Open a file first.")
            return
        diff = self.files.diff(self.current_file, self.editor.toPlainText())
        if not diff:
            QMessageBox.information(self, "Nothing to save", "The file has no changes.")
            return
        self.diff_view.setPlainText(diff)
        self.diff_view.setVisible(True)
        answer = QMessageBox.question(self, "Apply change?",
                                      f"Write these changes to {self.current_file}?\nThe previous version is kept for rollback.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.files.write(self.current_file, self.editor.toPlainText())
        except (ValueError, PermissionError, OSError) as exc:
            QMessageBox.warning(self, "Save failed", str(exc))
            return
        log.info("Saved %s", self.current_file)

    def _rollback(self) -> None:
        if not self.files:
            return
        try:
            entry = self.files.rollback_last()
        except (RuntimeError, ValueError, OSError) as exc:
            QMessageBox.information(self, "Rollback", str(exc))
            return
        QMessageBox.information(self, "Rolled back", f"Reverted {entry.relpath}.")
        if self.current_file == entry.relpath:
            self._open_file(entry.relpath)
        self._refresh_files()

    def _search(self) -> None:
        self.search_results.clear()
        if not self.files:
            return
        for rel, number, line in self.files.search(self.search_edit.text()):
            item = QListWidgetItem(f"{rel}:{number}  {line}")
            item.setData(Qt.UserRole, (rel, number))
            self.search_results.addItem(item)

    def _open_search_hit(self, item: QListWidgetItem) -> None:
        rel, number = item.data(Qt.UserRole)
        self._open_file(rel)
        block = self.editor.document().findBlockByNumber(number - 1)
        if block.isValid():
            cursor = self.editor.textCursor()
            cursor.setPosition(block.position())
            self.editor.setTextCursor(cursor)
            self.editor.centerCursor()

    # ------------------------------------------------------------- terminal
    def _terminal_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        row = QHBoxLayout()
        self.cmd_edit = QLineEdit()
        self.cmd_edit.setPlaceholderText("Command to run in the project workspace (e.g. python -m pytest)")
        self.cmd_edit.returnPressed.connect(self._run_command)
        self.run_btn = QPushButton("Run")
        self.run_btn.setObjectName("primary")
        self.run_btn.clicked.connect(self._run_command)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._cancel_command)
        row.addWidget(self.cmd_edit, 1)
        row.addWidget(self.run_btn)
        row.addWidget(self.cancel_btn)
        self.term_status = QLabel("Idle")
        self.term_status.setObjectName("muted")
        self.term_out = QPlainTextEdit()
        self.term_out.setReadOnly(True)
        self.term_out.setFont(QFont("Consolas", 9))
        self.term_history = QListWidget()
        self.term_history.setMaximumHeight(120)
        self.term_history.itemDoubleClicked.connect(lambda item: self.cmd_edit.setText(item.text()))
        layout.addLayout(row)
        layout.addWidget(self.term_status)
        layout.addWidget(self.term_out, 1)
        layout.addWidget(QLabel("History (double-click to reuse)"))
        layout.addWidget(self.term_history)
        return page

    def _run_command(self) -> None:
        if not self.runner:
            QMessageBox.information(self, "No project", "Create or select a project first.")
            return
        command = self.cmd_edit.text().strip()
        if not command:
            return
        emit = lambda line: self.signals.output.emit(line)  # noqa: E731
        approved = False
        try:
            try:
                session = self.runner.start(command, on_output=emit, approved=False)
            except ApprovalRequired as exc:
                reasons = "\n".join(f"- {r}" for r in exc.risk.reasons)
                answer = QMessageBox.question(
                    self, "Approval required",
                    f"Risk level: {exc.risk.level.upper()}\n\n{reasons}\n\nCommand:\n{command}\n\nRun this command?")
                if answer != QMessageBox.StandardButton.Yes:
                    self.term_status.setText("Not run: you declined approval")
                    return
                approved = True
                session = self.runner.start(command, on_output=emit, approved=True)
        except CommandBlocked as exc:
            QMessageBox.critical(self, "Blocked", f"This command is blocked by policy:\n{exc}")
            return
        except (RuntimeError, OSError, ValueError) as exc:
            QMessageBox.warning(self, "Command not started", str(exc))
            return
        self.term_out.appendPlainText(f"$ {command}")
        self.term_status.setText(f"Running… (risk: {session.record.risk}{', approved by you' if approved else ''})")
        self.run_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.term_history.insertItem(0, command)
        self._watch(session)

    def _watch(self, session) -> None:
        from PySide6.QtCore import QTimer

        timer = QTimer(self)

        def check() -> None:
            if not session.running and session.record.exit_code is not None:
                timer.stop()
                self.signals.finished.emit(session.record.exit_code)
                if session.record.cancelled:
                    self.signals.output.emit("[cancelled by user]")

        timer.timeout.connect(check)
        timer.start(200)
        self._timer = timer

    def _cancel_command(self) -> None:
        if self.runner and self.runner.cancel():
            self.term_status.setText("Cancelling…")

    def _append_terminal(self, line: str) -> None:
        self.term_out.appendPlainText(line)

    def _terminal_done(self, code: int) -> None:
        self.term_status.setText(f"Finished with exit code {code}")
        self.run_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self._refresh_files()

    # ------------------------------------------------------------------- MCP
    def _mcp_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        intro = QLabel("Enabled MCP servers start automatically when a project opens. "
                       "Each row shows the real state. Servers that fail show their actual error.")
        intro.setObjectName("muted")
        intro.setWordWrap(True)
        self.mcp_list = QListWidget()
        self.mcp_list.itemDoubleClicked.connect(self._show_mcp_details)
        row = QHBoxLayout()
        restart = QPushButton("Start enabled servers")
        restart.clicked.connect(self._restart_mcp)
        stop = QPushButton("Stop all")
        stop.clicked.connect(self._stop_mcp)
        details = QPushButton("Show details / tools")
        details.clicked.connect(lambda: self._show_mcp_details(self.mcp_list.currentItem()))
        for b in (restart, stop, details):
            row.addWidget(b)
        self.mcp_note = QLabel("")
        self.mcp_note.setObjectName("muted")
        self.mcp_note.setWordWrap(True)
        layout.addWidget(intro)
        layout.addWidget(self.mcp_list, 1)
        layout.addLayout(row)
        layout.addWidget(self.mcp_note)
        self._refresh_mcp_page()
        return page

    def _start_mcp_for(self, workspace: str) -> None:
        self.mcp.set_workspace(workspace)
        self._refresh_mcp_page()
        if os.environ.get("SONUAI_DISABLE_MCP_AUTOSTART"):
            self.mcp_note.setText("MCP auto-start disabled by SONUAI_DISABLE_MCP_AUTOSTART.")
            return

        def worker() -> None:
            try:
                self.mcp.start_enabled(on_status=lambda st: self.signals.mcp_status.emit(st))
            except Exception as exc:  # never crash the UI because a server misbehaves
                log.error("MCP start failed: %s", exc)
            finally:
                self.signals.mcp_done.emit()

        threading.Thread(target=worker, name="mcp-start", daemon=True).start()
        self.mcp_note.setText("Starting enabled MCP servers in the background…")

    def _on_mcp_status(self, status) -> None:
        self._refresh_mcp_page()

    def _refresh_mcp_page(self) -> None:
        if not hasattr(self, "mcp_list"):
            return
        self.mcp_list.clear()
        for sid, spec in self.mcp.specs.items():
            st = self.mcp.status.get(sid)
            state = st.state if st else "stopped"
            detail = st.detail if st else ""
            mark = {"running": "●", "failed": "✕", "missing-node": "✕", "missing-env": "!"}.get(state, "○")
            item = QListWidgetItem(f"{mark} {sid}  [{state}]  {detail}")
            item.setData(Qt.UserRole, sid)
            item.setToolTip(spec.description)
            self.mcp_list.addItem(item)
        if hasattr(self, "mcp_note") and not self.mcp.workspace:
            self.mcp_note.setText("Open a project to start workspace servers such as the filesystem server.")

    def _restart_mcp(self) -> None:
        if not self.project:
            QMessageBox.information(self, "No project", "Open a project first.")
            return
        self._start_mcp_for(self.project.workspace)

    def _stop_mcp(self) -> None:
        self.mcp.stop_all()
        self._refresh_mcp_page()

    def _show_mcp_details(self, item) -> None:
        if item is None:
            return
        sid = item.data(Qt.UserRole)
        spec = self.mcp.specs[sid]
        st = self.mcp.status.get(sid)
        tools = ", ".join(st.tools) if st and st.tools else "(none — server not running)"
        QMessageBox.information(
            self, f"MCP server: {sid}",
            f"{spec.description}\n\nState: {st.state if st else 'stopped'}\n{st.detail if st else ''}\n\n"
            f"Tools: {tools}\n\nLicense: {spec.license or 'not stated'}\n"
            f"Verification: {spec.verified or 'not verified'}\n\n"
            f"Config file: {self.mcp.config_file}")

    def closeEvent(self, event) -> None:  # stop child processes when the studio closes
        try:
            self.mcp.stop_all()
        finally:
            super().closeEvent(event)

    # ------------------------------------------------------------- settings
    def _settings_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        info = QLabel(
            f"Portable root: {self.paths.root}\n"
            f"Models: {self.paths.models}\n"
            f"Projects data: {self.paths.projects}\n"
            f"Workspaces: {self.paths.workspace}\n"
            f"Logs: {self.paths.logs}\n"
            f"Exports: {self.paths.exports}"
        )
        info.setWordWrap(True)
        info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(info)
        open_root = QPushButton("Open portable folder")
        open_root.clicked.connect(lambda: _open_in_explorer(str(self.paths.root)))
        open_logs = QPushButton("Open logs folder")
        open_logs.clicked.connect(lambda: _open_in_explorer(str(self.paths.logs)))
        layout.addWidget(open_root)
        layout.addWidget(open_logs)
        layout.addStretch(1)
        return page

    # ----------------------------------------------------------- info panel
    def _info_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        self.info_project = QLabel()
        self.info_project.setWordWrap(True)
        self.info_model = QLabel("Model: none loaded.\nModel loading (llama.cpp) is not integrated yet.")
        self.info_model.setWordWrap(True)
        self.info_model.setObjectName("muted")
        self.info_agent = QLabel("Agent: not available yet (requires a loaded model).")
        self.info_agent.setWordWrap(True)
        self.info_agent.setObjectName("muted")
        self.info_diag = QLabel(self.hardware_summary or "Hardware not detected.")
        self.info_diag.setWordWrap(True)
        self.info_diag.setObjectName("muted")
        export = QPushButton("Export diagnostics")
        export.clicked.connect(self._export_diagnostics)
        for title, widget in (("Project", self.info_project), ("Model", self.info_model),
                              ("Agent", self.info_agent), ("Diagnostics", self.info_diag)):
            box = QGroupBox(title)
            bl = QVBoxLayout(box)
            bl.addWidget(widget)
            layout.addWidget(box)
        layout.addWidget(export)
        layout.addStretch(1)
        return panel

    def _refresh_info(self) -> None:
        if self.project:
            self.info_project.setText(
                f"{self.project.title}\nAttachments: {len(self.project.attachments)}\n"
                f"Workspace:\n{self.project.workspace}")
        else:
            self.info_project.setText("No project open.")

    def _export_diagnostics(self) -> None:
        try:
            path = export_diagnostics(self.paths, self.hardware_summary)
        except OSError as exc:
            QMessageBox.warning(self, "Export failed", str(exc))
            return
        QMessageBox.information(self, "Diagnostics exported", f"Saved to:\n{path}\n\nSecrets are redacted.")
        _open_in_explorer(str(path.parent))

    def _switch_page(self, row: int) -> None:
        if row >= 0:
            self.pages.setCurrentIndex(row)


def _blocked_commands():
    from app.core.config import ConfigStore

    store = ConfigStore(PortablePaths())
    try:
        return list(store.load().security.blocked_commands)
    except Exception:
        return []


def _open_in_explorer(folder: str) -> None:
    try:
        if sys.platform == "win32":
            os.startfile(folder)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", folder])
        else:
            subprocess.Popen(["xdg-open", folder])
    except OSError:
        pass
