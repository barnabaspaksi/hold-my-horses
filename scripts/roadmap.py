"""Print roadmap status per epic and the next open tasks.

Usage: uv run scripts/roadmap.py [path/to/ROADMAP.md]
"""

import re
import sys
from pathlib import Path

TASK = re.compile(r"^- \[(?P<mark>[ x~!])\] (?P<id>E\d+-\d+) (?P<title>.+)$")
EPIC = re.compile(r"^## (?P<id>E\d+) (?P<name>.+)$")
NAMES = {" ": "todo", "~": "doing", "x": "done", "!": "blocked"}


def parse(text: str) -> list[dict]:
    epics: list[dict] = []
    for line in text.splitlines():
        if m := EPIC.match(line):
            epics.append({"id": m["id"], "name": m["name"], "tasks": []})
        elif (m := TASK.match(line)) and epics:
            epics[-1]["tasks"].append({"id": m["id"], "status": NAMES[m["mark"]], "title": m["title"]})
    return epics


def main() -> None:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parents[1] / "docs/ROADMAP.md")
    epics = parse(path.read_text(encoding="utf-8"))
    for e in epics:
        done = sum(t["status"] == "done" for t in e["tasks"])
        print(f"{e['id']:4} {done:2}/{len(e['tasks']):<2} {e['name']}")
    print("\nIn progress / blocked:")
    for e in epics:
        for t in e["tasks"]:
            if t["status"] in ("doing", "blocked"):
                print(f"  [{t['status']}] {t['id']} {t['title']}")
    print("\nNext open task per epic:")
    for e in epics:
        nxt = next((t for t in e["tasks"] if t["status"] == "todo"), None)
        if nxt:
            print(f"  {nxt['id']} {nxt['title']}")


if __name__ == "__main__":
    main()
