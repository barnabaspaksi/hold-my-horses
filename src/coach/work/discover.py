"""Find project folders and Obsidian vaults on this machine."""

from pathlib import Path

SKIP_DISCOVERY = {
    "AppData",
    "Application Data",
    "node_modules",
    ".git",
    ".venv",
    "venv",
    "__pycache__",
}


def discover_projects(workspace: Path) -> list[Path]:
    """A folder of git repos becomes several projects; otherwise the folder itself."""
    root = workspace.expanduser()
    if not root.is_dir():
        return []
    root = root.resolve()
    if (root / ".git").exists():
        return [root]
    children = sorted(
        child.resolve()
        for child in root.iterdir()
        if child.is_dir() and not child.name.startswith(".") and (child / ".git").exists()
    )
    return children or [root]


def demo_vault() -> Path:
    """The coding notes shipped with the coach, used when no folder is passed."""
    return Path(__file__).resolve().parents[1] / "demo" / "vault"


def discover_notes(notes: str, home: Path | None = None) -> list[Path]:
    """Use COACH_NOTES when set; otherwise a local vault, or the demo notes."""
    if notes.strip():
        found: list[Path] = []
        for item in notes.split(","):
            path = Path(item.strip()).expanduser()
            if path.is_dir():
                found.append(path.resolve())
        return found
    home = (home or Path.home()).expanduser()
    found = []
    seen: set[Path] = set()
    for start, depth in ((home / "Documents", 3), (home / "Obsidian", 2), (home, 2)):
        for vault in _vaults_under(start, depth):
            if vault not in seen:
                seen.add(vault)
                found.append(vault)
    if found:
        return found
    demo = demo_vault()
    return [demo] if demo.is_dir() else []


def _vaults_under(start: Path, depth: int) -> list[Path]:
    if depth < 0 or not start.is_dir():
        return []
    if (start / ".obsidian").is_dir():
        return [start.resolve()]
    found: list[Path] = []
    try:
        children = list(start.iterdir())
    except OSError:
        return []
    for child in children:
        if not child.is_dir() or child.name in SKIP_DISCOVERY or child.name.startswith("."):
            continue
        found.extend(_vaults_under(child, depth - 1))
    return found
