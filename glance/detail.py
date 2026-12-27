"""Per-project detail files for the overlay's full-screen view, written next to board.json."""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from glance.activity import read_activity
from glance.atomic import write_json
from glance.config import Config
from glance.discovery import GIT_TIMEOUT, Project
from glance.paths import Paths
from glance.runner import Run
from glance.sources.files import read_files, read_log
from glance.sources.sessions import read_sessions
from glance.sources.signals import GITHUB_URL, _repo, github_signals, issues_block
from glance.sources.status import read_status
from glance.sources.wikimap import read_wikimap
from glance.text import clean

VERSION = 1
MAX_SESSIONS = 20
MAX_ISSUES = 20
MAX_COMMITS = 15
MAX_BRANCHES = 20
MAX_LOG = 10
MAX_FILES = 20
TEXT_MAX = 200
MAX_WINDOW = 366
MAX_UNPUSHED = 1000
# NUL separates fields; a subject is one line and cannot hold NUL, so it cannot be confused.
COMMIT_FORMAT = "--format=%x00%H%x00%cI%x00%S%x00%s"
BRANCH_FORMAT = "--format=%(refname:lstrip=2)%00%(committerdate:iso-strict)%00%(HEAD)"
HEADS = "refs/heads/"


def _unpushed(project: Project, run: Run) -> set[str] | None:
    """Commits on local branches that no remote-tracking branch has; None when unknown."""
    rc, out = run(
        ["git", "log", "--branches", "--not", "--remotes", f"--max-count={MAX_UNPUSHED}", "--format=%H"],
        project.path, GIT_TIMEOUT,
    )
    return set(out.split()) if rc == 0 else None


def _commits(project: Project, run: Run, repo: str | None) -> list[dict]:
    rc, out = run(
        ["git", "log", "--branches", "--source", "-n", str(MAX_COMMITS), COMMIT_FORMAT],
        project.path, GIT_TIMEOUT,
    )
    if rc != 0:
        return []
    parts = out.split("\x00")[1:]  # every record starts with a NUL
    local = _unpushed(project, run) if repo else None
    items = []
    for sha, when, ref, subject in zip(parts[0::4], parts[1::4], parts[2::4], parts[3::4]):
        pushed = local is not None and sha not in local
        items.append({
            "subject": clean(subject.strip(), TEXT_MAX),
            "when": when,
            "branch": clean(ref.removeprefix(HEADS), TEXT_MAX),
            "url": f"{GITHUB_URL}{repo}/commit/{sha}" if pushed else "",
        })
    return items[:MAX_COMMITS]


def _worktree_branches(project: Project, run: Run) -> set[str]:
    """Branches checked out in a linked worktree (not in the project's own checkout)."""
    rc, out = run(["git", "worktree", "list", "--porcelain"], project.path, GIT_TIMEOUT)
    if rc != 0:
        return set()
    own = str(project.path.resolve())
    branches: set[str] = set()
    where = None
    for line in out.splitlines():
        if line.startswith("worktree "):
            where = line[len("worktree "):]
        elif line.startswith("branch " + HEADS) and where is not None:
            if str(Path(where).resolve()) != own:
                branches.add(line[len("branch " + HEADS):])
    return branches


def _pushed_branches(project: Project, run: Run) -> set[str]:
    rc, out = run(
        ["git", "for-each-ref", "--format=%(refname:lstrip=3)", "refs/remotes/origin"],
        project.path, GIT_TIMEOUT,
    )
    return set(out.splitlines()) if rc == 0 else set()


def _branches(project: Project, run: Run, repo: str | None) -> list[dict]:
    rc, out = run(
        ["git", "for-each-ref", "--sort=-committerdate", f"--count={MAX_BRANCHES}", BRANCH_FORMAT, "refs/heads"],
        project.path, GIT_TIMEOUT,
    )
    if rc != 0:
        return []
    linked = _worktree_branches(project, run)
    pushed = _pushed_branches(project, run) if repo else set()
    items = []
    for line in out.splitlines():
        fields = line.split("\x00")
        if len(fields) != 3 or not fields[0]:
            continue
        name, when, head = fields
        items.append({
            "name": clean(name, TEXT_MAX),
            "when": when,
            "worktree": name in linked,
            "current": head.strip() == "*",
            "url": GITHUB_URL + repo + "/tree/" + quote(name, errors="replace") if name in pushed else "",
        })
    return items[:MAX_BRANCHES]


def _status(project: Project, paths: Paths, now: datetime) -> dict | None:
    block = read_status(
        paths.status_dir, project.slug, now, project.last_commit, project.last_activity, whole=True
    )
    if block is None:
        return None
    return {k: block[k] for k in ("updated", "stale", "status", "questions", "next")}


