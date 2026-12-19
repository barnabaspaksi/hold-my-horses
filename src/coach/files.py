"""Read a text file the goal map already shows. Nothing outside those folders."""

from pathlib import Path

from coach.context.folder import MAX_FILE_BYTES, SKIP_DIRS, TEXT_SUFFIXES
from coach.secrets import is_secret_file


def readable_file(roots: list[Path], rel: str) -> Path | None:
    """A file under one configured folder, or None.

    ``rel`` is the path on a map node (``notes/today.md``, or ``repo/src/app.py``
    when several folders are mapped). ``..`` and links that leave the folder
    are refused.
    """
    rel = rel.strip().replace("\\", "/")
    if not rel or rel.startswith("/"):
        return None
    parts = Path(rel).parts
    if ".." in parts or any(part in SKIP_DIRS or part.startswith(".") for part in parts):
        return None
    if is_secret_file(rel):
        return None
    for root in roots:
        root = root.resolve()
        candidates = [root / rel]
        name = root.name + "/"
        if rel.startswith(name):
            candidates.append(root / rel[len(name) :])
        for candidate in candidates:
            try:
                path = candidate.resolve()
                path.relative_to(root)
            except (OSError, ValueError):
                continue
            if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
                return path
    return None


def read_text(path: Path) -> tuple[str, bool]:
    """File text, and whether it was cut at the size limit."""
    raw = path.read_bytes()
    truncated = len(raw) > MAX_FILE_BYTES
    return raw[:MAX_FILE_BYTES].decode("utf-8", errors="ignore"), truncated
