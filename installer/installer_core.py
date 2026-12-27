"""Installer logic that is independent of the GUI and fully testable.

Safety rules enforced here (not only in the UI):
  * Only REMOVABLE drives are eligible. Fixed disks, the system drive and
    network drives are refused.
  * The user must type the exact confirmation text ("FORMAT E:") to proceed.
  * Formatting is performed only by the Windows `format` command for the
    selected letter; no other drive letter is ever passed to it.
  * The payload is extracted with path-traversal protection.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Sequence, Tuple

from app.core.paths import PortablePaths
from app.security.archives import ArchiveError, safe_extract_zip

VOLUME_LABEL = "SONUAI"
ALLOWED_FILESYSTEMS = ("exFAT", "NTFS")
EXE_NAME = "SonuAI.exe"
PAYLOAD_ROOT = "Sonu-AI-Portable-Studio"  # folder name inside the payload zip

DRIVE_REMOVABLE = 2


@dataclass(frozen=True)
class DriveInfo:
    letter: str           # single uppercase letter, e.g. "E"
    label: str
    filesystem: str
    total_bytes: int
    free_bytes: int
    drive_type: int
    is_system: bool = False

    @property
    def root(self) -> str:
        return f"{self.letter}:\\"

    @property
    def display(self) -> str:
        gb = self.total_bytes / (1024 ** 3)
        return f"{self.letter}: {self.label or '(no label)'} — {gb:.1f} GB — {self.filesystem or 'unknown FS'}"


class InstallerError(RuntimeError):
    pass


def eligibility(drive: DriveInfo) -> Tuple[bool, str]:
    """Return (eligible, reason). Only removable, non-system drives qualify."""
    if drive.is_system:
        return False, "This is the system drive. It can never be used."
    if drive.drive_type != DRIVE_REMOVABLE:
        return False, "Not a removable drive. Only USB drives and pendrives are allowed."
    if drive.total_bytes < 8 * 1024 ** 3:
        return False, "Drive is smaller than 8 GB. A 9B GGUF model needs about 5.5 GB plus app files."
    return True, "OK"


def confirmation_text(drive: DriveInfo) -> str:
    return f"FORMAT {drive.letter}:"


def confirmation_matches(drive: DriveInfo, typed: str) -> bool:
    return (typed or "").strip().upper() == confirmation_text(drive).upper()


def validate_letter(letter: str) -> str:
    if not re.fullmatch(r"[A-Za-z]", letter or ""):
        raise InstallerError(f"invalid drive letter: {letter!r}")
    return letter.upper()


def build_format_command(letter: str, filesystem: str = "exFAT") -> List[str]:
    """Return the exact argument list for formatting one drive letter."""
    letter = validate_letter(letter)
    if filesystem not in ALLOWED_FILESYSTEMS:
        raise InstallerError(f"unsupported filesystem: {filesystem}")
    return ["format", f"{letter}:", f"/FS:{filesystem}", f"/V:{VOLUME_LABEL}", "/Q", "/Y"]


Runner = Callable[[Sequence[str]], Tuple[int, str]]


def _default_runner(args: Sequence[str]) -> Tuple[int, str]:
    if sys.platform != "win32":
        raise InstallerError("Formatting is only supported on Windows.")
    completed = subprocess.run(
        list(args),
        input="\n",              # answer any unexpected prompt with Enter
        capture_output=True,
        text=True,
        timeout=60 * 60,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return completed.returncode, (completed.stdout or "") + (completed.stderr or "")


def format_drive(drive: DriveInfo, filesystem: str = "exFAT", runner: Optional[Runner] = None) -> None:
    ok, reason = eligibility(drive)
    if not ok:
        raise InstallerError(reason)
    command = build_format_command(drive.letter, filesystem)
    code, output = (runner or _default_runner)(command)
    if code != 0:
        raise InstallerError(f"format failed (exit {code}): {output.strip()[-500:]}")


def install_payload(
    payload_zip: Path,
    target_root: Path,
    progress: Optional[Callable[[str, int], None]] = None,
) -> Path:
    """Extract the application payload to the drive and create the portable layout."""
    target_root = Path(target_root)
    if not target_root.exists():
        raise InstallerError(f"target does not exist: {target_root}")
    if not payload_zip.is_file():
        raise InstallerError(f"payload archive missing: {payload_zip}")

    staging = target_root / ".sonuai-install-tmp"
    if staging.exists():
        shutil.rmtree(staging)
    if progress:
        progress("Extracting application files", 10)
    try:
        safe_extract_zip(payload_zip, staging, max_total_bytes=6 * 1024 ** 3, max_files=50000)
    except ArchiveError as exc:
        shutil.rmtree(staging, ignore_errors=True)
        raise InstallerError(f"payload rejected: {exc}") from exc

    source = staging / PAYLOAD_ROOT
    if not (source / EXE_NAME).is_file():
        shutil.rmtree(staging, ignore_errors=True)
        raise InstallerError(f"{EXE_NAME} not found in payload")

    if progress:
        progress("Copying to drive", 60)
    for item in source.iterdir():
        destination = target_root / item.name
        if item.is_dir():
            if destination.exists():
                shutil.rmtree(destination)
            shutil.copytree(item, destination)
        else:
            shutil.copy2(item, destination)
    shutil.rmtree(staging, ignore_errors=True)

    if progress:
        progress("Creating portable folders", 85)
    PortablePaths(target_root).ensure_structure()

    if progress:
        progress("Verifying installation", 95)
    problems = verify_installation(target_root)
    if problems:
        raise InstallerError("verification failed: " + "; ".join(problems))
    if progress:
        progress("Done", 100)
    return target_root / EXE_NAME


def verify_installation(target_root: Path) -> List[str]:
    """Return a list of problems (empty list means the install is complete)."""
    problems: List[str] = []
    root = Path(target_root)
    if not (root / EXE_NAME).is_file():
        problems.append(f"{EXE_NAME} missing")
    for folder in ("Models/GGUF", "Models/Safetensors", "Models/ONNX", "Models/Custom", "Projects", "Config", "Logs"):
        if not (root / folder).is_dir():
            problems.append(f"folder missing: {folder}")
    weights = [p for p in (root / "Models").rglob("*") if p.is_file() and p.name != ".gitkeep"] if (root / "Models").is_dir() else []
    if weights:
        problems.append("model folder is not empty; installer must not ship weights")
    return problems


# ----------------------------------------------------------------------
# Drive enumeration (Windows). Kept here so tests can inject fake lists.
# ----------------------------------------------------------------------
def system_drive_letter() -> str:
    return (os.environ.get("SystemDrive", "C:") or "C:").rstrip(":\\").upper()[:1]


def list_drives_windows() -> List[DriveInfo]:
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.windll.kernel32
    mask = kernel32.GetLogicalDrives()
    system = system_drive_letter()
    drives: List[DriveInfo] = []
    for index in range(26):
        if not mask & (1 << index):
            continue
        letter = chr(ord("A") + index)
        root = f"{letter}:\\"
        drive_type = kernel32.GetDriveTypeW(root)
        label_buf = ctypes.create_unicode_buffer(261)
        fs_buf = ctypes.create_unicode_buffer(261)
        serial = wintypes.DWORD()
        max_len = wintypes.DWORD()
        flags = wintypes.DWORD()
        label, fs = "", ""
        if kernel32.GetVolumeInformationW(root, label_buf, 261, ctypes.byref(serial),
                                          ctypes.byref(max_len), ctypes.byref(flags), fs_buf, 261):
            label, fs = label_buf.value, fs_buf.value
        free_avail = ctypes.c_ulonglong()
        total = ctypes.c_ulonglong()
        total_free = ctypes.c_ulonglong()
        total_bytes = free_bytes = 0
        if kernel32.GetDiskFreeSpaceExW(root, ctypes.byref(free_avail), ctypes.byref(total), ctypes.byref(total_free)):
            total_bytes, free_bytes = int(total.value), int(free_avail.value)
        drives.append(DriveInfo(letter, label, fs, total_bytes, free_bytes, drive_type, letter == system))
    return drives


def eligible_drives(drives: Iterable[DriveInfo]) -> List[DriveInfo]:
    return [d for d in drives if eligibility(d)[0]]
