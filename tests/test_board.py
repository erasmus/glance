import json
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from glance import board
from glance.config import load_overrides
from glance.discovery import encode_claude_dir
from glance.paths import Paths
from glance.runner import run as real_run

import ghfake

TZ = timezone(timedelta(hours=1))
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=TZ)
RECENT = NOW - timedelta(hours=2)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", "/dev/null")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))


def local_run(argv, cwd, timeout):
    if argv and argv[0] == "gh":
        raise AssertionError(f"gh called: {argv}")
    return real_run(argv, cwd, timeout)


def make_paths(tmp_path: Path) -> Paths:
    state = tmp_path / "state"
    return Paths(
        config=tmp_path / "config.toml",
        overrides=state / "overrides.json",
        board=state / "board.json",
        github_cache=state / "github-cache.json",
        status_dir=tmp_path / "status",
        claude_dir=tmp_path / "claude",
    )


def write_config(paths: Paths, roots: list[Path], extra: str = "") -> None:
    listed = ", ".join(f'"{r}"' for r in roots)
    paths.config.write_text(f"roots = [{listed}]\n{extra}")


def folder(path: Path) -> Path:
    path.mkdir(parents=True)
    return path


def session(paths: Paths, project: Path, name: str, when: datetime, title: str | None = "t"):
    d = paths.claude_dir / encode_claude_dir(project.resolve())
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{name}.jsonl"
    lines = ['{"type":"user","message":{"content":"secret prompt"}}']
    if title is not None:
        lines.append(json.dumps({"type": "ai-title", "aiTitle": title, "sessionId": name}))
    f.write_text("\n".join(lines) + "\n")
    os.utime(f, (when.timestamp(), when.timestamp()))
    return f


def status_file(paths: Paths, slug: str) -> None:
    paths.status_dir.mkdir(parents=True, exist_ok=True)
    (paths.status_dir / f"{slug}.md").write_text(
        f"---\nupdated: {RECENT.isoformat()}\n---\n## Status\nGoing well.\n"
        "## Open questions\n- Which one?\n## Next steps\n- Do it\n"
    )


def make_vault(path: Path) -> Path:
    folder(path)
    (path / "log.md").write_text("## [2026-12-12] ingest | First\n## [2026-12-13] ingest | Second\n")
    (path / "page.md").write_text("x")
    folder(path / "_inbox")
    (path / "_inbox" / "new.md").write_text("x")
    return path


def git(cwd: Path, *args: str, when: datetime | None = None) -> None:
    env = dict(os.environ)
    if when is not None:
        env["GIT_COMMITTER_DATE"] = env["GIT_AUTHOR_DATE"] = when.isoformat()
    subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True)


def make_repo(path: Path, when: datetime) -> Path:
    folder(path)
    git(path, "init", "-q", "-b", "main")
    (path / "f.txt").write_text("x")
    git(path, "add", "f.txt")
    git(path, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
        "commit", "-q", "-m", "first", when=when)
    return path


def by_slug(b: dict) -> dict:
    return {p["slug"]: p for p in b["projects"]}


def kinds(entry: dict) -> list[str]:
    return [blk["kind"] for blk in entry["blocks"]]


def is_iso(value: str) -> bool:
    return datetime.fromisoformat(value).tzinfo is not None


def test_board_matches_contract(tmp_path):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    repo = make_repo(root / "orbit", RECENT)
    session(paths, repo, "s1", RECENT, title="Fix the thing")
    status_file(paths, "orbit")
    vault = make_vault(tmp_path / "vault")
    write_config(paths, [root], f'[[project]]\npath = "{vault}"\nname = "Wiki"\n'
                 'vault = true\npin = true\nsources = ["log", "files"]\n')

    b = board.build_board(paths, NOW, local_run, fetch_github=False)

    assert set(b) == {"version", "setup", "generated", "window_days", "hidden", "warnings", "projects"}
    assert b["hidden"] == 0 and b["warnings"] == []
    assert b["version"] == 1 and is_iso(b["generated"]) and b["window_days"] == 14
    projects = by_slug(b)
    assert set(projects) == {"orbit", "vault"}
    ws = projects["orbit"]
    assert set(ws) == {"slug", "name", "path", "pinned", "last_activity", "blocks", "signals",
                       "activity", "weight", "color"}
    assert ws["activity"] == {"sessions_week": 1, "commits_week": 1, "days": [0, 0, 0, 0, 0, 0, 2]}
    assert ws["weight"] == 2.25  # 1 session + 1 commit / 4 + status
    assert ws["name"] == "orbit" and ws["path"] == str(repo.resolve())
    assert ws["pinned"] is False and is_iso(ws["last_activity"])
    assert kinds(ws) == ["sessions", "status"]
    item = ws["blocks"][0]["items"][0]
    assert set(item) == {"title", "last_active", "pr_url"} and is_iso(item["last_active"])
    st = ws["blocks"][1]
    assert is_iso(st["updated"]) and st["questions"] == ["Which one?"] and st["next"] == ["Do it"]
    assert set(ws["signals"]) == {"git"}
    assert ws["signals"]["git"]["subject"] == "first" and is_iso(ws["signals"]["git"]["last_commit"])

    wiki = projects["vault"]
    assert wiki["name"] == "Wiki" and wiki["pinned"] is True and wiki["last_activity"] is None
    assert kinds(wiki) == ["log", "files"]
    assert wiki["blocks"][0]["items"][0] == {"date": "2026-12-13", "title": "Second"}
    assert all(is_iso(i["modified"]) for i in wiki["blocks"][1]["items"])
    assert wiki["signals"] == {"wiki": {"inbox": 1}}
    assert set(wiki["activity"]) == {"sessions_week", "commits_week", "changes_week", "days"}
    assert isinstance(wiki["weight"], (int, float))
    assert "secret prompt" not in json.dumps(b)


