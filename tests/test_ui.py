import os
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication
from app.core.paths import PortablePaths
from app.ui.model_selection import ModelSelectionWindow, EMPTY_MESSAGE
from tests.helpers_gguf import build, kv_str, kv_u32, tensor


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _paths(tmp_path):
    p = PortablePaths(tmp_path / "Studio")
    p.ensure_structure()
    return p


def test_empty_models_shows_message_and_no_start(qapp, tmp_path):
    p = _paths(tmp_path)
    w = ModelSelectionWindow(p)
    assert EMPTY_MESSAGE in w.empty_label.text()
    assert w.table.rowCount() == 0
    assert not w.start_btn.isEnabled()
    w.close()


def test_valid_model_listed_and_selectable_not_auto_selected(qapp, tmp_path):
    p = _paths(tmp_path)
    build(p.model_dirs["GGUF"] / "q.gguf",
          [kv_str("general.architecture", "qwen35"), kv_u32("general.file_type", 15)],
          [tensor("blk.0.attn_q.weight", [8, 8], 12)])
    w = ModelSelectionWindow(p)
    assert w.table.rowCount() == 1
    assert w.selected_entry() is None          # nothing auto-selected
    assert not w.start_btn.isEnabled()
    w.table.selectRow(0)
    assert w.start_btn.isEnabled()
    w.close()


def test_studio_projects_files_terminal_flow(qapp, tmp_path):
    import sys
    from app.ui.studio import CodingStudio
    from app.workspace.projects import ProjectStore
    from app.workspace.files import WorkspaceFiles
    from app.terminal.runner import CommandRunner
    p = _paths(tmp_path)
    studio = CodingStudio(p, "test")
    assert [studio.nav.item(i).text() for i in range(studio.nav.count())] == \
        ["Projects", "File Explorer", "Terminal", "MCP Servers", "Settings"]
    studio.title_edit.setText("Demo")
    studio.intro_edit.setPlainText("A small demo app")
    studio._create_project()
    assert studio.project is not None and studio.project.title == "Demo"
    ws = studio.project.workspace
    files = WorkspaceFiles(ws, p.backups / "t")
    files.create("hello.py", "print('hi')\n")
    studio._refresh_files()
    studio._open_file("hello.py")
    assert "print('hi')" in studio.editor.toPlainText()
    # terminal runs inside workspace and captures output
    rec = CommandRunner(ws).run(f'"{sys.executable}" hello.py')
    assert rec.exit_code == 0 and rec.output == ["hi"]
    studio.close()


def test_studio_has_mcp_page_and_auto_start_does_not_block(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("SONUAI_DISABLE_MCP_AUTOSTART", "1")
    import time
    from app.ui.studio import CodingStudio
    p = _paths(tmp_path)
    studio = CodingStudio(p, "t")
    names = [studio.nav.item(i).text() for i in range(studio.nav.count())]
    assert "MCP Servers" in names
    studio.title_edit.setText("P")
    studio._create_project()
    deadline = time.time() + 3
    while time.time() < deadline:
        qapp.processEvents()
        time.sleep(0.05)
    assert studio.mcp.workspace == studio.project.workspace
    studio.close()
