from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path

from glance.atomic import write_json
from glance.lock import locked
from glance.paths import Paths

DEFAULT_LIMIT = 5
MAX_LIMIT = 9  # the overlay has a layout for each count up to this
DEFAULT_WINDOW_DAYS = 14
DEFAULT_ROOTS = ["~/Work", "~/Projects", "~/code", "~/src", "~/dev"]
VALID_SOURCES = ("sessions", "status", "log", "files", "issues")
FILES_MODES = ("changed", "opened")
ISSUE_SORTS = ("recent", "comments")
OVERRIDE_KEYS = ("pin", "hide")
TOP_KEYS = ("limit", "window_days", "roots", "project", "github")
PROJECT_KEYS = (
    "path", "name", "sources", "pin", "hide", "open", "github", "labels", "vault", "files_mode",
    "color", "issues_sort", "map", "catalog", "open_note",
)
DEFAULT_MAP = "Home.md"
DEFAULT_CATALOG = "index.md"
DEFAULT_OPEN_NOTE = ["xdg-open", "obsidian://open?vault={vault}&file={file}"]
MAX_LABELS = 10  # label counts are asked for in one fixed GitHub query
COLOR_NAME = re.compile(r"[a-z_]{1,20}")


@dataclass
class ProjectConfig:
    path: Path
    name: str | None = None
    sources: list[str] | None = None
    pin: bool = False
    hide: bool = False
    open: list[str] | None = None
    github: str | None = None
    labels: list[str] = field(default_factory=list)
    vault: bool = False
    files_mode: str = "changed"
    color: str | None = None
    issues_sort: str = "recent"
    map: str = DEFAULT_MAP
    catalog: str = DEFAULT_CATALOG
    open_note: list[str] = field(default_factory=lambda: list(DEFAULT_OPEN_NOTE))


@dataclass
class Config:
    limit: int
    window_days: int
    roots: list[Path]
    projects: list[ProjectConfig]
    warnings: list[str] = field(default_factory=list)  # what was wrong with the file
    auto: bool = False  # no roots configured: look two levels deep and where agents worked
    github: bool = True  # false turns every GitHub call off
    exists: bool = False  # there is a config file


def slug_for(path: Path) -> str:
    """The folder name in lower case, other runs of characters as `-`; never empty."""
    slug = re.sub(r"[^a-z0-9]+", "-", Path(path).name.lower()).strip("-")
    if slug:
        return slug
    return "p-" + hashlib.sha1(os.fsencode(str(path))).hexdigest()[:8]


class _Warnings(list):
    """What is wrong with the config file: kept for the board, one line each on stderr."""

    def __call__(self, message: str) -> None:
        line = "config: " + " ".join(message.split())
        print("glance: " + line, file=sys.stderr)
        self.append(line)


def _expand(value: str) -> Path:
    return Path(value).expanduser()


def _int(value: object, default: int) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else default


def _str_list(value: object) -> list[str] | None:
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return list(value)
    return None


def _color(value: object) -> str | None:
    """A palette key name such as "bright_cyan"; anything else is None."""
    return value if isinstance(value, str) and COLOR_NAME.fullmatch(value) else None


