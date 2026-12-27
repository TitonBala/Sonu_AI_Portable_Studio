import zipfile
from pathlib import Path

import pytest

from installer import installer_core as core
from installer.installer_core import DriveInfo, InstallerError

GB = 1024 ** 3


def drive(letter="E", dtype=2, system=False, size=16 * GB, label="USB"):
    return DriveInfo(letter, label, "exFAT", size, size, dtype, system)


def test_only_removable_non_system_drives_eligible():
    assert core.eligibility(drive())[0]
    assert not core.eligibility(drive(dtype=3))[0]            # fixed disk
    assert not core.eligibility(drive(system=True))[0]        # system drive
    assert not core.eligibility(drive(size=4 * GB))[0]        # too small
    assert core.eligible_drives([drive("C", 3), drive("E"), drive("D", 3, system=True)]) == [drive("E")]


def test_confirmation_must_match_exactly():
    d = drive("F")
    assert core.confirmation_text(d) == "FORMAT F:"
    assert core.confirmation_matches(d, "format f:")
    assert not core.confirmation_matches(d, "FORMAT")
    assert not core.confirmation_matches(d, "")


def test_format_command_only_targets_selected_letter():
    cmd = core.build_format_command("g", "exFAT")
    assert cmd == ["format", "G:", "/FS:exFAT", "/V:SONUAI", "/Q", "/Y"]
    with pytest.raises(InstallerError):
        core.build_format_command("C:\\", "exFAT")
    with pytest.raises(InstallerError):
        core.build_format_command("E", "FAT32")   # too small for a 5 GB model file


def test_format_refuses_ineligible_drive_without_running_anything():
    calls = []
    with pytest.raises(InstallerError):
        core.format_drive(drive(dtype=3), runner=lambda a: calls.append(a) or (0, ""))
    assert calls == []


def test_format_uses_runner_for_eligible_drive():
    calls = []
    core.format_drive(drive("E"), runner=lambda a: calls.append(list(a)) or (0, ""))
    assert calls == [["format", "E:", "/FS:exFAT", "/V:SONUAI", "/Q", "/Y"]]


def test_format_failure_is_reported():
    with pytest.raises(InstallerError, match="exit 5"):
        core.format_drive(drive("E"), runner=lambda a: (5, "Access denied"))


def _payload(tmp_path, *, with_exe=True, extra=None):
    zpath = tmp_path / "payload.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        if with_exe:
            zf.writestr("Sonu-AI-Portable-Studio/SonuAI.exe", "placeholder-test-binary")
            zf.writestr("Sonu-AI-Portable-Studio/_internal/x.txt", "x")
        for name, data in (extra or {}).items():
            zf.writestr(name, data)
    return zpath


def test_install_creates_portable_layout(tmp_path):
    target = tmp_path / "usb"
    target.mkdir()
    exe = core.install_payload(_payload(tmp_path), target)
    assert exe == target / "SonuAI.exe" and exe.is_file()
    for folder in ("Models/GGUF", "Models/Custom", "Projects", "Config", "Logs"):
        assert (target / folder).is_dir()
    assert not (target / ".sonuai-install-tmp").exists()
    assert core.verify_installation(target) == []


def test_install_rejects_missing_exe(tmp_path):
    target = tmp_path / "usb"
    target.mkdir()
    with pytest.raises(InstallerError, match="not found"):
        core.install_payload(_payload(tmp_path, with_exe=False, extra={"Sonu-AI-Portable-Studio/a.txt": "a"}), target)


def test_install_rejects_zip_slip(tmp_path):
    target = tmp_path / "usb"
    target.mkdir()
    payload = _payload(tmp_path, extra={"../evil.txt": "x"})
    with pytest.raises(InstallerError, match="rejected"):
        core.install_payload(payload, target)
    assert not (tmp_path / "evil.txt").exists()


def test_verify_flags_weights_in_models(tmp_path):
    target = tmp_path / "usb"
    target.mkdir()
    core.install_payload(_payload(tmp_path), target)
    (target / "Models" / "GGUF" / "m.gguf").write_bytes(b"x")
    assert any("not empty" in p for p in core.verify_installation(target))


def test_installer_window_builds_without_drives(tmp_path):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from installer.installer_gui import InstallerWindow
    app = QApplication.instance() or QApplication([])
    w = InstallerWindow(tmp_path / "missing.zip")
    assert not w.install_btn.isEnabled()          # nothing can be formatted without a drive + typed text
    assert w.drive_box.count() == 0
    w.close()
