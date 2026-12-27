from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path

from glance import agents
from glance.agents import encode_claude_dir, session_folders, sessions_for
from glance.config import Config, ProjectConfig, load_overrides, slug_for
from glance.paths import Paths
from glance.runner import Run
from glance.selection import Selection, load_selection

GIT_TIMEOUT = 10.0
WORKERS = 8  # git runs side by side, so many folders stay quick
TEMP_DIRS = (Path("/tmp"), Path("/var/tmp"), Path("/run"))


@dataclass
class Project:
    slug: str
    name: str
    path: Path
    paths: list[Path]
    cfg: ProjectConfig
    last_commit: datetime | None
    last_session: datetime | None

    @property
    def last_activity(self) -> datetime | None:
        times = [t for t in (self.last_commit, self.last_session) if t is not None]
        return max(times) if times else None


def _resolve(path: Path) -> Path:
    return Path(path).expanduser().resolve()


def _is_checkout(path: Path) -> bool:
    try:
        return (path / ".git").exists()
    except OSError:
        return False


def _children(folder: Path) -> list[Path]:
    try:
        return sorted(p for p in folder.iterdir() if not p.name.startswith(".") and p.is_dir())
    except OSError:
        return []


def _in_root(child: Path) -> list[Path]:
    """With no roots configured: a folder of checkouts stands for them, not for itself."""
    if _is_checkout(child):
        return [child]
    nested = [p for p in _children(child) if _is_checkout(p)]
    return nested or [child]


def _worked_in(folder: Path, home: Path, roots: set[Path]) -> Path | None:
    """The project an agent's working folder belongs to, or None if it is nobody's project."""
    try:
        path = folder.resolve()
        if not path.is_dir() or path == home or path in roots:
            return None
        if not path.is_relative_to(home) and any(path.is_relative_to(t) for t in TEMP_DIRS):
            return None
        for p in [path, *path.parents]:
            if p == home:
                break
            if _is_checkout(p):
                path = p
                break
        parts = path.relative_to(home).parts if path.is_relative_to(home) else path.parts
    except (OSError, RuntimeError, ValueError):
        return None
    return None if any(x.startswith(".") for x in parts) else path


def _candidates(
    cfg: Config, paths: Paths, chosen: list[Path]
) -> tuple[list[Path], dict[Path, ProjectConfig]]:
    home = _resolve(Path.home())
    roots = set()
    for r in cfg.roots:
        try:
            roots.add(_resolve(r))
        except (OSError, RuntimeError):
            continue
    seen: list[Path] = []
    configured: dict[Path, ProjectConfig] = {}

    def add(path: Path, from_root: bool) -> bool:
        try:
            if path.name.startswith(".") or not path.is_dir():
                return False
            resolved = _resolve(path)
        except (OSError, RuntimeError):
            return False
        if resolved == home or resolved.name.startswith("."):
            return False
        if from_root and resolved in roots:
            return False
        if resolved not in seen:
            seen.append(resolved)
        return True

    for root in cfg.roots:
        try:
            children = sorted(Path(root).expanduser().iterdir())
        except OSError:
            continue
        for child in children:
            for folder in _in_root(child) if cfg.auto and child.is_dir() else [child]:
                add(folder, from_root=True)
    if cfg.auto:
        for worked in session_folders(paths):
            project = _worked_in(worked, home, roots)
            if project is not None:
                add(project, from_root=True)
    for path in chosen:
        add(path, from_root=False)
    for pc in cfg.projects:
        if add(pc.path, from_root=False):
            configured.setdefault(_resolve(pc.path), pc)
    return seen, configured


def _git_identity(path: Path, run: Run) -> Path | None:
    """The git common dir when `path` is the top of a checkout, else None."""
    rc, out = run(["git", "rev-parse", "--show-toplevel", "--git-common-dir"], path, GIT_TIMEOUT)
    lines = out.splitlines()
    if rc != 0 or len(lines) != 2:
        return None
    if _resolve(Path(lines[0])) != path:
        return None  # a plain folder inside some other repository
    return _resolve(path / lines[1])


def _worktrees(path: Path, run: Run) -> list[Path]:
    rc, out = run(["git", "worktree", "list", "--porcelain"], path, GIT_TIMEOUT)
    if rc != 0:
        return []
    result: list[Path] = []
    current: Path | None = None
    for line in out.splitlines() + [""]:
        if line.startswith("worktree "):
            current = Path(line[len("worktree "):])
        elif line == "bare":
            current = None
        elif line == "" and current is not None:
            result.append(_resolve(current))
            current = None
    return result


