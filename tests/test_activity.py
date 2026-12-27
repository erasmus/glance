import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from glance.activity import read_activity, weight
from glance.config import ProjectConfig
from glance.discovery import Project, encode_claude_dir
from glance.paths import Paths


def paths(claude: Path) -> Paths:
    x = claude.parent / "unused"
    return Paths(x, x, x, x, x, claude)
from glance.runner import run as real_run

TZ = timezone(timedelta(hours=1))
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=TZ)
TODAY = datetime(2026, 12, 13, 0, 0, tzinfo=TZ)  # local midnight starting today
WINDOW_START = TODAY - timedelta(days=6)  # 2026-12-07T00:00:00+01:00


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", "/dev/null")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))


def project(*paths: Path, last_commit: datetime | None = None, **cfg) -> Project:
    return Project("p", "p", paths[0], list(paths), ProjectConfig(path=paths[0], **cfg),
                   last_commit, None)


def session(claude: Path, project_path: Path, name: str, when: datetime) -> Path:
    folder = claude / encode_claude_dir(project_path)
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / f"{name}.jsonl"
    f.write_text('{"type":"user","message":"secret"}\n')
    os.utime(f, (when.timestamp(), when.timestamp()))
    return f


def touch(path: Path, when: datetime) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x")
    os.utime(path, (when.timestamp(), when.timestamp()))
    return path


def git(cwd: Path, *args: str, when: datetime | None = None) -> None:
    env = dict(os.environ)
    if when is not None:
        env["GIT_COMMITTER_DATE"] = env["GIT_AUTHOR_DATE"] = when.isoformat()
    subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True)


def commit(repo: Path, when: datetime, msg: str = "c") -> None:
    git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
        "commit", "-q", "--allow-empty", "-m", msg, when=when)


def make_repo(path: Path) -> Path:
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    return path


def no_gh(argv, cwd, timeout):
    if argv and argv[0] == "gh":
        raise AssertionError(f"gh called: {argv}")
    return real_run(argv, cwd, timeout)


def test_sessions_and_commits_counted_on_local_days_across_boundaries(tmp_path):
    claude = tmp_path / "claude"
    repo = make_repo(tmp_path / "repo")
    wt = tmp_path / "repo-wt"
    # Sessions: main checkout and a worktree folder both count.
    session(claude, repo, "today-early", TODAY + timedelta(minutes=30))        # day 6
    session(claude, wt, "today-wt", NOW - timedelta(minutes=5))                # day 6
    session(claude, repo, "yesterday-late", TODAY - timedelta(minutes=30))     # day 5
    session(claude, repo, "first-day", WINDOW_START + timedelta(minutes=10))   # day 0
    session(claude, repo, "too-old", WINDOW_START - timedelta(minutes=10))     # outside
    session(claude, repo, "far-too-old", NOW - timedelta(days=30))             # outside
    nested = claude / encode_claude_dir(repo) / "sub"
    touch(nested / "nested.jsonl", NOW)  # not top level: ignored
    touch(claude / encode_claude_dir(repo) / "notes.txt", NOW)  # not *.jsonl: ignored

    # Commits, some written in UTC to check the local-day conversion.
    utc = timezone.utc
    commit(repo, datetime(2026, 11, 30, 12, 0, tzinfo=TZ))                     # outside
    commit(repo, (WINDOW_START - timedelta(minutes=1)).astimezone(utc))       # outside
    commit(repo, (WINDOW_START + timedelta(minutes=1)).astimezone(utc))       # day 0
    commit(repo, datetime(2026, 12, 10, 9, 0, tzinfo=TZ))                     # day 3
    commit(repo, (TODAY - timedelta(minutes=1)).astimezone(utc))              # day 5
    commit(repo, (TODAY + timedelta(minutes=1)).astimezone(utc))              # day 6
    commit(repo, NOW - timedelta(hours=1))                                     # day 6

    p = project(repo, wt, last_commit=NOW - timedelta(hours=1))
    a = read_activity(paths(claude), p, NOW, no_gh)
    assert a == {
        "sessions_week": 4,
        "commits_week": 5,
        "days": [2, 0, 0, 1, 0, 2, 4],
    }


def test_commits_from_all_branches(tmp_path):
    repo = make_repo(tmp_path / "repo")
    commit(repo, NOW - timedelta(hours=3))
    git(repo, "checkout", "-q", "-b", "side")
    commit(repo, NOW - timedelta(hours=2))
    git(repo, "checkout", "-q", "main")
    a = read_activity(paths(tmp_path / "claude"), project(repo, last_commit=NOW), NOW, no_gh)
    assert a["commits_week"] == 2 and a["days"] == [0, 0, 0, 0, 0, 0, 2]


def test_git_gets_window_start_and_output_is_capped():
    calls = []
    stamp = (NOW - timedelta(hours=1)).isoformat()

    def fake(argv, cwd, timeout):
        calls.append((argv, cwd))
        return 0, "\n".join([stamp] * 6000 + ["not a date", ""]) + "\n"

    p = project(Path("/nowhere/repo"), last_commit=NOW)
    a = read_activity(paths(Path("/nowhere/claude")), p, NOW, fake)
    assert calls == [(
        ["git", "log", "--branches", "--since=2026-12-07T00:00:00+01:00", "--format=%cI"],
        Path("/nowhere/repo"),
    )]
    assert a == {"sessions_week": 0, "commits_week": 5000, "days": [0, 0, 0, 0, 0, 0, 5000]}


