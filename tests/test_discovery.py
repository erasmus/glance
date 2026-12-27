import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from glance.config import Config, ProjectConfig
from glance.discovery import Project, discover, encode_claude_dir
from glance.paths import Paths
from glance.runner import run

TZ = timezone(timedelta(hours=1))
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=TZ)


@pytest.fixture(autouse=True)
def isolated_git(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", "/dev/null")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))


def git(cwd: Path, *args: str, when: datetime | None = None) -> None:
    env = dict(os.environ)
    if when is not None:
        env["GIT_COMMITTER_DATE"] = env["GIT_AUTHOR_DATE"] = when.isoformat()
    subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True)


def make_repo(path: Path, when: datetime | None = None) -> Path:
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    if when is not None:
        commit(path, when)
    return path


def commit(path: Path, when: datetime) -> None:
    (path / "f.txt").write_text(when.isoformat())
    git(path, "add", "f.txt")
    git(
        path,
        "-c", "user.name=t", "-c", "user.email=t@example.invalid",
        "commit", "-q", "-m", "c",
        when=when,
    )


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


def session(paths: Paths, project_path: Path, name: str, when: datetime) -> Path:
    folder = paths.claude_dir / encode_claude_dir(project_path.resolve())
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / f"{name}.jsonl"
    f.write_text('{"type":"ai-title","aiTitle":"t","sessionId":"s"}\n')
    os.utime(f, (when.timestamp(), when.timestamp()))
    return f


def cfg(roots, projects=(), limit=5, window_days=14) -> Config:
    return Config(limit=limit, window_days=window_days, roots=list(roots), projects=list(projects))


def names(projects: list[Project]) -> list[str]:
    return [p.name for p in projects]


def test_encode_claude_dir():
    assert (
        encode_claude_dir(Path("/home/u/Games/ember/.claude/worktrees/x"))
        == "-home-u-Games-ember--claude-worktrees-x"
    )


def test_children_of_roots_are_candidates(tmp_path):
    paths = make_paths(tmp_path)
    root = tmp_path / "code"
    make_repo(root / "alpha", NOW - timedelta(days=1))
    make_repo(root / "beta", NOW - timedelta(days=2))
    nested = make_repo(root / "Lab" / "gamma", NOW - timedelta(days=3))
    (root / "notes.txt").write_text("not a folder")
    session(paths, root / "Lab", "s", NOW)  # active, but a root itself: not a candidate
    got = discover(cfg([root, root / "Lab"]), paths, NOW, run)
    assert names(got) == ["alpha", "beta", "gamma"]
    gamma = got[2]
    assert gamma.slug == "gamma"
    assert gamma.path == nested.resolve()
    assert gamma.paths == [nested.resolve()]
    assert gamma.cfg == ProjectConfig(path=nested.resolve())
    assert gamma.last_commit == NOW - timedelta(days=3)
    assert gamma.last_session is None


def test_home_and_hidden_folders_excluded(tmp_path):
    paths = make_paths(tmp_path)
    home = Path(os.environ["HOME"])
    root = tmp_path / "code"
    make_repo(root / ".hidden", NOW)
    make_repo(root / "shown", NOW)
    session(paths, home, "h", NOW)
    got = discover(
        cfg([root, home.parent], [ProjectConfig(path=home), ProjectConfig(path=root / ".hidden")]),
        paths,
        NOW,
        run,
    )
    # home.parent is tmp_path: its children (code, state, claude...) have no activity
    assert names(got) == ["shown"]


def test_worktree_folds_into_main_project(tmp_path):
    paths = make_paths(tmp_path)
    root = tmp_path / "code"
    main = make_repo(root / "main", NOW - timedelta(days=1))
    git(main, "worktree", "add", "-q", "../copy")
    copy = root / "copy"
    session(paths, copy, "w", NOW - timedelta(hours=1))
    got = discover(cfg([root]), paths, NOW, run)
    assert len(got) == 1
    p = got[0]
    assert p.name == "main"
    assert p.path == main.resolve()
    assert p.paths == [main.resolve(), copy.resolve()]
    assert p.last_session == NOW - timedelta(hours=1)


def test_activity_is_later_of_commit_and_session(tmp_path):
    paths = make_paths(tmp_path)
    root = tmp_path / "code"
    a = make_repo(root / "a", NOW - timedelta(days=3))
    session(paths, a, "s", NOW - timedelta(days=1))
    b = make_repo(root / "b", NOW - timedelta(hours=2))
    session(paths, b, "s", NOW - timedelta(days=5))
    got = {p.name: p for p in discover(cfg([root]), paths, NOW, run)}
    assert got["a"].last_activity == NOW - timedelta(days=1)
    assert got["b"].last_activity == NOW - timedelta(hours=2)
    assert got["a"].last_activity.utcoffset() is not None
    p = Project("x", "x", a, [a], ProjectConfig(path=a), None, None)
    assert p.last_activity is None


def test_window_drops_old_projects_but_keeps_pinned(tmp_path):
    paths = make_paths(tmp_path)
    root = tmp_path / "code"
    make_repo(root / "fresh", NOW - timedelta(days=2))
    make_repo(root / "old", NOW - timedelta(days=30))
    pinned = make_repo(root / "pinned", NOW - timedelta(days=90))
    make_repo(root / "empty")
    got = discover(cfg([root], [ProjectConfig(path=pinned, pin=True)]), paths, NOW, run)
    assert names(got) == ["pinned", "fresh"]
    # window below 1 is treated as 1
    got = discover(cfg([root], window_days=0), paths, NOW, run)
    assert names(got) == []
    make_repo(root / "today", NOW - timedelta(hours=3))
    assert names(discover(cfg([root], window_days=-5), paths, NOW, run)) == ["today"]