def test_default_sources(tmp_path):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    for name in ("with-status", "without-status"):
        session(paths, folder(root / name), "s1", RECENT)
    status_file(paths, "with-status")
    vault = make_vault(tmp_path / "vault")
    write_config(paths, [root], f'[[project]]\npath = "{vault}"\nvault = true\npin = true\n')

    projects = by_slug(board.build_board(paths, NOW, local_run, False))
    assert kinds(projects["with-status"]) == ["sessions", "status"]
    assert kinds(projects["without-status"]) == ["sessions"]
    assert kinds(projects["vault"]) == ["log", "files"]


def github_cache(paths: Paths, repo: str, top: list | None, minutes: int = 1) -> None:
    entry = {"issues": len(top or []) or 3, "prs": 0, "labels": {},
             "fetched": (NOW - timedelta(minutes=minutes)).isoformat()}
    if top is not None:
        entry["top"] = top
    paths.github_cache.parent.mkdir(parents=True, exist_ok=True)
    paths.github_cache.write_text(json.dumps({repo: entry}))


def top_issue(number: int, hours_ago: int, comments: int = 0) -> dict:
    return {"number": number, "title": f"Made-up issue {number}", "comments": comments,
            "updated": (NOW - timedelta(hours=hours_ago)).isoformat(),
            "url": f"https://github.com/o/app/issues/{number}"}


def test_default_sources_end_with_issues_for_a_github_project(tmp_path):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    app = folder(root / "app")
    session(paths, app, "s1", RECENT)
    status_file(paths, "app")
    session(paths, folder(root / "local"), "s1", RECENT)
    vault = make_vault(tmp_path / "vault")
    write_config(paths, [root], f'[[project]]\npath = "{app}"\ngithub = "o/app"\n'
                 f'[[project]]\npath = "{vault}"\nvault = true\npin = true\ngithub = "o/app"\n')
    github_cache(paths, "o/app", [top_issue(n, n, comments=10 - n) for n in range(1, 10)])

    projects = by_slug(board.build_board(paths, NOW, local_run, False))
    entry = projects["app"]
    assert kinds(entry) == ["sessions", "status", "issues"]
    block = entry["blocks"][2]
    assert block["sort"] == "recent"
    assert [i["number"] for i in block["items"]] == [1, 2, 3, 4, 5, 6, 7]
    assert set(block["items"][0]) == {"number", "title", "updated", "comments", "url"}
    assert set(entry["signals"]["github"]) == {"issues", "prs", "labels", "fetched", "old"}
    assert kinds(projects["local"]) == ["sessions"]  # no GitHub repo, no issues block
    assert "issues" not in kinds(projects["vault"])
    assert set(projects["vault"]["signals"]["github"]) == {"issues", "prs", "labels", "fetched", "old"}


def test_issues_sort_comments_and_configured_position(tmp_path):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    app = folder(root / "app")
    session(paths, app, "s1", RECENT)
    write_config(paths, [root], f'[[project]]\npath = "{app}"\ngithub = "o/app"\n'
                 'issues_sort = "comments"\nsources = ["issues", "sessions"]\n')
    github_cache(paths, "o/app", [top_issue(1, 1, 0), top_issue(2, 5, 4), top_issue(3, 3, 4)])
    entry = by_slug(board.build_board(paths, NOW, local_run, False))["app"]
    assert kinds(entry) == ["issues", "sessions"]
    assert entry["blocks"][0]["sort"] == "comments"
    assert [i["number"] for i in entry["blocks"][0]["items"]] == [3, 2, 1]


def test_no_issues_block_without_open_issues_or_github_data(tmp_path):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    app = folder(root / "app")
    session(paths, app, "s1", RECENT)
    write_config(paths, [root], f'[[project]]\npath = "{app}"\ngithub = "o/app"\n')
    assert kinds(by_slug(board.build_board(paths, NOW, local_run, False))["app"]) == ["sessions"]
    github_cache(paths, "o/app", [])
    assert kinds(by_slug(board.build_board(paths, NOW, local_run, False))["app"]) == ["sessions"]