def _window(cfg: Config) -> int:
    return min(max(1, cfg.window_days), MAX_WINDOW)


def _common(project: Project, cfg: Config, now: datetime, entry: dict, kind: str) -> dict:
    return {
        "version": VERSION,
        "generated": now.isoformat(),
        "slug": project.slug,
        "kind": kind,
        "name": entry["name"],
        "path": entry["path"],
        "color": entry["color"],
        "pinned": entry["pinned"],
        "signals": entry["signals"],
        "weight": entry["weight"],
        "window_days": _window(cfg),
    }


def _wiki(project: Project, cfg: Config, now: datetime, entry: dict) -> dict:
    log = read_log(project, limit=MAX_LOG)
    files = read_files(project, limit=MAX_FILES)
    wiki = read_wikimap(project.path, project.cfg.map, project.cfg.catalog, now)
    inbox = (entry["signals"].get("wiki") or {}).get("inbox", 0)
    return {
        **_common(project, cfg, now, entry, "wiki"),
        "map_file": project.cfg.map,
        "catalog_file": project.cfg.catalog,
        "missing": wiki["missing"],
        "missing_reason": wiki["missing_reason"],
        "vault": clean(project.path.name),
        "areas": wiki["areas"],
        "log": log["items"] if log else [],
        "files": files["items"] if files else [],
        "inbox": inbox if isinstance(inbox, int) else 0,
        "totals": wiki["totals"],
    }


def build_detail(
    project: Project, cfg: Config, paths: Paths, now: datetime, run: Run, entry: dict
) -> dict:
    """The detail contract (version 1) for one project, from its finished board entry.

    Reads the GitHub cache only; it never calls GitHub.
    """
    if project.cfg.vault:
        return _wiki(project, cfg, now, entry)

    sources = project.cfg.sources if project.cfg.sources is not None else None
    wants_issues = sources is None or "issues" in sources
    github = None
    if "github" in entry["signals"]:
        github = github_signals(project, paths, now, run, False, issues=wants_issues, pr_list=True)
    sessions = read_sessions(paths, project, limit=MAX_SESSIONS)
    window = _window(cfg)
    is_git = project.last_commit is not None  # the top of a git checkout with commits
    repo = _repo(project, run) if is_git else None
    return {
        **_common(project, cfg, now, entry, "code"),
        "sessions": sessions["items"] if sessions else [],
        "status": _status(project, paths, now),
        "issues": issues_block((github or {}).get("top"), project.cfg.issues_sort, MAX_ISSUES)
        if wants_issues else None,
        "prs": (github or {}).get("pr_items", [])[:20],
        "commits": _commits(project, run, repo) if is_git else [],
        "branches": _branches(project, run, repo) if is_git else [],
        "activity": _activity(paths, project, now, run, window),
    }


def _activity(paths: Paths, project: Project, now: datetime, run: Run, window: int) -> dict:
    a = read_activity(paths, project, now, run, window)
    return {k: a[k] for k in ("days", "sessions_week", "commits_week")}


def write_details(
    board: dict, projects: list[Project], cfg: Config, paths: Paths, now: datetime, run: Run
) -> None:
    """One detail file per board project, then the files of projects no longer on the board
    are removed. Only `*.json` files directly in the detail folder are ever deleted.
    Never raises: a project that fails is named on stderr and loses its own old detail file,
    so the overlay falls back to board data instead of showing it as current."""
    try:
        entries = {e["slug"]: e for e in board["projects"]}
        for project in projects:
            entry = entries.get(project.slug)
            if entry is None:
                continue
            try:
                write_json(build_detail(project, cfg, paths, now, run, entry),
                           paths.detail_dir / f"{project.slug}.json")
            except Exception as exc:
                text = " ".join(str(exc).split())
                print(f"glance: {project.slug}: detail failed: {type(exc).__name__}: {text}", file=sys.stderr)
                _remove_file(paths.detail_dir / f"{project.slug}.json")
        _prune(paths.detail_dir, set(entries))
    except Exception as exc:
        print(f"glance: detail files failed: {type(exc).__name__}", file=sys.stderr)


def _remove_file(path: Path) -> None:
    """Delete one file (never a folder); a missing or undeletable file is left alone."""
    try:
        if not path.is_dir():
            path.unlink()
    except OSError:
        pass


def _prune(folder: Path, keep: set[str]) -> None:
    try:
        names = list(folder.iterdir())
    except OSError:
        return
    for path in names:
        if path.suffix == ".json" and path.stem not in keep and not path.is_dir():
            try:
                path.unlink()
            except OSError:
                pass
