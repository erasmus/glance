"""This week's work on a project, and the weight that sizes its tile on the board."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from glance.agents import sessions_for
from glance.discovery import GIT_TIMEOUT, Project
from glance.paths import Paths
from glance.runner import Run
from glance.sources.files import walk_files

DAYS = 7
MAX_GIT_LINES = 5_000


def _index(when: datetime, today: date, now: datetime, window: int = DAYS) -> int | None:
    """Position of `when` in the `window`-day list (0 oldest, last today), or None outside it."""
    i = window - 1 - (today - when.astimezone(now.tzinfo).date()).days
    return i if 0 <= i < window else None


def _commit_times(project: Project, start: datetime, run: Run) -> list[datetime]:
    # discovery sets last_commit only for the top of a git checkout with commits, so a
    # plain folder (even one inside another repository) never runs git here.
    if project.last_commit is None:
        return []
    rc, out = run(
        ["git", "log", "--branches", f"--since={start.isoformat()}", "--format=%cI"],
        project.path,
        GIT_TIMEOUT,
    )
    if rc != 0:
        return []
    times = []
    for line in out.splitlines()[:MAX_GIT_LINES]:
        try:
            when = datetime.fromisoformat(line.strip())
        except ValueError:
            continue
        if when.tzinfo is not None:
            times.append(when)
    return times


def read_activity(
    paths: Paths, project: Project, now: datetime, run: Run, window: int = DAYS
) -> dict:
    """Sessions and commits (or, for a vault, changed files) per local day.

    `days` covers `window` days (7 for the board); the `_week` counts always cover the last 7.
    Only session file modification times are read, never their content.
    """
    window = max(1, window)
    today = now.date()
    start = datetime.combine(today - timedelta(days=max(window, DAYS) - 1), time(), tzinfo=now.tzinfo)
    days = [0] * window

    sessions = 0
    for session in sessions_for(paths, project.paths):
        modified = session.modified
        if _index(modified, today, now) is not None:
            sessions += 1
        i = _index(modified, today, now, window)
        if i is not None:
            days[i] += 1

    commits = 0
    for when in _commit_times(project, start, run):
        if _index(when, today, now) is not None:
            commits += 1
        i = _index(when, today, now, window)
        if i is not None and not project.cfg.vault:
            days[i] += 1

    activity: dict = {"sessions_week": sessions, "commits_week": commits}
    if project.cfg.vault:
        changes = 0
        for ts, _ in walk_files(project.path):
            when = datetime.fromtimestamp(ts, now.tzinfo)
            if _index(when, today, now) is not None:
                changes += 1
            i = _index(when, today, now, window)
            if i is not None:
                days[i] += 1
        activity["changes_week"] = changes
    activity["days"] = days
    return activity


def weight(activity: dict, priority_issues: int, has_status: bool, pinned: bool) -> float:
    """Tile weight; a vault's changed files stand in for commits."""
    work = activity.get("changes_week", activity.get("commits_week", 0))
    base = activity.get("sessions_week", 0) + work / 4 + 2 * priority_issues + (1 if has_status else 0)
    return round(base * (1.5 if pinned else 1), 2)
