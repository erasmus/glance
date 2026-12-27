"""Assemble board.json from discovery, sources and signals; the glance-collect CLI."""
from __future__ import annotations

import json
import re
import signal
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from glance import agents, statussetup
from glance.atomic import write_json
from glance.activity import read_activity, weight
from glance.config import Config, ProjectConfig, load_config, set_override
from glance.detail import write_details
from glance.discovery import Project, discover_all, is_active, recency, select
from glance.launch import Execute, execute, note_command, open_command
from glance.paths import Paths
from glance.selection import MAX_COUNT, Selection, load_selection, recommended, save_selection
from glance.runner import Run, run as real_run
from glance.sources.files import read_files, read_log
from glance.sources.sessions import read_sessions
from glance.sources.signals import _repo, git_signals, github_signals, issues_block, wiki_signals
from glance.sources.status import read_status
from glance.text import clean

VERSION = 1
# "issues" shows only when the project has a GitHub repo with open issues.
DEFAULT_SOURCES = ["sessions", "status", "issues"]
VAULT_SOURCES = ["log", "files"]
COMMANDS = {"pin": ("pin", True), "unpin": ("pin", False), "hide": ("hide", True), "unhide": ("hide", False)}
ZERO_ACTIVITY = {"sessions_week": 0, "commits_week": 0, "days": [0] * 7}
USAGE = ("usage: glance-collect [collect | pin <slug> | unpin <slug> | hide <slug> | unhide <slug> | hidden"
         " | open <slug> | open-note <slug> <file> | candidates [path...]"
         " | select <count> <fill 0|1> <github 0|1> <path...> | status-setup [apply]]")
SLUG = re.compile(r"[a-z0-9][a-z0-9-]*")
MAX_WARNINGS = 20
WARNING_MAX = 200


def _safe(slug: str, what: str, fn: Callable[[], object], warnings: list[str] | None = None) -> object:
    """Call fn; on any exception log one line naming the project and source (and keep it in
    `warnings`), return None."""
    try:
        return fn()
    except Exception as exc:  # one broken source must not take down anything else
        detail = " ".join(str(exc).split())
        line = f"{slug}: {what} failed: {type(exc).__name__}: {detail}"
        print("glance: " + line, file=sys.stderr)
        if warnings is not None:
            warnings.append(line)
        return None


def _sources(project: Project) -> list[str]:
    if project.cfg.sources is not None:
        return project.cfg.sources
    return VAULT_SOURCES if project.cfg.vault else DEFAULT_SOURCES


def _read(source: str, project: Project, paths: Paths, now: datetime) -> dict | None:
    # Looked up at call time so tests can monkeypatch the module-level readers.
    if source == "sessions":
        return read_sessions(paths, project)
    if source == "status":
        return read_status(
            paths.status_dir, project.slug, now, project.last_commit, project.last_activity
        )
    if source == "log":
        return read_log(project)
    if source == "files":
        return read_files(project)
    return None


def _entry(
    project: Project, paths: Paths, now: datetime, run: Run, fetch_github: bool, warnings: list[str],
    use_github: bool = True,
) -> tuple[dict, bool]:
    """One project's board entry, and whether its GitHub data still wants a fetch."""
    slug = project.slug
    sources = _sources(project)
    wants_issues = "issues" in sources

    signals = {}
    for name, fn in (
        ("git", lambda: git_signals(project, run)),
        ("github", lambda: github_signals(project, paths, now, run, fetch_github, issues=wants_issues)),
        ("wiki", lambda: wiki_signals(project)),
    ):
        if name == "github" and not use_github:
            continue
        value = _safe(slug, name, fn, warnings)
        if value is not None:
            signals[name] = value
    # The issue list feeds the issues block only; signals.github keeps its counts.
    top = signals["github"].pop("top", None) if "github" in signals else None

    blocks = []
    for source in sources:
        if source == "issues":
            block = _safe(slug, source, lambda: issues_block(top, project.cfg.issues_sort), warnings)
        else:
            block = _safe(slug, source, lambda: _read(source, project, paths, now), warnings)
        if block:
            blocks.append(block)

    activity = _safe(slug, "activity", lambda: read_activity(paths, project, now, run), warnings)
    if activity is None:
        activity = {**ZERO_ACTIVITY, "days": list(ZERO_ACTIVITY["days"])}
    github = signals.get("github")
    labels = github.get("labels") if isinstance(github, dict) else None
    priority = sum(
        v for v in (labels or {}).values() if isinstance(v, int) and not isinstance(v, bool)
    )
    has_status = any(b.get("kind") == "status" for b in blocks)

    wants_github = use_github and (github is None or github.get("old") is True) and (
        _safe(slug, "github repo", lambda: _repo(project, run)) is not None
    )
    last = project.last_activity
    return {
        "slug": slug,
        "name": clean(project.name),
        "path": clean(str(project.path)),  # to show; commands find the folder by slug
        "pinned": project.cfg.pin,
        "last_activity": last.isoformat() if last is not None else None,
        "blocks": blocks,
        "signals": signals,
        "activity": activity,
        "weight": weight(activity, priority, has_status, project.cfg.pin),
        "color": project.cfg.color or "",
    }, wants_github


