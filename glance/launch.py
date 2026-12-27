"""`glance-collect open` and `open-note`: the commands come from the config, never from a data file."""
from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote

from glance.discovery import Project
from glance.sources.wikimap import Resolver

DEFAULT_OPEN = ["xdg-terminal-exec", "--dir={path}"]
Execute = Callable[[list[str], Path], int]


def execute(argv: list[str], cwd: Path) -> int:
    """Become the command. Returns only when it could not start."""
    try:
        os.chdir(cwd)
        os.execvp(argv[0], argv)
    except (OSError, ValueError, IndexError) as exc:
        print(f"glance: cannot run {argv[:1]}: {exc}", file=sys.stderr)
    return 127


def open_command(project: Project) -> list[str]:
    return [arg.replace("{path}", str(project.path)) for arg in project.cfg.open or DEFAULT_OPEN]


def note_command(project: Project, file: str) -> list[str] | None:
    """The command that opens one page, or None unless it is a `.md` file inside the vault."""
    if not project.cfg.vault or not file.lower().endswith(".md") or "\\" in file:
        return None
    vault = Resolver(project.path)
    parts = vault._parts(file)
    if parts is None or "/".join(parts) != file or vault.inside(project.path / file) is None:
        return None
    try:
        values = {"{vault}": quote(project.path.name, safe=""), "{file}": quote(file, safe="")}
    except UnicodeEncodeError:
        return None
    out = []
    for arg in project.cfg.open_note:  # the values are encoded: they hold no "{" to replace again
        for key, value in values.items():
            arg = arg.replace(key, value)
        out.append(arg)
    return out
