"""Walk projects and vaults, re-reading a file only when size or mtime changed."""

from datetime import UTC, datetime
from pathlib import Path

from coach.secrets import is_secret_file
from coach.store import Store
from coach.work.gitinfo import commit_times
from coach.work.parse import PARSER_VERSION, parse_file, resolve_links

TEXT_SUFFIXES = {
    ".md",
    ".txt",
    ".rst",
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".go",
    ".rs",
    ".java",
    ".kt",
    ".rb",
    ".php",
    ".cs",
    ".sql",
    ".yaml",
    ".yml",
    ".toml",
    ".json",
    ".sh",
}
SKIP_DIRS = {
    ".git",
    ".obsidian",
    ".venv",
    "node_modules",
    "__pycache__",
    "dist",
    "build",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
    "data",
}
MAX_FILE_BYTES = 200_000


def iter_files(root: Path):
    if not root.is_dir():
        return
    for path in root.rglob("*"):
        if any(part in SKIP_DIRS for part in path.parts) or is_secret_file(path):
            continue
        if path.suffix.lower() in TEXT_SUFFIXES and path.is_file():
            try:
                if path.stat().st_size <= MAX_FILE_BYTES:
                    yield path
            except OSError:
                continue


def scan_roots(store: Store, roots: list[tuple[Path, str]]) -> dict:
    """Index each (root, kind) pair. kind is ``project`` or ``notes``."""
    seen: set[str] = set()
    root_keys = [str(root.resolve()) for root, _ in roots if root.is_dir()]
    files_read = 0
    records: list[dict] = []
    now = datetime.now(UTC).isoformat()

    for root, kind in roots:
        if not root.is_dir():
            continue
        root = root.resolve()
        project = root.name
        git_times = commit_times(root) if kind == "project" else {}
        for path in iter_files(root):
            try:
                stat = path.stat()
            except OSError:
                continue
            resolved = str(path.resolve())
            seen.add(resolved)
            relpath = path.relative_to(root).as_posix()
            existing = store.work_file(resolved)
            git_touch = git_times.get(relpath)
            if (
                existing
                and existing["mtime"] == stat.st_mtime
                and existing["size"] == stat.st_size
                and existing["root"] == str(root)
                and existing.get("parser") == PARSER_VERSION
            ):
                touched = _touch(stat.st_mtime, git_touch, None)
                if touched != existing["touched_at"]:
                    existing["touched_at"] = touched
                    existing["indexed_at"] = now
                    store.upsert_work_file(existing)
                records.append(existing)
                continue
            try:
                raw = path.read_bytes()
                text = raw.decode("utf-8", errors="ignore")
            except OSError:
                continue
            files_read += 1
            parsed = parse_file(path, relpath, text)
            record = {
                "path": resolved,
                "root": str(root),
                "root_kind": kind,
                "project": project,
                "relpath": relpath,
                "mtime": stat.st_mtime,
                "touched_at": _touch(stat.st_mtime, git_touch, parsed["front_touch"]),
                "size": stat.st_size,
                "digest": parsed["digest"],
                "title": parsed["title"],
                "summary": parsed["summary"],
                "links": parsed["links"],
                "tasks": [
                    {**task, "id": f"{resolved}:{task['line']}", "path": resolved, "project": project}
                    for task in parsed["tasks"]
                ],
                "indexed_at": now,
                "parser": PARSER_VERSION,
            }
            store.upsert_work_file(record)
            records.append(record)

    resolve_links(records)
    for record in records:
        store.upsert_work_file(record)
    store.delete_work_files_except(root_keys, seen)
    store.commit()
    return {"files_seen": len(seen), "files_read": files_read, "records": store.work_files()}


def newest_mtime(roots: list[Path]) -> tuple[float, int]:
    newest = 0.0
    count = 0
    for root in roots:
        for path in iter_files(root):
            try:
                newest = max(newest, path.stat().st_mtime)
            except OSError:
                continue
            count += 1
    return newest, count


def _touch(mtime: float, git_touch: float | None, front_touch: float | None) -> float:
    # Tracked files use the commit time so a fresh checkout does not look like new work.
    touched = git_touch if git_touch is not None else mtime
    if front_touch is not None:
        touched = max(touched, front_touch)
    return touched