def _project(raw: object, _warn: _Warnings) -> ProjectConfig | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("path"), str):
        return None
    for key in raw:
        if key not in PROJECT_KEYS:
            _warn(f"[[project]] {raw['path']}: unknown key {key!r}")
    sources = _str_list(raw.get("sources"))
    if sources is not None:
        for s in sources:
            if s not in VALID_SOURCES:
                _warn(f"[[project]] {raw['path']}: unknown source {s!r}")
        sources = [s for s in sources if s in VALID_SOURCES]
    files_mode = raw.get("files_mode")
    labels = list(dict.fromkeys(_str_list(raw.get("labels")) or []))
    if len(labels) > MAX_LABELS:
        _warn(f"[[project]] {raw['path']}: at most {MAX_LABELS} labels are counted; "
              f"ignoring {', '.join(map(repr, labels[MAX_LABELS:]))}")
    issues_sort = raw.get("issues_sort", "recent")
    if issues_sort not in ISSUE_SORTS:
        _warn(f"[[project]] {raw['path']}: issues_sort must be \"recent\" or \"comments\", "
              f"got {issues_sort!r}; using \"recent\"")
        issues_sort = "recent"
    names = {}
    for key, default in (("map", DEFAULT_MAP), ("catalog", DEFAULT_CATALOG)):
        value = raw.get(key, default)
        if not isinstance(value, str) or not value.strip():
            _warn(f"[[project]] {raw['path']}: {key} must be a file name, got {value!r}; using {default!r}")
            value = default
        names[key] = value
    open_note = raw.get("open_note", DEFAULT_OPEN_NOTE)
    if _str_list(open_note) is None or not open_note:
        _warn(f"[[project]] {raw['path']}: open_note must be a non-empty list of strings, "
              f"got {open_note!r}; using the default")
        open_note = DEFAULT_OPEN_NOTE
    name, github = raw.get("name"), raw.get("github")
    return ProjectConfig(
        path=_expand(raw["path"]),
        name=name if isinstance(name, str) else None,
        sources=sources,
        pin=raw.get("pin") is True,
        hide=raw.get("hide") is True,
        open=_str_list(raw.get("open")),
        github=github if isinstance(github, str) else None,
        labels=_str_list(raw.get("labels")) or [],
        vault=raw.get("vault") is True,
        files_mode=files_mode if files_mode in FILES_MODES else "changed",
        color=_color(raw.get("color")),
        issues_sort=issues_sort,
        map=names["map"],
        catalog=names["catalog"],
        open_note=list(open_note),
    )


def load_overrides(paths: Paths) -> dict[str, dict[str, bool]]:
    try:
        data = json.loads(paths.overrides.read_text())
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    result: dict[str, dict[str, bool]] = {}
    for slug, entry in data.items():
        if isinstance(entry, dict):
            kept = {k: v for k, v in entry.items() if k in OVERRIDE_KEYS and isinstance(v, bool)}
            if kept:
                result[slug] = kept
    return result


def set_override(paths: Paths, slug: str, key: str, value: bool) -> None:
    if key not in OVERRIDE_KEYS:
        raise ValueError(f"override key must be one of {OVERRIDE_KEYS}, got {key!r}")
    with locked(paths.overrides.parent):
        data = load_overrides(paths)
        data.setdefault(slug, {})[key] = bool(value)
        write_json(dict(sorted(data.items())), paths.overrides)


def load_config(paths: Paths) -> Config:
    _warn = _Warnings()
    exists = True
    try:
        text = paths.config.read_text(encoding="utf-8")
    except OSError:
        text = ""  # no config file: the defaults
        exists = False
    except ValueError as exc:
        _warn(f"{paths.config}: not UTF-8 text ({exc}); using the defaults")
        text = ""
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        _warn(f"{paths.config}: {exc}; using the defaults")
        raw = {}
    for key in raw:
        if key not in TOP_KEYS:
            _warn(f"{paths.config}: unknown key {key!r}")
    roots = _str_list(raw.get("roots"))
    entries = raw.get("project")
    projects = [
        p for p in (_project(e, _warn) for e in (entries if isinstance(entries, list) else [])) if p
    ]
    overrides = load_overrides(paths)
    projects = [replace(p, **overrides.get(slug_for(p.path), {})) for p in projects]
    return Config(
        limit=max(1, min(MAX_LIMIT, _int(raw.get("limit"), DEFAULT_LIMIT))),
        window_days=_int(raw.get("window_days"), DEFAULT_WINDOW_DAYS),
        roots=[_expand(r) for r in (roots if roots is not None else DEFAULT_ROOTS)],
        projects=projects,
        warnings=list(_warn),
        auto=roots is None,
        github=raw.get("github") is not False,
        exists=exists,
    )