def test_day_boundaries_follow_the_timezone_of_now(tmp_path):
    claude, proj = tmp_path / "claude", tmp_path / "proj"
    proj.mkdir()
    when = datetime(2026, 12, 12, 23, 30, tzinfo=timezone.utc)
    session(claude, proj, "s", when)
    # 23:30 UTC on the 12th is the 13th at UTC+1 but still the 12th at UTC.
    assert read_activity(paths(claude), project(proj), NOW, no_gh)["days"] == [0, 0, 0, 0, 0, 0, 1]
    now_utc = NOW.astimezone(timezone.utc)
    assert read_activity(paths(claude), project(proj), now_utc, no_gh)["days"] == [0, 0, 0, 0, 0, 1, 0]


def test_non_repository_gives_no_commits_and_runs_no_git(tmp_path):
    outer = make_repo(tmp_path / "outer")
    commit(outer, NOW - timedelta(hours=1))
    plain = outer / "plain"  # a plain folder inside someone else's repository
    plain.mkdir()
    session(tmp_path / "claude", plain, "s", NOW - timedelta(hours=1))
    calls = []

    def spy(argv, cwd, timeout):
        calls.append(argv)
        return no_gh(argv, cwd, timeout)

    a = read_activity(paths(tmp_path / "claude"), project(plain), NOW, spy)
    assert a == {"sessions_week": 1, "commits_week": 0, "days": [0, 0, 0, 0, 0, 0, 1]}
    assert calls == []


def test_failing_git_gives_zero_commits(tmp_path):
    p = project(tmp_path / "gone", last_commit=NOW)
    a = read_activity(paths(tmp_path / "claude"), p, NOW, lambda argv, cwd, timeout: (-1, ""))
    assert a == {"sessions_week": 0, "commits_week": 0, "days": [0] * 7}


def test_vault_counts_changed_files_instead_of_commits(tmp_path):
    claude = tmp_path / "claude"
    vault = make_repo(tmp_path / "vault")  # even when the vault is a repository
    commit(vault, NOW - timedelta(hours=1))
    touch(vault / "a.md", NOW - timedelta(hours=1))                    # day 6
    touch(vault / "notes" / "b.md", TODAY - timedelta(minutes=1))      # day 5
    touch(vault / "notes" / "c.md", WINDOW_START)                      # day 0
    touch(vault / "old.md", WINDOW_START - timedelta(seconds=1))       # outside
    for skipped in ("_inbox/x.md", ".obsidian/workspace.json", "node_modules/y.js",
                    "notes/__pycache__/z.pyc"):
        touch(vault / skipped, NOW - timedelta(hours=1))
    session(claude, vault, "s", NOW - timedelta(hours=2))              # day 6

    p = project(vault, last_commit=NOW - timedelta(hours=1), vault=True)
    a = read_activity(paths(claude), p, NOW, no_gh)
    assert a == {
        "sessions_week": 1,
        "commits_week": 1,
        "changes_week": 3,
        "days": [1, 0, 0, 0, 0, 1, 2],
    }


def test_vault_file_walk_is_capped(tmp_path, monkeypatch):
    import glance.sources.files as files
    monkeypatch.setattr(files, "MAX_FILES", 3)
    vault = tmp_path / "vault"
    for i in range(5):
        touch(vault / f"{i}.md", NOW - timedelta(hours=1))
    a = read_activity(paths(tmp_path / "claude"), project(vault, vault=True), NOW, no_gh)
    assert a["changes_week"] == 3 and a["days"][6] == 3


def test_non_vault_has_no_changes_week(tmp_path):
    proj = tmp_path / "proj"
    touch(proj / "a.py", NOW - timedelta(hours=1))
    assert "changes_week" not in read_activity(paths(tmp_path / "claude"), project(proj), NOW, no_gh)


def test_session_content_is_never_opened(tmp_path, monkeypatch):
    claude, proj = tmp_path / "claude", tmp_path / "proj"
    proj.mkdir()
    f = session(claude, proj, "s", NOW - timedelta(hours=1))
    f.chmod(0)  # unreadable: only its modification time is available
    try:
        a = read_activity(paths(claude), project(proj), NOW, no_gh)
    finally:
        f.chmod(0o644)
    assert a["sessions_week"] == 1


def test_weight_formula_exact_values():
    a = {"sessions_week": 14, "commits_week": 23, "days": [0] * 7}
    assert weight(a, 3, True, True) == 40.12
    assert weight(a, 3, True, False) == 26.75
    assert weight(a, 0, False, False) == 19.75
    assert weight({"sessions_week": 0, "commits_week": 0, "days": [0] * 7}, 0, False, True) == 0


def test_weight_uses_changes_week_when_present():
    a = {"sessions_week": 2, "commits_week": 40, "changes_week": 8, "days": [0] * 7}
    assert weight(a, 0, False, False) == 4.0
    assert weight(a, 1, True, True) == 10.5


def test_commits_reachable_only_from_remote_refs_do_not_count(tmp_path):
    repo = make_repo(tmp_path / "repo")
    commit(repo, NOW - timedelta(hours=3))
    git(repo, "checkout", "-q", "-b", "theirs")
    commit(repo, NOW - timedelta(hours=2))
    git(repo, "update-ref", "refs/remotes/origin/theirs", "HEAD")
    git(repo, "checkout", "-q", "main")
    git(repo, "branch", "-q", "-D", "theirs")
    a = read_activity(paths(tmp_path / "claude"), project(repo, last_commit=NOW), NOW, no_gh)
    assert a["commits_week"] == 1 and a["days"] == [0, 0, 0, 0, 0, 0, 1]