def test_cache_without_issue_list_is_refetched_for_the_issues_block(tmp_path, monkeypatch):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    app = folder(root / "app")
    session(paths, app, "s1", RECENT)
    write_config(paths, [root], f'[[project]]\npath = "{app}"\ngithub = "o/app"\n')
    github_cache(paths, "o/app", None)  # written before the issue list was cached
    calls = []

    def gh_with_issues(argv, cwd, timeout):
        if ghfake.is_issue_query(argv):
            calls.append(argv)
            return 0, ghfake.response(argv, [ghfake.issue(
                5, "2026-12-13T09:00:00Z", comments=1, title="Made-up",
                url="https://github.com/o/app/issues/5")])
        if argv[:3] == ["gh", "pr", "list"]:
            return 0, "[]"
        return real_run(argv, cwd, timeout)

    written = []
    monkeypatch.setattr(board, "write_board", lambda b, path: written.append(b))
    assert board.collect(paths, NOW, gh_with_issues) == 0
    assert len(written) == 2 and len(calls) == 1
    assert kinds(by_slug(written[0])["app"]) == ["sessions"]
    entry = by_slug(written[1])["app"]
    assert kinds(entry) == ["sessions", "issues"]
    assert entry["blocks"][1]["items"] == [{
        "number": 5, "title": "Made-up", "updated": "2026-12-13T09:00:00Z", "comments": 1,
        "url": "https://github.com/o/app/issues/5",
    }]


@pytest.mark.parametrize("order", [["sessions", "status"], ["status", "sessions"]])
def test_blocks_follow_configured_order(tmp_path, order):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    p = folder(root / "app")
    session(paths, p, "s1", RECENT)
    status_file(paths, "app")
    write_config(paths, [root], f'[[project]]\npath = "{p}"\nsources = {json.dumps(order)}\n')
    assert kinds(by_slug(board.build_board(paths, NOW, local_run, False))["app"]) == order


def test_empty_source_is_omitted(tmp_path):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    p = folder(root / "app")
    session(paths, p, "s1", RECENT, title=None)  # active, but no titled session
    write_config(paths, [root], f'[[project]]\npath = "{p}"\nsources = ["sessions", "status", "log"]\n')
    entry = by_slug(board.build_board(paths, NOW, local_run, False))["app"]
    assert entry["blocks"] == []


def test_failing_source_does_not_drop_project_or_others(tmp_path, monkeypatch, capsys):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    for name in ("one", "two"):
        session(paths, folder(root / name), "s1", RECENT)
        status_file(paths, name)
    write_config(paths, [root])
    real = board.read_sessions

    def flaky(paths, project, limit=5):
        if project.slug == "one":
            raise RuntimeError("boom")
        return real(paths, project, limit)

    monkeypatch.setattr(board, "read_sessions", flaky)
    monkeypatch.setattr(board, "wiki_signals", lambda p: {"inbox": 0})
    projects = by_slug(board.build_board(paths, NOW, local_run, False))

    assert kinds(projects["one"]) == ["status"]
    assert projects["one"]["signals"] == {"wiki": {"inbox": 0}}
    assert kinds(projects["two"]) == ["sessions", "status"]
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1 and "one" in err[0] and "sessions" in err[0]


def test_failing_signal_drops_only_that_signal(tmp_path, monkeypatch, capsys):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    session(paths, folder(root / "one"), "s1", RECENT)
    write_config(paths, [root])

    def bad(*a, **k):
        raise ValueError("nope")

    monkeypatch.setattr(board, "git_signals", bad)
    monkeypatch.setattr(board, "wiki_signals", lambda p: {"inbox": 2})
    entry = by_slug(board.build_board(paths, NOW, local_run, False))["one"]
    assert kinds(entry) == ["sessions"] and entry["signals"] == {"wiki": {"inbox": 2}}
    err = capsys.readouterr().err
    assert "one" in err and "git" in err


def test_unreadable_project_folder_is_survived(tmp_path, monkeypatch):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    gone = folder(root / "gone")
    session(paths, gone, "s1", RECENT)
    session(paths, folder(root / "kept"), "s1", RECENT)
    write_config(paths, [root], f'[[project]]\npath = "{gone}"\nsources = ["sessions", "files", "log"]\n')
    real = board.discover_all

    def discover_then_remove(*args):
        found = real(*args)
        shutil.rmtree(gone)
        return found

    monkeypatch.setattr(board, "discover_all", discover_then_remove)
    projects = by_slug(board.build_board(paths, NOW, local_run, False))
    assert set(projects) == {"gone", "kept"}
    assert kinds(projects["gone"]) == ["sessions"]
    assert kinds(projects["kept"]) == ["sessions"]


