from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from glance.atomic import write_json
from glance.config import MAX_LABELS
from glance.discovery import Project
from glance.paths import Paths
from glance.lock import locked
from glance.runner import Run
from glance.text import clean

GIT_TIMEOUT = 10.0
GH_TIMEOUT = 8.0
CACHE_SECONDS = 600
SUBJECT_MAX = 120
ISSUE_TITLE_MAX = 200
ISSUES_CACHED = 20  # the cache keeps the newest ten and the ten most commented
ISSUES_SHOWN = 7
PRS_CACHED = 20
PR_FIELDS = "number,title,updatedAt,url"
ISSUE_SORTS = ("recent", "comments")
LABEL_SLOTS = MAX_LABELS
_ISSUE = "number title updatedAt url comments { totalCount }"
_SLOTS = range(LABEL_SLOTS)
# One fixed query, one page, whatever the size of the repository: the open count,
# the ten newest and the ten most commented open issues, and the open count of each
# configured label. The repository and the labels are variables, never part of the
# text. ($lN defaults to "", which names no label.) `gh issue list` was dropped: its
# `comments` field carries every comment body, too slow on large repositories, and
# paging through every issue with --paginate cannot stop early.
ISSUES_QUERY = (
    "query($owner: String!, $name: String!, "
    + ", ".join(f'$l{i}: String = ""' for i in _SLOTS)
    + ") { repository(owner: $owner, name: $name) { "
    "open: issues(states: OPEN) { totalCount } "
    f"recent: issues(states: OPEN, first: {ISSUES_CACHED // 2}, "
    f"orderBy: {{field: UPDATED_AT, direction: DESC}}) {{ nodes {{ {_ISSUE} }} }} "
    f"commented: issues(states: OPEN, first: {ISSUES_CACHED // 2}, "
    f"orderBy: {{field: COMMENTS, direction: DESC}}) {{ nodes {{ {_ISSUE} }} }} "
    + " ".join(f"l{i}: label(name: $l{i}) {{ issues(states: OPEN) {{ totalCount }} }}" for i in _SLOTS)
    + " } }"
)
GITHUB_URL = "https://github.com/"
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
REMOTE_RE = re.compile(
    r"^(?:git@github\.com:|(?:https?|ssh|git)://(?:[^/@]+@)?github\.com(?::\d+)?/)"
    r"(?P<repo>[^/]+/[^/]+?)(?:\.git)?/?$"
)


def _own_filters(path: Path, run: Run) -> list[str] | None:
    """`-c` options that switch off the content filters the repository's own config defines,
    which `git status` would run; None when one cannot be switched off. Filters from the user's
    config (such as git-lfs) are left alone."""
    rc, out = run(
        ["git", "config", "-z", "--show-scope", "--includes", "--name-only", "--get-regexp",
         r"^filter\..*\.(clean|smudge|process|required)$"], path, GIT_TIMEOUT)
    if rc != 0:
        return []  # none defined
    fields = out.split("\0")
    options = []
    for scope, key in zip(fields[0::2], fields[1::2]):
        if scope not in ("local", "worktree"):
            continue
        if "=" in key:
            return None  # `-c` cannot name it
        options += ["-c", key + ("=false" if key.endswith(".required") else "=")]
    return options


def _dirty(path: Path, run: Run) -> bool:
    options = _own_filters(path, run)
    if options is None:
        return False
    rc, out = run(["git", *options, "status", "--porcelain"], path, GIT_TIMEOUT)
    return rc == 0 and bool(out.strip())


def git_signals(project: Project, run: Run) -> dict | None:
    rc, out = run(["git", "rev-parse", "--is-inside-work-tree"], project.path, GIT_TIMEOUT)
    if rc != 0 or out.strip() != "true":
        return None
    dirty = _dirty(project.path, run)
    rc, out = run(["git", "log", "-1", "--format=%s", "--branches"], project.path, GIT_TIMEOUT)
    subject = clean(out.strip(), SUBJECT_MAX) if rc == 0 else ""
    last = project.last_commit
    return {
        "last_commit": last.isoformat() if last is not None else None,
        "subject": subject,
        "dirty": dirty,
        "worktrees": len(project.paths),
    }


def _repo(project: Project, run: Run) -> str | None:
    configured = project.cfg.github
    if configured:
        return configured if REPO_RE.match(configured) else None
    rc, out = run(["git", "remote", "get-url", "origin"], project.path, GIT_TIMEOUT)
    if rc != 0:
        return None
    m = REMOTE_RE.match(out.strip())
    if m is None:
        return None
    repo = m.group("repo")
    return repo if REPO_RE.match(repo) else None


