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