def test_write_is_atomic(tmp_path):
    target = tmp_path / "state" / "board.json"
    data = {"version": 1, "generated": NOW.isoformat(), "projects": []}
    board.write_board(data, target)
    board.write_board({**data, "projects": [{"slug": "x"}]}, target)
    assert json.loads(target.read_text())["projects"] == [{"slug": "x"}]
    assert [p.name for p in target.parent.iterdir()] == ["board.json"]


def test_write_failure_leaves_no_temp_file(tmp_path):
    target = tmp_path / "state" / "board.json"
    with pytest.raises(TypeError):
        board.write_board({"bad": object()}, target)
    assert list(target.parent.iterdir()) == []


def test_pin_command_sets_override_and_recollects(tmp_path):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    session(paths, folder(root / "old"), "s1", NOW - timedelta(days=60))
    session(paths, folder(root / "new"), "s1", RECENT)
    write_config(paths, [root])

    assert board.run_cli([], paths, NOW, local_run) == 0
    assert set(by_slug(json.loads(paths.board.read_text()))) == {"new"}

    assert board.run_cli(["pin", "old"], paths, NOW, local_run) == 0
    assert load_overrides(paths) == {"old": {"pin": True}}
    projects = by_slug(json.loads(paths.board.read_text()))
    assert set(projects) == {"old", "new"} and projects["old"]["pinned"] is True

    assert board.run_cli(["unpin", "old"], paths, NOW, local_run) == 0
    assert set(by_slug(json.loads(paths.board.read_text()))) == {"new"}


def test_hide_command_removes_project_from_board(tmp_path):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    for name in ("a", "b"):
        session(paths, folder(root / name), "s1", RECENT)
    write_config(paths, [root])

    assert board.run_cli(["hide", "a"], paths, NOW, local_run) == 0
    assert set(by_slug(json.loads(paths.board.read_text()))) == {"b"}
    assert board.run_cli(["unhide", "a"], paths, NOW, local_run) == 0
    assert set(by_slug(json.loads(paths.board.read_text()))) == {"a", "b"}


@pytest.mark.parametrize("argv", [["bogus"], ["pin"], ["hide", "a", "b"], ["collect", "x"]])
def test_bad_usage_returns_2(tmp_path, capsys, argv):
    paths = make_paths(tmp_path)
    assert board.run_cli(argv, paths, NOW, local_run) == 2
    err = capsys.readouterr().err
    assert len(err.strip().splitlines()) == 1 and "usage" in err.lower()
    assert not paths.board.exists() and not paths.overrides.exists()


def gh_run(argv, cwd, timeout):
    if ghfake.is_issue_query(argv):
        return 0, ghfake.response(argv, [ghfake.issue(1, "2026-12-13T09:00:00Z", labels=["P0"]),
                                         ghfake.issue(2, "2026-12-13T08:00:00Z")])
    if argv[:3] == ["gh", "pr", "list"]:
        return 0, json.dumps([{"number": 1}])
    return real_run(argv, cwd, timeout)


def test_collect_writes_local_first_then_github(tmp_path, monkeypatch):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    p = folder(root / "app")
    session(paths, p, "s1", RECENT)
    write_config(paths, [root], f'[[project]]\npath = "{p}"\ngithub = "o/app"\nlabels = ["P0"]\n')
    written = []
    real_write = board.write_board
    monkeypatch.setattr(board, "write_board", lambda b, path: (written.append(b), real_write(b, path)))

    assert board.collect(paths, NOW, gh_run) == 0

    assert len(written) == 2
    assert "github" not in by_slug(written[0])["app"]["signals"]
    gh = by_slug(written[1])["app"]["signals"]["github"]
    assert gh["issues"] == 2 and gh["prs"] == 1 and gh["labels"] == {"P0": 1} and gh["old"] is False
    for b in written:
        assert by_slug(b)["app"]["activity"] == {"sessions_week": 1, "commits_week": 0,
                                                 "days": [0, 0, 0, 0, 0, 0, 1]}
    assert by_slug(written[0])["app"]["weight"] == 1
    assert by_slug(written[1])["app"]["weight"] == 3  # 1 session + 2 * one P0 issue
    assert json.loads(paths.board.read_text()) == written[1]


def test_collect_writes_once_when_github_is_fresh_or_unknown(tmp_path, monkeypatch):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    p = folder(root / "app")
    session(paths, p, "s1", RECENT)
    session(paths, folder(root / "local"), "s1", RECENT)
    write_config(paths, [root], f'[[project]]\npath = "{p}"\ngithub = "o/app"\n')
    paths.github_cache.parent.mkdir(parents=True)
    paths.github_cache.write_text(json.dumps(
        {"o/app": {"issues": 4, "prs": 0, "labels": {}, "fetched": (NOW - timedelta(minutes=1)).isoformat(),
                   "top": [], "pr_items": []}}
    ))
    written = []
    monkeypatch.setattr(board, "write_board", lambda b, path: written.append(b))

    assert board.collect(paths, NOW, local_run) == 0
    assert len(written) == 1
    assert by_slug(written[0])["app"]["signals"]["github"]["issues"] == 4


