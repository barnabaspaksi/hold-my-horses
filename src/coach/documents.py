"""Find passages in the person's documents, for coaches that answer from them.

Most coaches only see indexed titles and summaries (ADR 0002). A pack with
``reads_documents: true`` gets the matching text itself, so it can answer
questions such as "how do I request vacation?" and name the source (ADR 0012).
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from coach.concepts import STOP, WORD
from coach.context.base import ContextSource
from coach.domain import Snippet
from coach.work.discover import demo_vault

DOCUMENT_SUFFIXES = {".md", ".txt", ".rst"}
CANDIDATES = 200  # per source, before code files and duplicates are dropped


def search_documents(sources: Iterable[ContextSource], question: str, limit: int = 5) -> list[Snippet]:
    """Best matching passages from text documents. Skips code, git history and the demo notes."""
    query = " ".join(word for word in WORD.findall(question) if word.lower() not in STOP)
    if not query:
        return []
    demo = demo_vault().resolve()
    hits: list[Snippet] = []
    for source in sources:
        root = getattr(source, "root", None)
        if source.name == "git" or (isinstance(root, Path) and root.resolve() == demo):
            continue
        hits.extend(source.search(query, CANDIDATES))
    hits.sort(key=lambda hit: hit.score, reverse=True)

    found: list[Snippet] = []
    seen: set[str] = set()
    for hit in hits:
        if Path(file_of(hit.location)).suffix.lower() not in DOCUMENT_SUFFIXES or hit.text in seen:
            continue
        seen.add(hit.text)  # the same file can be reached through two configured folders
        found.append(hit)
        if len(found) == limit:
            break
    return found


def file_of(location: str) -> str:
    """``handbook/leave.md:41`` -> ``handbook/leave.md``."""
    path, sep, line = location.rpartition(":")
    return path if sep and line.isdigit() else location