def _order(entry: dict) -> tuple:
    """Weight descending, then last activity descending (none last), then slug."""
    last = entry["last_activity"]
    recency = -datetime.fromisoformat(last).timestamp() if last is not None else float("inf")
    return (-entry["weight"], recency, entry["slug"])


def _assemble(
    paths: Paths, now: datetime, run: Run, fetch_github: bool, cfg: Config | None = None,
    named: str | None = None,
) -> tuple[dict, bool, list[Project]]:
    cfg = cfg if cfg is not None else load_config(paths)
    found = discover_all(cfg, paths, run)
    selection = load_selection(paths)
    setup = selection is None and not cfg.exists
    # Nothing is asked of GitHub until the user has been through setup.
    use_github = cfg.github and not setup and (selection is None or selection.github)
    projects = select(found, cfg, now, selection)
    warnings = list(cfg.warnings)
    if named is not None and all(p.slug != named for p in found):
        warnings.append(f"no project is called {named}")
        if not fetch_github:  # the first of a collect's passes: say it once
            print("glance: " + warnings[-1], file=sys.stderr)
    entries = [_entry(p, paths, now, run, fetch_github, warnings, use_github) for p in projects]
    board = {
        "version": VERSION,
        "setup": setup,
        "generated": now.isoformat(),
        "window_days": max(1, cfg.window_days),
        "hidden": sum(p.cfg.hide for p in found),
        "warnings": [clean(w, WARNING_MAX) for w in warnings[:MAX_WARNINGS]],
        "projects": sorted((e for e, _ in entries), key=_order),
    }
    return board, any(wants for _, wants in entries), projects


def build_board(
    paths: Paths, now: datetime, run: Run, fetch_github: bool, cfg: Config | None = None
) -> dict:
    return _assemble(paths, now, run, fetch_github, cfg)[0]


def write_board(board: dict, path: Path) -> None:
    """Write board as JSON, atomically (see glance.atomic)."""
    write_json(board, path)


def _details(
    board: dict, projects: list[Project], cfg: Config, paths: Paths, now: datetime, run: Run
) -> None:
    """The per-project detail files, always after the board file; never fails the collect."""
    _safe("details", "write", lambda: write_details(board, projects, cfg, paths, now, run))


def collect(paths: Paths, now: datetime, run: Run, named: str | None = None) -> int:
    """Write local data first; fetch GitHub and write again only when it is missing or old."""
    cfg = load_config(paths)  # once, so a config problem is reported once
    board, wants_github, projects = _assemble(paths, now, run, fetch_github=False, cfg=cfg, named=named)
    write_board(board, paths.board)
    _details(board, projects, cfg, paths, now, run)
    if wants_github:
        board, _, projects = _assemble(paths, now, run, fetch_github=True, cfg=cfg, named=named)
        write_board(board, paths.board)
        _details(board, projects, cfg, paths, now, run)
    return 0


def _find(paths: Paths, run: Run, slug: str) -> Project | None:
    project = next((p for p in discover_all(load_config(paths), paths, run) if p.slug == slug), None)
    if project is None:
        print(f"glance: no project is called {slug}", file=sys.stderr)
    return project


def _open(paths: Paths, run: Run, slug: str, launch: Execute) -> int:
    project = _find(paths, run, slug)
    return 1 if project is None else launch(open_command(project), project.path)


def _open_note(paths: Paths, run: Run, slug: str, file: str, launch: Execute) -> int:
    project = _find(paths, run, slug)
    if project is None:
        return 1
    argv = note_command(project, file)
    if argv is None:
        print(f"glance: {slug}: not a page of this vault", file=sys.stderr)
        return 1
    return launch(argv, Path.home())


def _short(path: Path) -> str:
    home, text = str(Path.home()), str(path)
    return "~" + text[len(home):] if text == home or text.startswith(home + "/") else text


