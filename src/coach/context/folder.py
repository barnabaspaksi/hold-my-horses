"""Local folder source: keyword search over text files. Offline, no index.

Good enough for one user and a few thousand files. Embedding search is a
separate plug-in (roadmap E3-04).
"""

import re
from pathlib import Path

from coach.domain import Snippet
from coach.secrets import is_secret_file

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
SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__", "dist", "build", ".mypy_cache"}
MAX_FILE_BYTES = 200_000
CHUNK_LINES = 40
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")


class FolderSource:
    name = "folder"

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).expanduser()

    def _files(self):
        if not self.root.is_dir():
            return
        for path in self.root.rglob("*"):
            if any(part in SKIP_DIRS for part in path.parts) or is_secret_file(path):
                continue
            if path.suffix.lower() in TEXT_SUFFIXES and path.is_file():
                if path.stat().st_size <= MAX_FILE_BYTES:
                    yield path

    def search(self, query: str, limit: int = 5) -> list[Snippet]:
        terms = {w.lower() for w in WORD.findall(query)}
        if not terms:
            return []
        hits: list[Snippet] = []
        for path in self._files():
            try:
                lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue
            for start in range(0, len(lines), CHUNK_LINES):
                chunk = lines[start : start + CHUNK_LINES]
                words = [w.lower() for w in WORD.findall("\n".join(chunk))]
                score = sum(words.count(t) for t in terms) + 2 * len(terms & set(words))
                if score:
                    hits.append(
                        Snippet(
                            source=self.name,
                            location=f"{path.relative_to(self.root)}:{start + 1}",
                            text="\n".join(chunk),
                            score=float(score),
                        )
                    )
        hits.sort(key=lambda s: s.score, reverse=True)
        return hits[:limit]
