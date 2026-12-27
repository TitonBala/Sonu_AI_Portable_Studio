"""Project store: multiple projects, each with a title, introduction, attachments and a workspace folder.

Metadata lives in Projects/projects.json inside the portable folder (atomic writes).
Deleting a project removes only its metadata and its copied attachments. Workspace
files are never deleted by this module.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from app.core.paths import PortablePaths
from app.security.archives import import_attachment, safe_extract_zip, classify_attachment


class ProjectError(ValueError):
    pass


@dataclass
class Attachment:
    name: str
    stored_path: str
    kind: str
    size: int
    sha256: str


@dataclass
class Project:
    id: str
    title: str
    intro: str
    workspace: str
    created: str
    updated: str
    attachments: List[Attachment] = field(default_factory=list)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _slug(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-._")
    return cleaned[:48] or "project"


class ProjectStore:
    def __init__(self, paths: PortablePaths) -> None:
        self.paths = paths
        self.file = paths.projects / "projects.json"
        self._projects: Dict[str, Project] = {}
        self.load()

    # ------------------------------------------------------------------
    def load(self) -> None:
        self._projects = {}
        if not self.file.exists():
            return
        try:
            raw = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            # Never overwrite a file we cannot read: keep it for recovery.
            backup = self.paths.backups / f"projects.corrupt-{datetime.now():%Y%m%d-%H%M%S}.json"
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.file, backup)
            raise ProjectError(f"projects.json was unreadable ({exc}); copy saved to {backup}") from exc
        for item in raw.get("projects", []):
            attachments = [Attachment(**a) for a in item.get("attachments", [])]
            data = {k: v for k, v in item.items() if k != "attachments"}
            project = Project(**data, attachments=attachments)
            self._projects[project.id] = project

    def save(self) -> None:
        self.paths.projects.mkdir(parents=True, exist_ok=True)
        payload = {"version": 1, "projects": [
            {**{k: v for k, v in asdict(p).items() if k != "attachments"},
             "attachments": [asdict(a) for a in p.attachments]}
            for p in self._projects.values()
        ]}
        tmp = self.file.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, self.file)

    # ------------------------------------------------------------------
    def list(self) -> List[Project]:
        return sorted(self._projects.values(), key=lambda p: p.updated, reverse=True)

    def get(self, project_id: str) -> Project:
        if project_id not in self._projects:
            raise ProjectError(f"unknown project: {project_id}")
        return self._projects[project_id]

    def create(self, title: str, intro: str = "", workspace: Optional[str] = None) -> Project:
        title = (title or "").strip()
        if not title:
            raise ProjectError("project title is required")
        if len(title) > 120:
            raise ProjectError("project title is too long (max 120 characters)")
        project_id = uuid.uuid4().hex[:12]
        if workspace:
            folder = Path(workspace).expanduser().resolve()
            if not folder.is_dir():
                raise ProjectError(f"workspace folder does not exist: {folder}")
        else:
            folder = self.paths.workspace / f"{_slug(title)}-{project_id}"
            folder.mkdir(parents=True, exist_ok=True)
        now = _now()
        project = Project(id=project_id, title=title, intro=(intro or "").strip(),
                          workspace=str(folder), created=now, updated=now)
        self._projects[project_id] = project
        self.save()
        return project

    def update(self, project_id: str, *, title: Optional[str] = None, intro: Optional[str] = None) -> Project:
        project = self.get(project_id)
        if title is not None:
            if not title.strip():
                raise ProjectError("project title cannot be empty")
            project.title = title.strip()
        if intro is not None:
            project.intro = intro.strip()
        project.updated = _now()
        self.save()
        return project

    def add_attachment(self, project_id: str, source: str | os.PathLike[str]) -> Attachment:
        project = self.get(project_id)
        src = Path(source)
        if classify_attachment(src) == "archive":
            raise ProjectError("use import_zip for ZIP archives")
        info = import_attachment(src, self.paths.projects / project.id / "attachments",
                                 max_mb=25)
        attachment = Attachment(name=info.name, stored_path=str(info.path), kind=info.kind,
                                size=info.size, sha256=info.sha256)
        project.attachments.append(attachment)
        project.updated = _now()
        self.save()
        return attachment

    def import_zip(self, project_id: str, source: str | os.PathLike[str]) -> List[Path]:
        """Safely extract a ZIP into <workspace>/imports/<archive-name>/ (never into the project root)."""
        project = self.get(project_id)
        src = Path(source)
        if src.suffix.lower() != ".zip":
            raise ProjectError("only .zip archives can be imported")
        target = Path(project.workspace) / "imports" / _slug(src.stem)
        try:
            files = safe_extract_zip(src, target)
        except Exception as exc:
            raise ProjectError(f"ZIP rejected: {exc}") from exc
        project.updated = _now()
        self.save()
        return files

    def delete(self, project_id: str) -> None:
        """Remove project metadata and copied attachments. Workspace files are kept."""
        project = self.get(project_id)
        shutil.rmtree(self.paths.projects / project.id, ignore_errors=True)
        del self._projects[project_id]
        self.save()

    # ------------------------------------------------------------------
    def context_for(self, project_id: str, max_chars: int = 12000) -> str:
        """Plain-text context for the AI: introduction plus readable attachment excerpts."""
        project = self.get(project_id)
        parts = [f"Project: {project.title}", f"Introduction:\n{project.intro or '(none)'}"]
        budget = max_chars
        for att in project.attachments:
            head = f"Attachment {att.name} ({att.kind}, {att.size} bytes)"
            if att.kind == "text" and budget > 0:
                try:
                    text = Path(att.stored_path).read_text(encoding="utf-8", errors="replace")[:min(budget, 4000)]
                except OSError:
                    text = "(unreadable)"
                budget -= len(text)
                parts.append(f"{head}:\n{text}")
            else:
                parts.append(head)
        return "\n\n".join(parts)
