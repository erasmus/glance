"""Sessions of the coding agents on this machine: where they ran, when, and a title.

Only the working folder, the time, a title the tool generated (or the user set) and a pull
request link are read. Never prompts or replies. A store that is absent, locked or not what
is expected gives no sessions.
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from glance.paths import Paths
from glance.text import clean

TITLE_MAX = 120
PR_PREFIX = "https://github.com/"
LINE_MAX = 65_536  # a title, folder or PR record is far shorter; longer lines are skipped unread
ROW_MAX = 2_000
FILE_MAX = 2_000
CWD_LINES = 60


@dataclass(frozen=True)
class Session:
    modified: datetime
    agent: str
    file: Path | None = None  # read for a title only when the session is shown
    title: str | None = None


def encode_claude_dir(path: Path) -> str:
    return re.sub(r"[^A-Za-z0-9-]", "-", str(Path(path).absolute()))


def _mtime(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime).astimezone()


def _lines(path: Path):
    """Lines of at most LINE_MAX characters; longer ones are left out."""
    with path.open("r", encoding="utf-8", errors="replace") as f:
        rest = False
        while line := f.readline(LINE_MAX):
            whole = line.endswith("\n") or len(line) < LINE_MAX
            if whole and not rest:
                yield line
            rest = not whole


def _record(line: str) -> dict:
    try:
        record = json.loads(line)
    except (ValueError, RecursionError):
        return {}
    return record if isinstance(record, dict) else {}


def _cwd(path: Path) -> Path | None:
    try:
        for n, line in enumerate(_lines(path)):
            if n >= CWD_LINES:
                break
            if '"cwd"' in line:
                value = _record(line).get("cwd")
                if isinstance(value, str) and value.startswith("/") and "\0" not in value:
                    return Path(value)
    except OSError:
        pass
    return None


def _files(folder: Path, pattern: str) -> list[tuple[datetime, Path]]:
    found = []
    try:
        for f in folder.glob(pattern):
            try:
                if f.is_file():
                    found.append((_mtime(f), f))
            except OSError:
                continue
    except OSError:
        return []
    return sorted(found, key=lambda x: x[0], reverse=True)


def _rows(db: Path, query: str) -> list[tuple]:
    if not db.is_file():
        return []
    try:
        con = sqlite3.connect(f"file:{quote(str(db))}?mode=ro", uri=True, timeout=0.5)
        try:
            return con.execute(query).fetchmany(ROW_MAX)
        finally:
            con.close()
    except (sqlite3.Error, ValueError) as exc:
        print(f"glance: cannot read {db.name}: {type(exc).__name__}", file=sys.stderr)
        return []


def _when(value: object, per_second: int = 1) -> datetime | None:
    try:
        return datetime.fromtimestamp(float(value) / per_second).astimezone()  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _title(value: object) -> str | None:
    return clean(value.strip(), TITLE_MAX) or None if isinstance(value, str) else None


def _codex_title(title: object, name: object, first: object, preview: object) -> str | None:
    """A name the user gave, or a title that is not just the start of what they typed."""
    if _title(name):
        return _title(name)
    if not isinstance(title, str) or not title.strip():
        return None
    start = title.strip().rstrip(".…").strip()[:40]
    for typed in (first, preview):
        if isinstance(typed, str) and typed.strip().startswith(start):
            return None
    return _title(title)


def _codex(paths: Paths) -> list[tuple[Path, Session]]:
    if paths.codex_dir is None:
        return []
    out = []
    for db in sorted(paths.codex_dir.glob("state_*.sqlite"))[-1:]:
        for cwd, title, name, first, preview, updated in _rows(
            db, "select cwd, title, name, first_user_message, preview, updated_at from threads"
                " order by updated_at desc"
        ):
            when = _when(updated)
            if when and isinstance(cwd, str) and cwd.startswith("/"):
                out.append((Path(cwd), Session(when, "codex", title=_codex_title(title, name, first, preview))))
    return out


def _opencode(paths: Paths) -> list[tuple[Path, Session]]:
    if paths.opencode_dir is None:
        return []
    out = []
    for cwd, title, updated in _rows(
        paths.opencode_dir / "opencode.db",
        "select directory, title, time_updated from session where parent_id is null"
        " order by time_updated desc",
    ):
        when = _when(updated, 1000)
        if when and isinstance(cwd, str) and cwd.startswith("/"):
            named = _title(title)
            if named and named.startswith("New session"):
                named = None
            out.append((Path(cwd), Session(when, "opencode", title=named)))
    return out


def _pi(paths: Paths) -> list[tuple[Path, Session]]:
    if paths.pi_dir is None:
        return []
    out = []
    for when, f in _files(paths.pi_dir / "sessions", "*/*.jsonl")[:FILE_MAX]:
        cwd = _cwd(f)
        if cwd:
            out.append((cwd, Session(when, "pi", file=f)))
    return out


_cache: dict[tuple, list[tuple[Path, Session]]] = {}


def clear_cache() -> None:
    _cache.clear()


def _others(paths: Paths) -> list[tuple[Path, Session]]:
    """Every Codex, OpenCode and Pi session, read once per run."""
    key = (paths.codex_dir, paths.opencode_dir, paths.pi_dir)
    if key not in _cache:
        _cache[key] = _codex(paths) + _opencode(paths) + _pi(paths)
    return _cache[key]


def sessions_for(paths: Paths, folders: list[Path]) -> list[Session]:
    """The sessions run in these folders, newest first."""
    found: dict[Path, Session] = {}
    for folder in folders:
        for when, f in _files(paths.claude_dir / encode_claude_dir(folder), "*.jsonl"):
            found[f] = Session(when, "claude", file=f)
    others = [
        s for cwd, s in _others(paths)
        if any(cwd == f or cwd.is_relative_to(f) for f in folders)
    ]
    return sorted([*found.values(), *others], key=lambda s: s.modified, reverse=True)


def session_folders(paths: Paths) -> list[Path]:
    """Every folder an agent has worked in."""
    out: dict[Path, None] = {}
    try:
        folders = [p for p in paths.claude_dir.iterdir() if p.is_dir()]
    except OSError:
        folders = []
    for folder in folders:
        for _, f in _files(folder, "*.jsonl")[:1]:
            cwd = _cwd(f)
            if cwd:
                out[cwd] = None
    for cwd, _ in _others(paths):
        out[cwd] = None
    return list(out)


def describe(session: Session) -> tuple[str | None, str | None]:
    """Title and pull request URL of one session."""
    if session.file is None:
        return session.title, None
    title = session.title
    pr_url = None
    for line in _lines(session.file):
        if session.agent == "claude":
            if '"ai-title"' not in line and '"pr-link"' not in line:
                continue
            record = _record(line)
            if record.get("type") == "ai-title":
                title = _title(record.get("aiTitle")) or title
            elif record.get("type") == "pr-link":
                value = record.get("prUrl")
                pr_url = value if isinstance(value, str) and value.startswith(PR_PREFIX) else None
        elif '"session_info"' in line:
            record = _record(line)
            if record.get("type") == "session_info":
                title = _title(record.get("name")) or title
    return title, pr_url
