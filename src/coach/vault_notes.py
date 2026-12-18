"""Write coach notes into the folder the person passed in.

The usual folder is an Obsidian vault. Decision and progress notes are the
only files the coach creates there. Everything else it reads stays read-only.
"""

from __future__ import annotations

import re
from pathlib import Path

from coach.config import Settings
from coach.work.discover import demo_vault, discover_notes

_SLUG = re.compile(r"[^a-z0-9]+")


def notes_root(settings: Settings) -> Path | None:
    """The folder that receives coach notes: a passed source, then the notes vault."""
    for item in filter(None, (part.strip() for part in settings.context_sources.split(","))):
        kind, _, arg = item.partition(":")
        if kind in {"folder", "vault", "notes"} and arg:
            path = Path(arg).expanduser()
            if path.is_dir():
                return path.resolve()
    if settings.notes.strip():
        for item in settings.notes.split(","):
            path = Path(item.strip()).expanduser()
            if path.is_dir():
                return path.resolve()
    vaults = [path for path in discover_notes("") if path != demo_vault().resolve()]
    if vaults:
        return vaults[0]
    # The demo vault is read-only sample data. Coach notes go in the data folder.
    notes = settings.data_dir.expanduser() / "notes"
    notes.mkdir(parents=True, exist_ok=True)
    return notes.resolve()


def write_note(root: Path, stem: str, body: str) -> Path | None:
    """Create one markdown note at the folder root. Never writes outside that folder."""
    root = root.resolve()
    if not root.is_dir():
        return None
    slug = _SLUG.sub("-", stem.lower()).strip("-")[:80] or "coach-note"
    path = _unused(root, slug)
    if path.parent != root:
        return None
    path.write_text(body.rstrip() + "\n", encoding="utf-8")
    return path


def _unused(root: Path, slug: str) -> Path:
    path = root / f"{slug}.md"
    n = 2
    while path.exists():
        path = root / f"{slug}-{n}.md"
        n += 1
    return path