def _last_commit(path: Path, run: Run) -> datetime | None:
    rc, out = run(["git", "log", "-1", "--format=%cI", "--branches"], path, GIT_TIMEOUT)
    if rc != 0 or not out.strip():
        return None
    try:
        when = datetime.fromisoformat(out.strip())
    except ValueError:
        return None
    return when if when.tzinfo is not None else None


def _group(candidates: list[Path], run: Run) -> list[tuple[Path, Path | None, list[Path]]]:
    """Fold linked worktrees into their owner: (main path, common dir, members)."""
    groups: dict[Path, list] = {}

    def identify(c: Path) -> tuple[bool, Path | None]:
        try:
            return True, _git_identity(c, run)
        except (OSError, ValueError, RuntimeError):
            return False, None  # this candidate only; discovery goes on

    with ThreadPoolExecutor(WORKERS) as pool:
        identities = list(pool.map(identify, candidates))
    for c, (ok, common) in zip(candidates, identities):
        if not ok:
            continue
        if common is None:
            groups[c] = [c, None, [c]]
            continue
        owner = common.is_relative_to(c)  # the main checkout holds its common dir
        main = c if owner or common.name != ".git" else common.parent
        entry = groups.get(common)
        if entry is None:
            groups[common] = [main, common, [c]]
        else:
            if owner:
                entry[0] = c
            entry[2].append(c)
    return [(m, cd, ms) for m, cd, ms in groups.values()]


def _unique_slug(path: Path, used: set[str]) -> str:
    slug = slug_for(path)
    if slug in used:
        slug = f"{slug_for(path.parent)}-{slug}"
    base, n = slug, 2
    while slug in used:
        slug, n = f"{base}-{n}", n + 1
    used.add(slug)
    return slug


def discover_all(cfg: Config, paths: Paths, run: Run) -> list[Project]:
    """Every project found, hidden and inactive ones too."""
    agents.clear_cache()
    overrides = load_overrides(paths)
    selection = load_selection(paths)
    candidates, configured = _candidates(cfg, paths, selection.projects if selection else [])
    groups = _group(candidates, run)

    def read_git(group: tuple) -> tuple[list[Path], datetime | None] | None:
        main, common, members = group
        try:
            if common is None:
                return [main], None
            listed = _worktrees(main, run)
            all_paths = [main] + [p for p in listed + members if p != main]
            return list(dict.fromkeys(all_paths)), _last_commit(main, run)
        except (OSError, ValueError, RuntimeError):
            return None

    with ThreadPoolExecutor(WORKERS) as pool:
        facts = list(pool.map(read_git, groups))
    used: set[str] = set()
    projects: list[Project] = []
    for (main, _, members), fact in zip(groups, facts):
        if fact is None:
            continue
        try:
            all_paths, last_commit = fact
            slug = _unique_slug(main, used)
            pc = configured.get(main) or next(
                (configured[m] for m in members if m in configured), None
            )
            if pc is None:
                pc = replace(ProjectConfig(path=main), **overrides.get(slug, {}))
            elif slug != slug_for(pc.path):
                pc = replace(pc, **overrides.get(slug, {}))
            sessions = sessions_for(paths, all_paths)
            projects.append(
                Project(
                    slug=slug,
                    name=pc.name or main.name,
                    path=main,
                    paths=all_paths,
                    cfg=pc,
                    last_commit=last_commit,
                    last_session=sessions[0].modified if sessions else None,
                )
            )
        except (OSError, ValueError, RuntimeError):
            continue
    return projects


def recency(project: Project) -> float:
    return -project.last_activity.timestamp() if project.last_activity else float("inf")


def is_active(project: Project, cfg: Config, now: datetime) -> bool:
    cutoff = now - timedelta(days=max(1, cfg.window_days))
    return project.last_activity is not None and project.last_activity >= cutoff


def select(
    projects: list[Project], cfg: Config, now: datetime, selection: Selection | None = None
) -> list[Project]:
    """The projects that go on the board.

    With a selection: what was picked, filled up with recent ones only if asked. Without:
    pinned first, then the most recent, up to the limit.
    """
    shown = sorted((p for p in projects if not p.cfg.hide), key=lambda p: (not p.cfg.pin, recency(p)))
    if selection is None:
        return [p for p in shown if p.cfg.pin or is_active(p, cfg, now)][: max(1, cfg.limit)]
    wanted = set(selection.projects)
    picked = [p for p in shown if wanted.intersection(p.paths)]
    if selection.fill:
        picked += [p for p in shown if p not in picked and is_active(p, cfg, now)]
    return picked[: selection.count]


def discover(cfg: Config, paths: Paths, now: datetime, run: Run) -> list[Project]:
    return select(discover_all(cfg, paths, run), cfg, now, load_selection(paths))