def test_every_project_has_activity_and_weight(tmp_path):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    session(paths, folder(root / "plain"), "s1", RECENT)
    make_repo(root / "repo", RECENT)
    vault = make_vault(tmp_path / "vault")
    write_config(paths, [root], f'[[project]]\npath = "{vault}"\nvault = true\npin = true\n')
    projects = board.build_board(paths, NOW, local_run, False)["projects"]
    assert {p["slug"] for p in projects} == {"plain", "repo", "vault"}
    for p in projects:
        assert len(p["activity"]["days"]) == 7 and isinstance(p["weight"], (int, float))
    assert "changes_week" in by_slug({"projects": projects})["vault"]["activity"]
    assert "changes_week" not in by_slug({"projects": projects})["repo"]["activity"]


def test_vault_weight_uses_changed_files(tmp_path):
    paths = make_paths(tmp_path)
    vault = make_vault(tmp_path / "vault")
    old = (NOW - timedelta(days=30)).timestamp()
    for f in vault.rglob("*"):
        os.utime(f, (old, old))
    for name in ("a.md", "b.md", "c.md", "d.md"):
        (vault / name).write_text("x")
        os.utime(vault / name, (RECENT.timestamp(), RECENT.timestamp()))
    write_config(paths, [], f'[[project]]\npath = "{vault}"\nvault = true\npin = true\n')
    entry = by_slug(board.build_board(paths, NOW, local_run, False))["vault"]
    assert entry["activity"] == {"sessions_week": 0, "commits_week": 0, "changes_week": 4,
                                 "days": [0, 0, 0, 0, 0, 0, 4]}
    assert entry["weight"] == 1.5  # 4 changes / 4, pinned


def test_projects_ordered_by_weight_then_last_activity_then_slug(tmp_path):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    busy = folder(root / "busy")
    for i in range(3):
        session(paths, busy, f"s{i}", RECENT)
    session(paths, folder(root / "noted"), "s1", RECENT - timedelta(hours=3))
    status_file(paths, "noted")
    session(paths, folder(root / "newer"), "s1", RECENT)
    session(paths, folder(root / "older"), "s1", RECENT - timedelta(hours=1))
    idle = folder(root / "idle")  # pinned, never touched: weight 0, no last activity
    write_config(paths, [root], f'limit = 5\n[[project]]\npath = "{idle}"\npin = true\n')
    b = board.build_board(paths, NOW, local_run, False)
    assert [(p["slug"], p["weight"]) for p in b["projects"]] == [
        ("busy", 3), ("noted", 2), ("newer", 1), ("older", 1), ("idle", 0),
    ]


def test_equal_weight_and_activity_ordered_by_slug_and_null_activity_last(tmp_path):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    never = folder(root / "a-never")
    stale = folder(root / "z-stale")
    session(paths, stale, "s1", NOW - timedelta(days=30))
    for name in ("m-two", "b-one"):
        session(paths, folder(root / name), "s1", RECENT)
    write_config(paths, [root], f'limit = 5\n[[project]]\npath = "{never}"\npin = true\n'
                 f'[[project]]\npath = "{stale}"\npin = true\n')
    b = board.build_board(paths, NOW, local_run, False)
    assert [p["slug"] for p in b["projects"]] == ["b-one", "m-two", "z-stale", "a-never"]


def test_failing_activity_keeps_project_with_zero_activity(tmp_path, monkeypatch, capsys):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    for name in ("one", "two"):
        session(paths, folder(root / name), "s1", RECENT)
    status_file(paths, "one")
    write_config(paths, [root])
    real = board.read_activity

    def flaky(paths, project, now, run):
        if project.slug == "one":
            raise RuntimeError("boom")
        return real(paths, project, now, run)

    monkeypatch.setattr(board, "read_activity", flaky)
    projects = by_slug(board.build_board(paths, NOW, local_run, False))
    assert set(projects) == {"one", "two"}
    assert projects["one"]["activity"] == {"sessions_week": 0, "commits_week": 0, "days": [0] * 7}
    assert projects["one"]["weight"] == 1  # still counts its status
    assert kinds(projects["one"]) == ["sessions", "status"]
    assert projects["two"]["activity"]["sessions_week"] == 1
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1 and "one" in err[0] and "activity" in err[0]


def test_color_comes_from_config_and_defaults_to_empty(tmp_path):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    a = folder(root / "alpha")
    b = folder(root / "beta")
    session(paths, a, "s1", RECENT)
    session(paths, b, "s2", RECENT)
    write_config(paths, [root], f'[[project]]\npath = "{a}"\ncolor = "orange"\n')
    projects = by_slug(board.build_board(paths, NOW, local_run, False))
    assert projects["alpha"]["color"] == "orange"
    assert projects["beta"]["color"] == ""


