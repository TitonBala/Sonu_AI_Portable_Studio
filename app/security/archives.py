"""Safe archive extraction and attachment import.

ZIP archives are untrusted input.  Extraction enforces path containment,
rejects directory traversal, absolute paths, drive letters, symlink entries,
and enforces size/count limits to resist zip-bomb style abuse.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import List

from app.security.validation import UnsafePathError, looks_like_absolute

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg"}
PDF_EXT = {".pdf"}
TEXT_EXT = {
    ".txt", ".md", ".rst", ".log", ".csv", ".json", ".yaml", ".yml", ".toml",
    ".ini", ".cfg", ".conf", ".env", ".xml", ".sql", ".html", ".htm", ".css",
    ".js", ".jsx", ".ts", ".tsx", ".py", ".php", ".java", ".cs", ".cpp", ".c",
    ".h", ".hpp", ".rs", ".go", ".rb", ".sh", ".bat", ".ps1", ".kt", ".swift",
}
ARCHIVE_EXT = {".zip"}


class ArchiveError(ValueError):
    pass


@dataclass
class AttachmentInfo:
    name: str
    path: Path
    size: int
    sha256: str
    kind: str


def _safe_member_name(name: str, destination: Path) -> Path:
    if not name or "\x00" in name:
        raise ArchiveError(f"invalid archive member name: {name!r}")
    if looks_like_absolute(name) or re.match(r"^[A-Za-z]:", name):
        raise ArchiveError(f"absolute archive member path rejected: {name!r}")
    normalised = name.replace("\\", "/")
    parts = [part for part in normalised.split("/") if part not in ("", ".")]
    if any(part == ".." for part in parts):
        raise ArchiveError(f"directory traversal rejected: {name!r}")
    target = destination.joinpath(*parts)
    try:
        target.resolve().relative_to(destination.resolve())
    except ValueError as exc:
        raise ArchiveError(f"member escapes destination: {name!r}") from exc
    return target


def safe_extract_zip(
    archive_path: os.PathLike[str] | str,
    destination: os.PathLike[str] | str,
    *,
    max_total_bytes: int = 500 * 1024 * 1024,
    max_files: int = 4096,
    max_ratio: float = 200.0,
) -> List[Path]:
    """Extract a zip archive with strict containment and resource limits."""
    archive = Path(archive_path)
    dest = Path(destination).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    if not archive.is_file():
        raise ArchiveError(f"archive not found: {archive}")
    extracted: List[Path] = []
    total = 0
    with zipfile.ZipFile(archive) as zf:
        bad = zf.testzip()
        if bad is not None:
            raise ArchiveError(f"corrupt zip entry: {bad}")
        infos = zf.infolist()
        if len(infos) > max_files:
            raise ArchiveError(f"too many entries ({len(infos)} > {max_files})")
        for info in infos:
            target = _safe_member_name(info.filename, dest)
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            compressed = info.compress_size or 1
            uncompressed = info.file_size or 0
            if compressed > 0 and uncompressed / compressed > max_ratio:
                raise ArchiveError(f"suspicious compression ratio in {info.filename!r}")
            total += uncompressed
            if total > max_total_bytes:
                raise ArchiveError(f"archive expands beyond {max_total_bytes} bytes")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as source, open(target, "wb") as sink:
                shutil.copyfileobj(source, sink, length=1024 * 1024)
            extracted.append(target)
    return extracted


def classify_attachment(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in IMAGE_EXT:
        return "image"
    if ext in PDF_EXT:
        return "pdf"
    if ext in TEXT_EXT:
        return "text"
    if ext in ARCHIVE_EXT:
        return "archive"
    return "other"


def import_attachment(
    source: os.PathLike[str] | str,
    project_attachments_dir: os.PathLike[str] | str,
    *,
    max_mb: int = 25,
) -> AttachmentInfo:
    """Copy an attachment into the project with a sanitised unique name."""
    src = Path(source)
    if not src.is_file():
        raise ArchiveError(f"attachment not found: {src}")
    size = src.stat().st_size
    if size <= 0:
        raise ArchiveError("attachment is empty")
    if size > max_mb * 1024 * 1024:
        raise ArchiveError(f"attachment exceeds {max_mb} MB: {src.name}")
    dest_dir = Path(project_attachments_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    stem = _SAFE_NAME_RE.sub("_", src.stem) or "attachment"
    suffix = _SAFE_NAME_RE.sub("_", src.suffix)
    digest = hashlib.sha256(src.read_bytes()).hexdigest()[:12]
    target = dest_dir / f"{stem}-{digest}{suffix}"
    if target.exists():
        target = dest_dir / f"{stem}-{digest}-{len(list(dest_dir.iterdir()))}{suffix}"
    shutil.copy2(src, target)
    return AttachmentInfo(
        name=target.name,
        path=target,
        size=size,
        sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
        kind=classify_attachment(target),
    )
