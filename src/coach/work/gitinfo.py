"""Git dates and recent history. Missing git or a non-repo returns empty results."""

import subprocess
from pathlib import Path


def run_git(root: Path, args: list[str], timeout: int = 15) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout


def is_git_repo(root: Path) -> bool:
    return (root / ".git").exists() and run_git(root, ["rev-parse", "--is-inside-work-tree"]) is not None


def commit_times(root: Path) -> dict[str, float]:
    """Latest commit time per tracked path. Newest commits are walked first."""
    if not is_git_repo(root):
        return {}
    output = run_git(root, ["log", "--pretty=format:>>%ct", "--name-only", "--no-renames"], timeout=20)
    if not output:
        return {}
    times: dict[str, float] = {}
    current: float | None = None
    for line in output.splitlines():
        if line.startswith(">>"):
            try:
                current = float(line[2:])
            except ValueError:
                current = None
            continue
        rel = line.strip().replace("\\", "/")
        if rel and current is not None and rel not in times:
            times[rel] = current
    return times


def recent_commits(root: Path, since_days: int = 14, limit: int = 40) -> list[dict]:
    """Commit subject plus changed paths, newest first."""
    if not is_git_repo(root):
        return []
    output = run_git(
        root,
        [
            "log",
            f"--since={since_days}.days",
            f"-n{limit}",
            "--date=short",
            "--pretty=format:>>%h%x09%ad%x09%s",
            "--name-only",
            "--no-renames",
        ],
    )
    if not output:
        return []
    commits: list[dict] = []
    current: dict | None = None
    for line in output.splitlines():
        if line.startswith(">>"):
            parts = line[2:].split("\t", 2)
            if len(parts) < 3:
                current = None
                continue
            current = {"sha": parts[0], "date": parts[1], "subject": parts[2], "files": []}
            commits.append(current)
            continue
        rel = line.strip().replace("\\", "/")
        if rel and current is not None:
            current["files"].append(rel)
    return commits
