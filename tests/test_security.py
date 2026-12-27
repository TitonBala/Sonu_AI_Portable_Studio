import zipfile
import pytest
from app.security.validation import PathValidator, UnsafePathError
from app.security.commands import classify_command, RiskLevel
from app.security.archives import safe_extract_zip, ArchiveError


def test_path_containment(tmp_path):
    v = PathValidator(tmp_path / "ws")
    assert v.validate_relative("src/app.py").is_relative_to((tmp_path / "ws").resolve())
    for bad in ["../x", "a/../../x", "C:\\Windows\\x", "/etc/passwd", "\\\\srv\\share", "", "a\x00b"]:
        with pytest.raises(UnsafePathError):
            v.validate_relative(bad)


def test_command_risk_levels(tmp_path):
    ws = tmp_path
    assert classify_command("python -m pytest -q", ws).level == RiskLevel.LOW
    assert classify_command("rm -rf build", ws).level == RiskLevel.HIGH
    assert classify_command("git reset --hard", ws).level == RiskLevel.HIGH
    assert classify_command("pip install requests", ws).level == RiskLevel.MEDIUM
    assert classify_command("echo ok && del /f /q x", ws).level == RiskLevel.HIGH
    assert classify_command("format C:", ws, blocked=["format"]).level == RiskLevel.BLOCKED


def test_zip_slip_rejected(tmp_path):
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as zf:
        zf.writestr("../escape.txt", "x")
    with pytest.raises(ArchiveError):
        safe_extract_zip(evil, tmp_path / "out")
    assert not (tmp_path / "escape.txt").exists()


def test_zip_safe_extract(tmp_path):
    good = tmp_path / "good.zip"
    with zipfile.ZipFile(good, "w") as zf:
        zf.writestr("proj/main.py", "print(1)\n")
    files = safe_extract_zip(good, tmp_path / "out")
    assert (tmp_path / "out" / "proj" / "main.py").read_text() == "print(1)\n"
    assert len(files) == 1


def test_windows_delete_variants_are_high_risk(tmp_path):
    ws = tmp_path
    for cmd in ["del /f /q x.txt", "del /s x", "rmdir /s /q build", "rmdir /S dist",
                "echo ok && del /f /q x", "pip uninstall -y requests", "pip3 uninstall flask"]:
        assert classify_command(cmd, ws).level == RiskLevel.HIGH, cmd
    assert classify_command("dir", ws).level == RiskLevel.LOW