def test_window_days_comes_from_config(tmp_path):
    paths = make_paths(tmp_path)
    write_config(paths, [], "window_days = 30\n")
    assert board.build_board(paths, NOW, local_run, False)["window_days"] == 30
    write_config(paths, [], "window_days = 0\n")
    assert board.build_board(paths, NOW, local_run, False)["window_days"] == 1


def test_write_board_survives_undecodable_names(tmp_path):
    target = tmp_path / "state" / "board.json"
    board.write_board({"projects": [{"path": "bad\udcffname.md"}]}, target)
    assert json.loads(target.read_text())["projects"][0]["path"] == "bad\udcffname.md"
    assert target.read_bytes().isascii()
    assert [p.name for p in target.parent.iterdir()] == ["board.json"]


def test_non_utf8_file_name_in_a_vault_still_writes_the_board(tmp_path, capsys):
    paths = make_paths(tmp_path)
    vault = make_vault(tmp_path / "vault")
    with open(os.fsencode(vault) + b"/bad\xffname.md", "w") as f:
        f.write("x")
    write_config(paths, [], f'[[project]]\npath = "{vault}"\nvault = true\npin = true\n')

    assert board.run_cli([], paths, NOW, local_run) == 0

    entry = by_slug(json.loads(paths.board.read_text()))["vault"]
    files = next(b for b in entry["blocks"] if b["kind"] == "files")
    assert "bad\udcffname.md" in [i["path"] for i in files["items"]]
    assert capsys.readouterr().err == ""


def test_github_failing_in_second_pass_keeps_cached_counts_marked_old(tmp_path, monkeypatch):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    p = folder(root / "app")
    session(paths, p, "s1", RECENT, title="Work")
    status_file(paths, "app")
    write_config(paths, [root], f'[[project]]\npath = "{p}"\ngithub = "o/app"\nlabels = ["P0"]\n')
    paths.github_cache.parent.mkdir(parents=True)
    paths.github_cache.write_text(json.dumps({"o/app": {
        "issues": 4, "prs": 2, "labels": {"P0": 1}, "fetched": (NOW - timedelta(hours=2)).isoformat(),
    }}))
    gh_calls = []

    def failing_gh(argv, cwd, timeout):
        if argv[0] == "gh":
            gh_calls.append(argv)
            return -1, ""
        return real_run(argv, cwd, timeout)

    written = []
    real_write = board.write_board
    monkeypatch.setattr(board, "write_board", lambda b, path: (written.append(b), real_write(b, path)))

    assert board.collect(paths, NOW, failing_gh) == 0

    assert len(written) == 2 and gh_calls
    first, second = by_slug(written[0])["app"], by_slug(written[1])["app"]
    assert second["signals"]["github"] == {
        "issues": 4, "prs": 2, "labels": {"P0": 1},
        "fetched": (NOW - timedelta(hours=2)).isoformat(), "old": True,
    }
    assert first["signals"]["github"]["old"] is True
    for key in ("blocks", "activity", "weight", "name", "path", "color", "pinned"):
        assert second[key] == first[key]
    assert kinds(second) == ["sessions", "status"]
    assert json.loads(paths.github_cache.read_text())["o/app"]["issues"] == 4


def test_config_problems_are_reported_once_per_collect(tmp_path, capsys):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    p = folder(root / "app")
    session(paths, p, "s1", RECENT)
    write_config(paths, [root], f'bogus = 1\n[[project]]\npath = "{p}"\ngithub = "o/app"\n')

    assert board.collect(paths, NOW, gh_run) == 0  # GitHub is missing: two passes

    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1 and "bogus" in err[0]


def test_runner_kills_the_whole_process_group_on_timeout(tmp_path):
    pidfile = tmp_path / "pid"
    script = f"sleep 30 & echo $! > {pidfile}; wait"
    assert real_run(["sh", "-c", script], tmp_path, 0.5) == (-1, "")
    pid = int(pidfile.read_text())
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline and process_alive(pid):
        time.sleep(0.05)
    assert not process_alive(pid)


def process_alive(pid: int) -> bool:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return False
    return stat.rsplit(")", 1)[1].split()[0] != "Z"


SLOW_WRITE = """
import sys, time
sys.path.insert(0, sys.argv[1])
from glance import atomic, board

class SlowJson:
    @staticmethod
    def dump(obj, f, **kw):
        f.write("{")
        f.flush()
        print("writing", flush=True)
        time.sleep(30)

atomic.json = SlowJson
sys.exit(board.main(["collect"]))
"""


