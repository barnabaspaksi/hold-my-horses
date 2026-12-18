"""Pull a short record out of one work file: title, summary, links, tasks, dates."""

import hashlib
import re
from datetime import UTC, datetime
from pathlib import Path

WIKI = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
TASK = re.compile(r"^\s*[-*]\s+\[([ xX~!])\]\s+(.*\S)\s*$")
HEADING = re.compile(r"^#{1,3}\s+(.*\S)\s*$")
TODO = re.compile(r"^\s*(?:#|//|/\*+|\*|--)\s*(TODO|FIXME)\b[:\s-]*(.*)$", re.IGNORECASE)
FRONT_DATE = re.compile(r"^(updated|date)\s*:\s*['\"]?(\d{4}-\d{2}-\d{2})", re.IGNORECASE)
STATUS = {" ": "open", "~": "doing", "!": "blocked", "x": "done", "X": "done"}
PARSER_VERSION = 4
MARKDOWN_SUFFIXES = {".md", ".txt", ".rst"}


def file_digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_file(path: Path, relpath: str, text: str) -> dict:
    title = path.stem
    summary = ""
    links: list[str] = []
    tasks: list[dict] = []
    front_touch: float | None = None
    lines = text.splitlines()
    body_start = 0
    if lines and lines[0].strip() == "---":
        for index, line in enumerate(lines[1:], start=1):
            if line.strip() == "---":
                body_start = index + 1
                break
            if match := FRONT_DATE.match(line.strip()):
                front_touch = _day_stamp(match.group(2))
            if line.lower().startswith("title:"):
                title = line.split(":", 1)[1].strip().strip("\"'") or title

    markdown = path.suffix.lower() in MARKDOWN_SUFFIXES
    paragraph: list[str] = []
    for offset, line in enumerate(lines[body_start:], start=body_start + 1):
        if markdown and (match := HEADING.match(line)):
            if title == path.stem:
                title = match.group(1).strip()
            continue
        if markdown:
            links.extend(target.strip() for target in WIKI.findall(line))
        if markdown and (match := TASK.match(line)):
            tasks.append(
                {
                    "title": match.group(2).strip(),
                    "status": STATUS.get(match.group(1), "open"),
                    "line": offset,
                }
            )
            continue
        if not markdown and (match := TODO.search(line)):
            detail = match.group(2).strip(" :-\t") or match.group(1)
            detail = detail.rstrip("*/").strip() or match.group(1)
            tasks.append({"title": detail[:180], "status": "open", "line": offset})
        if not summary and line.strip() and not line.startswith("#"):
            paragraph.append(line.strip())
            if len(" ".join(paragraph)) >= 160 or len(paragraph) >= 2:
                summary = " ".join(paragraph)[:180]

    if not summary and paragraph:
        summary = " ".join(paragraph)[:180]
    return {
        "title": title[:160],
        "summary": summary,
        "links": links,
        "tasks": tasks,
        "front_touch": front_touch,
        "digest": file_digest(text.encode("utf-8", errors="ignore")),
        "relpath": relpath,
    }


def resolve_links(records: list[dict]) -> None:
    """Turn wiki link text into paths of notes that exist in the same scan."""
    known = {record["path"] for record in records}
    by_stem: dict[str, str] = {}
    by_rel: dict[str, str] = {}
    for record in records:
        by_stem.setdefault(Path(record["relpath"]).stem.lower(), record["path"])
        by_rel[record["relpath"].lower().removesuffix(".md")] = record["path"]
        by_rel[record["relpath"].lower()] = record["path"]
    for record in records:
        resolved: list[str] = []
        for link in record["links"]:
            if link in known:
                target = link
            else:
                key = link.replace("\\", "/").strip().lower().removesuffix(".md")
                target = by_rel.get(key) or by_stem.get(Path(key).name)
            if target and target != record["path"] and target not in resolved:
                resolved.append(target)
        record["links"] = resolved


def _day_stamp(value: str) -> float | None:
    try:
        return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=UTC).timestamp()
    except ValueError:
        return None