def _typed(text: str) -> Path | None:
    """A folder the user typed, or None."""
    try:
        path = Path(text.strip()).expanduser()
        if not path.is_absolute():
            path = Path.home() / path
        path = path.resolve()
        return path if path.is_dir() and path != Path.home().resolve() else None
    except (OSError, ValueError, RuntimeError):
        return None


def candidates(paths: Paths, now: datetime, run: Run, typed: list[str]) -> dict:
    """What the setup selector lists: every project found, the picked and the recommended ones."""
    cfg = load_config(paths)
    selection = load_selection(paths)
    added = [p for p in map(_typed, typed) if p is not None]
    error = next((f"{t}: not a folder" for t in typed if _typed(t) is None), "")
    if added:
        cfg.projects = cfg.projects + [ProjectConfig(path=p) for p in added]
    found = sorted(discover_all(cfg, paths, run), key=recency)
    number = recommended(sum(is_active(p, cfg, now) for p in found), len(found))
    suggested = {p.slug for p in found[:number]}
    picked = {p.slug for p in select(found, cfg, now, selection)} if selection or cfg.exists else set()
    return {
        "max": MAX_COUNT,
        "recommended": number,
        "count": selection.count if selection else max(1, len(picked) or number),
        "fill": bool(selection and selection.fill),
        "github": cfg.github and (selection is None or selection.github),
        "searched": [clean(_short(r)) for r in cfg.roots],
        "error": clean(error),
        "projects": [
            {
                "path": str(p.path),
                "name": clean(p.name),
                "shown": clean(_short(p.path)),
                "last_activity": p.last_activity.isoformat() if p.last_activity else None,
                "selected": p.slug in picked,
                "recommended": p.slug in suggested,
                "added": p.path in added,
            }
            for p in found[:300]
        ],
    }


def _select(paths: Paths, now: datetime, run: Run, args: list[str]) -> int:
    count, fill, github, *chosen = args
    if not (count.isdigit() and 1 <= int(count) <= MAX_COUNT and {fill, github} <= {"0", "1"}):
        print(USAGE, file=sys.stderr)
        return 2
    folders = [_typed(c) for c in chosen]
    if None in folders:
        print(f"glance: not a folder: {chosen[folders.index(None)]}", file=sys.stderr)
        return 1
    selection = Selection(int(count), folders[: int(count)], fill == "1", github == "1")
    save_selection(paths, selection)
    # Picking a project that was hidden brings it back.
    for project in discover_all(load_config(paths), paths, run):
        if project.cfg.hide and set(selection.projects).intersection(project.paths):
            set_override(paths, project.slug, "hide", False)
    return collect(paths, now, run)


def run_cli(argv: list[str], paths: Paths, now: datetime, run: Run, launch: Execute = execute) -> int:
    if not argv or argv == ["collect"]:
        return collect(paths, now, run)
    agents.clear_cache()
    if argv[0] == "candidates":
        print(json.dumps(candidates(paths, now, run, argv[1:])))
        return 0
    if argv[0] == "select" and len(argv) >= 4:
        return _select(paths, now, run, argv[1:])
    if argv == ["status-setup"]:
        print(json.dumps(statussetup.preview(paths)))
        return 0
    if argv == ["status-setup", "apply"]:
        statussetup.apply(paths)
        print(json.dumps(statussetup.preview(paths)))
        return 0
    if argv == ["hidden"]:
        for project in discover_all(load_config(paths), paths, run):
            if project.cfg.hide:
                print(project.slug)
        return 0
    if len(argv) >= 2 and SLUG.fullmatch(argv[1]):
        if argv[0] in COMMANDS and len(argv) == 2:
            key, value = COMMANDS[argv[0]]
            set_override(paths, argv[1], key, value)
            return collect(paths, now, run, named=argv[1])
        if argv[0] == "open" and len(argv) == 2:
            return _open(paths, run, argv[1], launch)
        if argv[0] == "open-note" and len(argv) == 3:
            return _open_note(paths, run, argv[1], argv[2], launch)
    print(USAGE, file=sys.stderr)
    return 2


def _terminate(signum: int, frame: object) -> None:
    # Unwind instead of dying on the spot, so temp files are removed and the
    # process groups of running git/gh children are killed (glance.runner).
    raise SystemExit(128 + signum)


def main(argv: list[str]) -> int:
    signal.signal(signal.SIGTERM, _terminate)
    try:
        return run_cli(argv, Paths.default(), datetime.now().astimezone(), real_run)
    except Exception as exc:  # the overlay shows the first line of stderr
        print(f"glance: {type(exc).__name__}: {' '.join(str(exc).split())}", file=sys.stderr)
        return 1