def _load_cache(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_cache(path: Path, repo: str, entry: dict) -> None:
    """Put one repository's entry in the cache file, keeping what others wrote meanwhile."""
    try:
        with locked(path.parent):
            write_json({**_load_cache(path), repo: entry}, path)
    except (OSError, ValueError, TypeError):
        pass


def _is_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _when(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        when = datetime.fromisoformat(value)
    except ValueError:
        return None
    return when if when.tzinfo is not None else None


def _issue(number: object, title: object, updated: object, comments: object, url: object) -> dict | None:
    """One issue for the top list, or None when it is malformed."""
    if not (_is_int(number) and number > 0 and isinstance(title, str) and _when(updated)):
        return None
    return {
        "number": number,
        "title": clean(title, ISSUE_TITLE_MAX),
        "updated": updated,
        "comments": comments if _is_int(comments) and comments > 0 else 0,
        "url": url if isinstance(url, str) and url.startswith(GITHUB_URL) else "",
    }


def _sorted(top: list[dict], sort: str) -> list[dict]:
    """Newest first; for "comments", most comments first and ties newest first."""
    newest = sorted(top, key=lambda i: _when(i["updated"]), reverse=True)
    if sort == "comments":
        return sorted(newest, key=lambda i: i["comments"], reverse=True)  # stable
    return newest


def _top(issues: list[dict]) -> list[dict]:
    """The newest and the most commented issues, at most ISSUES_CACHED, newest first."""
    half = ISSUES_CACHED // 2
    recent = _sorted(issues, "recent")
    keep = recent[:half]
    seen = {i["number"] for i in keep}
    extra = [i for i in _sorted(issues, "comments") if i["number"] not in seen][:half]
    return _sorted(keep + extra, "recent")


def _cached_top(raw: object) -> list[dict] | None:
    if not isinstance(raw, list):
        return None
    out = []
    for item in raw[:ISSUES_CACHED]:
        if isinstance(item, dict):
            kept = _issue(item.get("number"), item.get("title"), item.get("updated"),
                          item.get("comments"), item.get("url"))
            if kept is not None:
                out.append(kept)
    return out


def _pr(number: object, title: object, updated: object, url: object) -> dict | None:
    """One open pull request for the cached list, or None when it is malformed."""
    if not (_is_int(number) and number > 0 and isinstance(title, str) and _when(updated)):
        return None
    return {
        "number": number,
        "title": clean(title, ISSUE_TITLE_MAX),
        "updated": updated,
        "url": url if isinstance(url, str) and url.startswith(GITHUB_URL) else "",
    }


def _cached_prs(raw: object) -> list[dict] | None:
    if not isinstance(raw, list):
        return None
    out = []
    for item in raw[:PRS_CACHED]:
        if isinstance(item, dict):
            kept = _pr(item.get("number"), item.get("title"), item.get("updated"), item.get("url"))
            if kept is not None:
                out.append(kept)
    return out


def _fetched_prs(raw: list) -> list[dict]:
    """The newest PRS_CACHED well-formed items of a `gh pr list` answer, newest first."""
    out = []
    for item in raw:
        if isinstance(item, dict):
            kept = _pr(item.get("number"), item.get("title"), item.get("updatedAt"), item.get("url"))
            if kept is not None:
                out.append(kept)
    out.sort(key=lambda i: _when(i["updated"]), reverse=True)
    return out[:PRS_CACHED]


def issues_block(top: object, sort: str, limit: int = ISSUES_SHOWN) -> dict | None:
    """The issues block from a top list (board: 7 items), or None when there is nothing to show."""
    if not isinstance(top, list) or not top:
        return None
    sort = sort if sort in ISSUE_SORTS else "recent"
    return {"kind": "issues", "sort": sort, "items": _sorted(top, sort)[:limit]}


def _from_cache(entry: object, wanted: list[str], now: datetime) -> dict | None:
    if not isinstance(entry, dict):
        return None
    issues, prs, fetched = entry.get("issues"), entry.get("prs"), entry.get("fetched")
    if not (_is_int(issues) and _is_int(prs) and isinstance(fetched, str)):
        return None
    try:
        when = datetime.fromisoformat(fetched)
    except ValueError:
        return None
    if when.tzinfo is None:
        return None
    raw = entry.get("labels")
    raw = raw if isinstance(raw, dict) else {}
    labels = {n: raw[n] for n in wanted if n in raw and _is_int(raw[n])}
    age = (now - when).total_seconds()
    out = {
        "issues": issues,
        "prs": prs,
        "labels": labels,
        "fetched": fetched,
        "old": not (0 <= age < CACHE_SECONDS),
    }
    top = _cached_top(entry.get("top"))
    if top is not None:
        out["top"] = top
    pr_items = _cached_prs(entry.get("pr_items"))
    if pr_items is not None:
        out["pr_items"] = pr_items
    return out


def _gh_json(args: list[str], run: Run) -> object:
    # Never inside the project: gh would run git there. The repository is always named.
    rc, out = run(["gh", *args], Path.home(), GH_TIMEOUT)
    if rc != 0:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


def _total(conn: object) -> int | None:
    value = conn.get("totalCount") if isinstance(conn, dict) else None
    return value if _is_int(value) and value >= 0 else None


def _nodes(conn: object) -> list[dict]:
    nodes = conn.get("nodes") if isinstance(conn, dict) else None
    out = []
    for n in nodes if isinstance(nodes, list) else []:
        if isinstance(n, dict):
            kept = _issue(n.get("number"), n.get("title"), n.get("updatedAt"),
                          _total(n.get("comments")), n.get("url"))
            if kept is not None:
                out.append(kept)
    return out


def _fetch(repo: str, wanted: list[str], now: datetime, run: Run) -> dict | None:
    owner, name = repo.split("/", 1)
    args = ["api", "graphql", "-f", "query=" + ISSUES_QUERY, "-f", f"owner={owner}", "-f", f"name={name}"]
    for slot, label in enumerate(wanted[:LABEL_SLOTS]):
        args += ["-f", f"l{slot}={label}"]  # -f: always a string, never read from a file
    data = _gh_json(args, run)
    if not isinstance(data, dict) or data.get("errors"):
        return None
    found = data.get("data")
    found = found.get("repository") if isinstance(found, dict) else None
    open_count = _total(found.get("open")) if isinstance(found, dict) else None
    if open_count is None:
        return None
    prs = _gh_json(
        ["pr", "list", "-R", repo, "--state", "open", "--limit", "200", "--json", PR_FIELDS],
        run,
    )
    if not isinstance(prs, list):
        return None
    counts = {}
    for slot, label in enumerate(wanted[:LABEL_SLOTS]):
        hit = found.get(f"l{slot}")  # null: no such label
        counts[label] = (_total(hit.get("issues")) or 0) if isinstance(hit, dict) else 0
    unique = {}
    for item in _nodes(found.get("recent")) + _nodes(found.get("commented")):
        unique.setdefault(item["number"], item)
    return {
        "issues": open_count,
        "prs": len(prs),
        "labels": counts,
        "fetched": now.isoformat(),
        "top": _top(list(unique.values())),
        "pr_items": _fetched_prs(prs),
    }


def github_signals(
    project: Project, paths: Paths, now: datetime, run: Run, fetch: bool, issues: bool = False,
    pr_list: bool = False,
) -> dict | None:
    """Issue and PR counts; with `issues`, also "top", the list the issues block is made from;
    with `pr_list`, also "pr_items", the open pull requests the detail view lists."""
    result = _github(project, paths, now, run, fetch, issues)
    if result is not None:
        if not issues:
            result.pop("top", None)
        if not pr_list:
            result.pop("pr_items", None)
    return result


def _github(
    project: Project, paths: Paths, now: datetime, run: Run, fetch: bool, issues: bool
) -> dict | None:
    try:
        repo = _repo(project, run)
        if repo is None:
            return None
        wanted = list(dict.fromkeys(project.cfg.labels))[:LABEL_SLOTS]
        cache = _load_cache(paths.github_cache)
        cached = _from_cache(cache.get(repo), wanted, now)
        if cached is not None and any(n not in cached["labels"] for n in wanted):
            cached["old"] = True  # labels were added to the config since the fetch
        if cached is not None and issues and "top" not in cached:
            cached["old"] = True  # fetched before the issue list was kept
        if cached is not None and "pr_items" not in cached:
            cached["old"] = True  # fetched before the pull request list was kept
        if cached is not None and (not fetch or not cached["old"]):
            return cached
        if not fetch:
            return None
        fresh = _fetch(repo, wanted, now, run)
        if fresh is None:
            if cached is not None:
                cached["old"] = True
            return cached
        _save_cache(paths.github_cache, repo, fresh)
        return {**fresh, "old": False}
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def wiki_signals(project: Project) -> dict | None:
    if not project.cfg.vault:
        return None
    count = 0
    try:
        for entry in (project.path / "_inbox").iterdir():
            try:
                if not entry.name.startswith(".") and entry.is_file():
                    count += 1
            except OSError:
                continue
    except OSError:
        pass
    return {"inbox": count}
