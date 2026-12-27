import zipfile
import pytest
from app.core.paths import PortablePaths
from app.workspace.projects import ProjectStore, ProjectError
from app.workspace.files import WorkspaceFiles
from app.security.validation import UnsafePathError


def _paths(tmp_path):
    p = PortablePaths(tmp_path / "Studio")
    p.ensure_structure()
    return p


def test_project_persists_across_restart(tmp_path):
    p = _paths(tmp_path)
    store = ProjectStore(p)
    proj = store.create("Shop API", "Laravel + MySQL backend")
    again = ProjectStore(p)
    loaded = again.get(proj.id)
    assert loaded.title == "Shop API" and loaded.intro == "Laravel + MySQL backend"
    assert (p.workspace).resolve() in __import__("pathlib").Path(loaded.workspace).resolve().parents


def test_multiple_projects_and_switching(tmp_path):
    store = ProjectStore(_paths(tmp_path))
    a = store.create("A")
    b = store.create("B")
    assert {x.id for x in store.list()} == {a.id, b.id}
    assert store.get(a.id).workspace != store.get(b.id).workspace


def test_title_required_and_external_workspace_must_exist(tmp_path):
    store = ProjectStore(_paths(tmp_path))
    with pytest.raises(ProjectError):
        store.create("   ")
    with pytest.raises(ProjectError):
        store.create("X", workspace=str(tmp_path / "missing"))


def test_attachment_and_context(tmp_path):
    p = _paths(tmp_path)
    store = ProjectStore(p)
    proj = store.create("Notes", "Build a todo app")
    src = tmp_path / "spec.txt"
    src.write_text("Must support login", encoding="utf-8")
    store.add_attachment(proj.id, src)
    ctx = store.context_for(proj.id)
    assert "Build a todo app" in ctx and "Must support login" in ctx


def test_zip_import_goes_into_imports_folder(tmp_path):
    p = _paths(tmp_path)
    store = ProjectStore(p)
    proj = store.create("Zip")
    archive = tmp_path / "src.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("app/main.py", "print(1)")
    files = store.import_zip(proj.id, archive)
    assert len(files) == 1
    assert (__import__("pathlib").Path(proj.workspace) / "imports" / "src" / "app" / "main.py").is_file()


def test_zip_slip_in_project_import_rejected(tmp_path):
    p = _paths(tmp_path)
    store = ProjectStore(p)
    proj = store.create("Evil")
    archive = tmp_path / "evil.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("../../escape.txt", "x")
    with pytest.raises(ProjectError):
        store.import_zip(proj.id, archive)


def test_delete_keeps_workspace_files(tmp_path):
    p = _paths(tmp_path)
    store = ProjectStore(p)
    proj = store.create("Keep")
    keep = __import__("pathlib").Path(proj.workspace) / "precious.txt"
    keep.write_text("do not delete")
    store.delete(proj.id)
    assert keep.read_text() == "do not delete"
    assert store.list() == []


def test_file_write_diff_and_rollback(tmp_path):
    ws = tmp_path / "ws"
    files = WorkspaceFiles(ws, tmp_path / "bk")
    files.create("a.py", "x = 1\n")
    diff = files.diff("a.py", "x = 2\n")
    assert "-x = 1" in diff and "+x = 2" in diff
    files.write("a.py", "x = 2\n")
    assert files.read("a.py") == "x = 2\n"
    files.rollback_last()
    assert files.read("a.py") == "x = 1\n"


def test_rollback_removes_created_file(tmp_path):
    files = WorkspaceFiles(tmp_path / "ws", tmp_path / "bk")
    files.create("new.txt", "hi")
    files.rollback_last()
    assert not (tmp_path / "ws" / "new.txt").exists()


def test_file_ops_stay_inside_workspace(tmp_path):
    files = WorkspaceFiles(tmp_path / "ws", tmp_path / "bk")
    for bad in ["../outside.txt", "/etc/x", "C:\\x.txt"]:
        with pytest.raises(UnsafePathError):
            files.write(bad, "x")
    assert not (tmp_path / "outside.txt").exists()


def test_search(tmp_path):
    files = WorkspaceFiles(tmp_path / "ws", tmp_path / "bk")
    files.create("src/a.py", "def hello():\n    return 'Needle'\n")
    hits = files.search("needle")
    assert hits and hits[0][0] == "src/a.py" and hits[0][1] == 2