def test_sigterm_during_a_write_leaves_no_temp_file(tmp_path):
    home = tmp_path / "home"
    (home / ".config" / "glance").mkdir(parents=True)
    (home / ".config" / "glance" / "config.toml").write_text("roots = []\n")
    driver = tmp_path / "driver.py"
    driver.write_text(SLOW_WRITE)
    repo = Path(board.__file__).resolve().parent.parent
    env = {**os.environ, "HOME": str(home)}
    proc = subprocess.Popen([sys.executable, str(driver), str(repo)], env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert proc.stdout.readline().strip() == "writing"
        state = home / ".local" / "state" / "glance"
        assert list(state.glob("*.tmp")), "the temp file should exist mid-write"
        proc.send_signal(signal.SIGTERM)
        assert proc.wait(timeout=2) == 143
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    assert list(state.iterdir()) == []


GOLDEN = Path(__file__).parent / "fixtures" / "board.golden.json"
PLACEHOLDER = "/glance-fixture"


@pytest.fixture
def utc(monkeypatch):
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def golden_board(tmp_path: Path) -> str:
    """A board from made-up projects only, at a fixed time, paths under PLACEHOLDER."""
    now = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
    recent = now - timedelta(hours=2)
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")

    app = make_repo(root / "app", now - timedelta(hours=1))
    (app / "f.txt").write_text("changed")  # dirty
    s = session(paths, app, "s1", recent, title="Add the login form")
    with s.open("a") as f:
        f.write(json.dumps({"type": "pr-link", "prUrl": "https://github.com/o/app/pull/12"}) + "\n")
    os.utime(s, (recent.timestamp(), recent.timestamp()))
    session(paths, app, "s2", now - timedelta(days=2), title="Set up the repository")
    paths.status_dir.mkdir(parents=True)
    (paths.status_dir / "app.md").write_text(
        f"---\nupdated: {(now - timedelta(hours=3)).isoformat()}\n---\n## Status\nForm works.\n"
        "## Open questions\n- Which provider?\n## Next steps\n- Write tests\n"
    )
    paths.github_cache.parent.mkdir(parents=True)
    paths.github_cache.write_text(json.dumps({"o/app": {
        "issues": 5, "prs": 1, "labels": {"P0": 2}, "fetched": (now - timedelta(minutes=2)).isoformat(),
        "pr_items": [],
        "top": [
            {"number": 41, "title": "Login form loses focus on error", "comments": 3,
             "updated": "2026-12-13T08:00:00Z", "url": "https://github.com/o/app/issues/41"},
            {"number": 7, "title": "Add a dark logo", "comments": 0,
             "updated": "2026-12-11T12:00:00Z", "url": "https://github.com/o/app/issues/7"},
        ],
    }}))

    tool = folder(root / "tool")
    session(paths, tool, "s1", now - timedelta(days=1), title="Sketch the parser")

    vault = make_vault(tmp_path / "vault")
    for i, f in enumerate(sorted(vault.rglob("*"))):
        if f.is_file():
            stamp = (now - timedelta(hours=5 + i)).timestamp()
            os.utime(f, (stamp, stamp))

    write_config(paths, [root], (
        f'[[project]]\npath = "{app}"\ngithub = "o/app"\nlabels = ["P0"]\ncolor = "blue"\n'
        f'[[project]]\npath = "{vault}"\nname = "Wiki"\nvault = true\npin = true\ncolor = "green"\n'
    ))
    b = board.build_board(paths, now, local_run, fetch_github=False)
    text = json.dumps(b, indent=2, ensure_ascii=True) + "\n"
    for prefix in {str(tmp_path.resolve()), str(tmp_path)}:
        text = text.replace(prefix, PLACEHOLDER)
    return text


def test_golden_board_is_up_to_date(tmp_path, utc):
    """tests/fixtures/board.golden.json feeds plugin-tests/board.test.mjs.

    Regenerate with GLANCE_UPDATE_GOLDEN=1 python3 -m pytest tests/test_board.py.
    """
    text = golden_board(tmp_path)
    b = json.loads(text)
    assert {p["slug"] for p in b["projects"]} == {"app", "tool", "vault"}
    assert {blk["kind"] for p in b["projects"] for blk in p["blocks"]} == {
        "sessions", "status", "log", "files", "issues",
    }
    assert set(by_slug(b)["app"]["signals"]) == {"git", "github"}
    assert kinds(by_slug(b)["app"]) == ["sessions", "status", "issues"]
    if os.environ.get("GLANCE_UPDATE_GOLDEN") == "1":
        GOLDEN.parent.mkdir(exist_ok=True)
        GOLDEN.write_text(text)
    assert GOLDEN.read_text() == text


# ---- commands the overlay asks for (nothing runnable is in the data files) ----


class Exec:
    def __init__(self):
        self.calls = []

    def __call__(self, argv, cwd):
        self.calls.append((argv, cwd))
        return 0


def test_data_files_hold_no_commands(tmp_path):
    paths = make_paths(tmp_path)
    vault = make_vault(tmp_path / "vault")
    write_config(paths, [], f'[[project]]\npath = "{vault}"\nvault = true\npin = true\nopen = ["runme"]\n')
    assert board.run_cli([], paths, NOW, local_run) == 0
    written = paths.board.read_text() + (paths.detail_dir / "vault.json").read_text()
    assert "runme" not in written and "xdg-open" not in written


def test_open_runs_the_configured_command_in_the_project(tmp_path):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    a, b = folder(root / "app"), folder(root / "plain")
    write_config(paths, [root], f'[[project]]\npath = "{a}"\nopen = ["code", "{{path}}/src"]\n')
    ex = Exec()
    assert board.run_cli(["open", "app"], paths, NOW, local_run, ex) == 0
    assert board.run_cli(["open", "plain"], paths, NOW, local_run, ex) == 0
    assert ex.calls == [(["code", f"{a.resolve()}/src"], a.resolve()),
                        (["xdg-terminal-exec", f"--dir={b.resolve()}"], b.resolve())]
    assert not paths.board.exists()  # opening does not collect


def test_open_unknown_project_runs_nothing(tmp_path, capsys):
    paths = make_paths(tmp_path)
    write_config(paths, [])
    ex = Exec()
    assert board.run_cli(["open", "nope"], paths, NOW, local_run, ex) == 1
    assert ex.calls == [] and "nope" in capsys.readouterr().err


def test_open_note_encodes_vault_and_file(tmp_path):
    paths = make_paths(tmp_path)
    vault = make_vault(tmp_path / "my vault")
    (vault / "a &b.md").write_text("x")
    write_config(paths, [], f'[[project]]\npath = "{vault}"\nvault = true\n')
    ex = Exec()
    assert board.run_cli(["open-note", "my-vault", "a &b.md"], paths, NOW, local_run, ex) == 0
    assert ex.calls[0][0] == ["xdg-open", "obsidian://open?vault=my%20vault&file=a%20%26b.md"]


@pytest.mark.parametrize("name", ["../out.md", "/etc/x.md", "page.txt", "gone.md", "link.md", ""])
def test_open_note_refuses_files_outside_the_vault(tmp_path, name):
    paths = make_paths(tmp_path)
    vault = make_vault(tmp_path / "vault")
    (tmp_path / "out.md").write_text("x")
    (vault / "link.md").symlink_to(tmp_path / "out.md")
    write_config(paths, [], f'[[project]]\npath = "{vault}"\nvault = true\n')
    ex = Exec()
    assert board.run_cli(["open-note", "vault", name], paths, NOW, local_run, ex) == 1
    assert ex.calls == []


# ---- hidden projects, warnings, bad slugs ----


def test_hidden_projects_are_counted_and_listed(tmp_path, capsys):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    for name in ("a", "b"):
        session(paths, folder(root / name), "s1", RECENT)
    write_config(paths, [root])
    assert board.run_cli(["hide", "a"], paths, NOW, local_run) == 0
    assert json.loads(paths.board.read_text())["hidden"] == 1
    capsys.readouterr()
    assert board.run_cli(["hidden"], paths, NOW, local_run) == 0
    assert capsys.readouterr().out == "a\n"


def test_unknown_slug_warns_on_stderr_and_on_the_board(tmp_path, capsys):
    paths = make_paths(tmp_path)
    write_config(paths, [])
    assert board.run_cli(["hide", "nope"], paths, NOW, local_run) == 0
    assert "nope" in capsys.readouterr().err
    assert any("nope" in w for w in json.loads(paths.board.read_text())["warnings"])


@pytest.mark.parametrize("slug", ["", "../x", "A", "-a", "a b", "a\n"])
def test_malformed_slug_is_refused(tmp_path, capsys, slug):
    paths = make_paths(tmp_path)
    for command in ("pin", "hide", "open"):
        assert board.run_cli([command, slug], paths, NOW, local_run) == 2
    assert not paths.overrides.exists() and not paths.board.exists()


def test_config_and_source_problems_reach_the_board(tmp_path, monkeypatch):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    session(paths, folder(root / "app"), "s1", RECENT)
    write_config(paths, [root], "bogus = 1\n")
    monkeypatch.setattr(board, "read_sessions", lambda *a: 1 / 0)
    warnings = board.build_board(paths, NOW, local_run, False)["warnings"]
    assert len(warnings) == 2 and "bogus" in warnings[0] and "sessions" in warnings[1]


def test_direction_characters_do_not_reach_the_board(tmp_path):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    p = folder(root / "app\u202egnp")
    session(paths, p, "s1", RECENT, title="Fix\u202e it\u200b")
    paths.status_dir.mkdir(parents=True)
    (paths.status_dir / "app-gnp.md").write_text("## Status\nok\u2066 now\n## Next steps\n- do\u202e it\n")
    write_config(paths, [root])
    text = json.dumps(board.build_board(paths, NOW, local_run, False), ensure_ascii=False)
    assert "Fix it" in text and "ok now" in text and "do it" in text
    assert not any(c in text for c in "\u202e\u200b\u2066")


def test_crash_is_one_line_on_stderr(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(board, "run_cli", lambda *a: 1 / 0)
    assert board.main([]) == 1
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1 and "ZeroDivisionError" in err[0]
