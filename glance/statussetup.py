"""Opt-in: the instruction that makes coding agents keep status files, added to their own file."""
from __future__ import annotations

import os
from pathlib import Path

from glance.paths import Paths

MARK = "## Glance status files"


def _short(path: Path) -> str:
    home = str(Path.home())
    text = str(path)
    return "~" + text[len(home):] if text.startswith(home + "/") else text


def block(paths: Paths) -> str:
    return f"""{MARK}

When your work in a session changed where a project stands (something
shipped, a decision made, a question opened or answered, the next step
changed), update that project's status file before you finish:
`{_short(paths.status_dir)}/<slug>.md`, where `<slug>` is the project's
main folder name in lower case, with each run of characters other than
a-z, 0-9 and hyphen replaced by one hyphen, and hyphens trimmed from both
ends. In a git worktree, use the main checkout's folder name.

Format:

    ---
    project: <slug>
    updated: <ISO 8601 time with offset>
    ---
    ## Status
    Two or three plain lines on where the project stands.

    ## Open questions
    - At most five, one line each.

    ## Next steps
    - At most five, one line each, most important first.
    - (you) A step only the user can do starts with "(you)", like this one.

Read the existing file first. Change only what your work changed and keep
the rest. Remove questions that were answered and steps that are done.
"""


def targets(paths: Paths) -> list[Path]:
    """The instruction file of each agent installed here; a file two agents share is listed once."""
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    wanted = [(paths.claude_dir.parent, "CLAUDE.md"), (paths.codex_dir, "AGENTS.md"),
              (paths.pi_dir, "AGENTS.md"), (config / "opencode", "AGENTS.md")]
    out: dict[Path, Path] = {}
    for folder, name in wanted:
        if folder is not None and folder.is_dir():
            out.setdefault((folder / name).resolve(), folder / name)
    return list(out.values())


def _done(path: Path) -> bool:
    try:
        return MARK in path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


def preview(paths: Paths) -> dict:
    return {"text": block(paths), "files": [{"path": _short(p), "done": _done(p)} for p in targets(paths)]}


def apply(paths: Paths) -> None:
    paths.status_dir.mkdir(parents=True, exist_ok=True)
    for path in targets(paths):
        if _done(path):
            continue
        with path.open("a", encoding="utf-8") as f:
            f.write(("\n" if path.stat().st_size else "") + block(paths))
