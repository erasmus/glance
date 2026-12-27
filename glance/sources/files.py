from __future__ import annotations

import heapq
import json
import os
import re
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from glance.agents import _mtime as mtime
from glance.discovery import Project
from glance.text import clean, read_capped, read_tail

SKIP_DIRS = {"node_modules", "build", "dist", "target", "vendor", "__pycache__"}
MAX_FILES = 20_000
TITLE_MAX = 120
PATH_MAX = 300
LOG_LINE = re.compile(r"^## \[(\d{4}-\d{2}-\d{2})\] [^|]+ \| (.*)$")


def walk_names(root: Path) -> Iterator[Path]:
    """Paths of files under root, without looking at the files themselves, skipping
    hidden, `_` and build folders, hidden files (`.name`) and editor backups (`name~`).

    At most MAX_FILES names are produced.
    """
    count = 0
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith((".", "_")) and d not in SKIP_DIRS]
        for name in names:
            if name.startswith(".") or name.endswith("~"):
                continue
            count += 1
            if count > MAX_FILES:
                return
            yield Path(folder) / name


def walk_files(root: Path) -> Iterator[tuple[float, Path]]:
    """(mtime, path) of the files `walk_names` finds; unreadable ones are skipped."""
    for path in walk_names(root):
        try:
            modified = path.stat().st_mtime
        except OSError:
            continue
        yield modified, path


def _changed(root: Path, limit: int) -> list[dict]:
    found = [(ts, path.relative_to(root).as_posix()) for ts, path in walk_files(root)]
    return [
        {"path": clean(rel, PATH_MAX), "modified": datetime.fromtimestamp(ts).astimezone().isoformat()}
        for ts, rel in heapq.nlargest(limit, found)
    ]


def _opened(root: Path, limit: int) -> list[dict] | None:
    """Recently opened vault files, or None when Obsidian has no usable list."""
    try:
        data = json.loads(read_capped(root / ".obsidian" / "workspace.json"))
    except (OSError, ValueError):
        return None
    entries = data.get("lastOpenFiles") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return None
    base = root.resolve()
    items: list[dict] = []
    for entry in entries:
        if len(items) >= limit:
            break
        if not isinstance(entry, str) or not entry.strip():
            continue
        path = root / entry
        try:
            if not path.resolve().is_relative_to(base) or not path.is_file():
                continue
            items.append({"path": clean(entry, PATH_MAX), "modified": mtime(path).isoformat()})
        except OSError:
            continue
    return items or None


def read_files(project: Project, limit: int = 5) -> dict | None:
    root = project.path
    if project.cfg.vault and project.cfg.files_mode == "opened":
        opened = _opened(root, limit)
        if opened:
            return {"kind": "files", "label": "opened", "items": opened}
    try:
        items = _changed(root, limit)
    except OSError:
        items = []
    return {"kind": "files", "label": "changed", "items": items} if items else None


def read_log(project: Project, limit: int = 3) -> dict | None:
    if not project.cfg.vault:
        return None
    try:
        text = read_tail(project.path / "log.md")  # the newest entries are at the end
    except OSError:
        return None
    entries = []
    for line in text.splitlines():
        m = LOG_LINE.match(line)
        if m and m.group(2).strip():
            entries.append({"date": m.group(1), "title": clean(m.group(2).strip(), TITLE_MAX)})
    items = entries[::-1][:limit]
    return {"kind": "log", "items": items} if items else None
