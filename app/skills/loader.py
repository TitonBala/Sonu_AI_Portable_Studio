"""Loads skill files (SKILL.md-style) from app/skills/library.

Front matter format (between --- lines):
    name: safe-editing
    description: one line
    roles: developer, debugging
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List

from app.core.paths import bundle_root

LIBRARY = bundle_root() / "app" / "skills" / "library"


@dataclass
class Skill:
    name: str
    description: str
    roles: List[str]
    body: str
    path: Path


def parse_skill(path: Path) -> Skill:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        raise ValueError(f"{path.name}: missing front matter")
    try:
        header, body = text[3:].split("\n---", 1)
    except ValueError as exc:
        raise ValueError(f"{path.name}: front matter not closed") from exc
    fields = {}
    for line in header.strip().splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()
    for required in ("name", "description", "roles"):
        if not fields.get(required):
            raise ValueError(f"{path.name}: '{required}' is required")
    roles = [r.strip() for r in fields["roles"].split(",") if r.strip()]
    return Skill(fields["name"], fields["description"], roles, body.strip(), path)


def load_skills(folder: Path = LIBRARY) -> List[Skill]:
    skills = [parse_skill(p) for p in sorted(folder.glob("*.md"))]
    names = [s.name for s in skills]
    if len(names) != len(set(names)):
        raise ValueError("duplicate skill names")
    return skills


def skills_for_role(role: str, folder: Path = LIBRARY) -> List[Skill]:
    return [s for s in load_skills(folder) if role in s.roles or "all" in s.roles]
