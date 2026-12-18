"""Recent commits and changed paths from a local git repo."""

import re
from pathlib import Path

from coach.domain import Snippet
from coach.work.gitinfo import recent_commits, run_git

WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")


class GitSource:
    name = "git"

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).expanduser()

    def search(self, query: str, limit: int = 5) -> list[Snippet]:
        terms = {word.lower() for word in WORD.findall(query)}
        if not terms or not self.root.is_dir():
            return []
        hits: list[Snippet] = []
        for commit in recent_commits(self.root, since_days=3650, limit=40):
            blob = " ".join([commit["subject"], *commit["files"]]).lower()
            score = sum(blob.count(term) for term in terms) + 2 * len(terms & set(WORD.findall(blob)))
            if not score:
                continue
            files = ", ".join(commit["files"][:8])
            hits.append(
                Snippet(
                    source=self.name,
                    location=f"{self.root.name}@{commit['sha']}",
                    text=f"{commit['date']} {commit['subject']}\n{files}".strip(),
                    score=float(score),
                )
            )
        hits.extend(self._diff_hits(terms))
        hits.sort(key=lambda snippet: snippet.score, reverse=True)
        return hits[:limit]

    def _diff_hits(self, terms: set[str]) -> list[Snippet]:
        output = run_git(self.root, ["log", "--since=7.days", "-n", "6", "-p", "--no-renames", "--", "."])
        if not output:
            return []
        hits: list[Snippet] = []
        current_loc = f"{self.root.name}@diff"
        chunk: list[str] = []
        for line in output.splitlines():
            if line.startswith("commit "):
                self._keep(hits, current_loc, chunk, terms)
                current_loc = f"{self.root.name}@{line.split()[1][:8]}"
                chunk = []
                continue
            changed = line.startswith("+") or line.startswith("-") or line.startswith("diff --git")
            if changed and not line.startswith("+++") and not line.startswith("---"):
                chunk.append(line[:200])
            if len(chunk) >= 40:
                self._keep(hits, current_loc, chunk, terms)
                chunk = []
        self._keep(hits, current_loc, chunk, terms)
        return hits

    def _keep(self, hits: list[Snippet], location: str, chunk: list[str], terms: set[str]) -> None:
        if not chunk:
            return
        text = "\n".join(chunk)
        words = [word.lower() for word in WORD.findall(text)]
        score = sum(words.count(term) for term in terms)
        if score:
            hits.append(Snippet(source=self.name, location=location, text=text[:1200], score=float(score)))