def test_hidden_project_never_returned(tmp_path):
    paths = make_paths(tmp_path)
    root = tmp_path / "code"
    hidden = make_repo(root / "hidden", NOW)
    make_repo(root / "by-override", NOW)
    make_repo(root / "kept", NOW)
    paths.overrides.parent.mkdir(parents=True)
    paths.overrides.write_text('{"by-override": {"hide": true}}')
    got = discover(
        cfg([root], [ProjectConfig(path=hidden, hide=True, pin=True)]), paths, NOW, run
    )
    assert names(got) == ["kept"]


def test_order_and_limit(tmp_path):
    paths = make_paths(tmp_path)
    root = tmp_path / "code"
    for i in range(7):
        make_repo(root / f"p{i}", NOW - timedelta(hours=i + 1))
    paths.overrides.parent.mkdir(parents=True)
    paths.overrides.write_text('{"p6": {"pin": true}}')
    got = discover(
        cfg([root], [ProjectConfig(path=root / "p5", pin=True, name="Five")], limit=5),
        paths,
        NOW,
        run,
    )
    assert names(got) == ["Five", "p6", "p0", "p1", "p2"]
    assert got[0].cfg.pin and got[1].cfg.pin


def test_folder_without_git_uses_sessions_only(tmp_path):
    paths = make_paths(tmp_path)
    root = tmp_path / "Games"
    pogo = root / "pogo"
    pogo.mkdir(parents=True)
    session(paths, pogo, "s", NOW - timedelta(days=2))
    got = discover(cfg([root]), paths, NOW, run)
    assert len(got) == 1
    p = got[0]
    assert (p.slug, p.name, p.path, p.paths) == ("pogo", "pogo", pogo.resolve(), [pogo.resolve()])
    assert p.last_commit is None
    assert p.last_session == NOW - timedelta(days=2)
    assert p.last_activity == NOW - timedelta(days=2)


def test_missing_project_path_skipped_and_slugs_disambiguated(tmp_path):
    paths = make_paths(tmp_path)
    make_repo(tmp_path / "code" / "site", NOW - timedelta(hours=1))
    other = make_repo(tmp_path / "Games" / "site", NOW - timedelta(hours=2))
    got = discover(
        cfg(
            [tmp_path / "code", tmp_path / "Games"],
            [ProjectConfig(path=tmp_path / "missing", pin=True)],
        ),
        paths,
        NOW,
        run,
    )
    assert [p.slug for p in got] == ["site", "games-site"]
    assert got[1].path == other.resolve()


def test_broken_repo_does_not_raise(tmp_path):
    paths = make_paths(tmp_path)
    root = tmp_path / "code"
    broken = root / "broken"
    (broken / ".git").mkdir(parents=True)
    (broken / ".git" / "HEAD").write_text("garbage")
    session(paths, broken, "s", NOW)
    locked = root / "locked"
    locked.mkdir()
    locked.chmod(0)
    try:
        got = discover(cfg([root, tmp_path / "nope"]), paths, NOW, run)
    finally:
        locked.chmod(0o755)
    assert names(got) == ["broken"]
    assert got[0].last_commit is None


def test_run_returns_minus_one_on_missing_binary_and_timeout(tmp_path):
    assert run(["glance-no-such-binary-xyz"], tmp_path, 5) == (-1, "")
    assert run(["sleep", "5"], tmp_path, 0.1) == (-1, "")
    assert run(["echo", "hi"], tmp_path, 5) == (0, "hi\n")


def foreign_commit(repo: Path, ref: str, when: datetime) -> None:
    """A commit reachable only from `ref`, like someone else's fetched or stashed work."""
    env = dict(os.environ)
    env["GIT_COMMITTER_DATE"] = env["GIT_AUTHOR_DATE"] = when.isoformat()
    env.update(GIT_AUTHOR_NAME="o", GIT_AUTHOR_EMAIL="o@example.invalid",
               GIT_COMMITTER_NAME="o", GIT_COMMITTER_EMAIL="o@example.invalid")
    sha = subprocess.run(
        ["git", "commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "theirs"],
        cwd=repo, env=env, check=True, capture_output=True, text=True,
    ).stdout.strip()
    git(repo, "update-ref", ref, sha)


def test_remote_and_stash_refs_do_not_count_as_activity(tmp_path):
    paths = make_paths(tmp_path)
    root = tmp_path / "code"
    repo = make_repo(root / "app", NOW - timedelta(days=30))
    foreign_commit(repo, "refs/remotes/origin/main", NOW - timedelta(hours=1))
    foreign_commit(repo, "refs/stash", NOW - timedelta(hours=2))
    assert discover(cfg([root]), paths, NOW, run) == []
    pinned = discover(cfg([root], [ProjectConfig(path=repo, pin=True)]), paths, NOW, run)
    assert pinned[0].last_commit == NOW - timedelta(days=30)


def test_failing_git_identity_skips_only_that_candidate(tmp_path):
    paths = make_paths(tmp_path)
    root = tmp_path / "code"
    bad = make_repo(root / "bad", NOW - timedelta(hours=1))
    make_repo(root / "good", NOW - timedelta(hours=2))

    def flaky(argv, cwd, timeout):
        if Path(cwd).resolve() == bad.resolve() and "--show-toplevel" in argv:
            raise RuntimeError("boom")
        return run(argv, cwd, timeout)

    assert names(discover(cfg([root]), paths, NOW, flaky)) == ["good"]
