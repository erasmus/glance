import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from glance.config import ProjectConfig
from glance.discovery import Project, encode_claude_dir
from glance.paths import Paths
from glance.sources.sessions import read_sessions

TZ = timezone(timedelta(hours=1))
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=TZ)


def paths(claude: Path) -> Paths:
    x = claude.parent / "unused"
    return Paths(x, x, x, x, x, claude)


def project(*paths: Path) -> Project:
    return Project("p", "p", paths[0], list(paths), ProjectConfig(path=paths[0]), None, None)


def write_session(claude: Path, project_path: Path, name: str, records, when: datetime) -> Path:
    folder = claude / encode_claude_dir(project_path)
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / f"{name}.jsonl"
    lines = [r if isinstance(r, str) else json.dumps(r) for r in records]
    f.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.utime(f, (when.timestamp(), when.timestamp()))
    return f


def title(t: str) -> dict:
    return {"type": "ai-title", "aiTitle": t, "sessionId": "s"}


def pr(url: str, n: int = 12) -> dict:
    return {
        "type": "pr-link", "prNumber": n, "prRepository": "o/n",
        "prUrl": url, "sessionId": "s", "timestamp": "2026-12-13T10:00:00Z",
    }


def local_iso(when: datetime) -> str:
    return datetime.fromtimestamp(when.timestamp()).astimezone().isoformat()


def test_sessions_title_time_and_pr(tmp_path):
    claude, proj = tmp_path / "claude", tmp_path / "proj"
    t1 = NOW - timedelta(hours=1)
    t2 = NOW - timedelta(hours=5)
    write_session(claude, proj, "a", [
        {"type": "user", "message": "hi"},
        title("First title"),
        pr("https://github.com/o/n/pull/11", 11),
        title("  Final title  "),
        pr("https://github.com/o/n/pull/12"),
    ], t1)
    write_session(claude, proj, "b", [title("x" * 200)], t2)
    for i in range(6):
        write_session(claude, proj, f"old{i}", [title(f"old {i}")], NOW - timedelta(days=i + 1))
    nested = claude / encode_claude_dir(proj) / "a" / "subagents"
    nested.mkdir(parents=True)
    (nested / "agent-1.jsonl").write_text(json.dumps(title("subagent")) + "\n")
    r = read_sessions(paths(claude), project(proj))
    assert r["kind"] == "sessions"
    assert len(r["items"]) == 5
    assert r["items"][0] == {
        "title": "Final title",
        "last_active": local_iso(t1),
        "pr_url": "https://github.com/o/n/pull/12",
    }
    assert r["items"][1] == {"title": "x" * 120, "last_active": local_iso(t2), "pr_url": None}
    assert [i["title"] for i in r["items"][2:]] == ["old 0", "old 1", "old 2"]
    assert datetime.fromisoformat(r["items"][0]["last_active"]).utcoffset() is not None
    assert read_sessions(paths(claude), project(proj), limit=1)["items"][0]["title"] == "Final title"


def test_sessions_reads_worktree_folders(tmp_path):
    claude = tmp_path / "claude"
    main, wt = tmp_path / "main", tmp_path / "main" / ".claude" / "worktrees" / "x"
    write_session(claude, main, "a", [title("main work")], NOW - timedelta(hours=3))
    write_session(claude, wt, "b", [title("worktree work")], NOW - timedelta(hours=1))
    r = read_sessions(paths(claude), project(main, wt))
    assert [i["title"] for i in r["items"]] == ["worktree work", "main work"]


def test_sessions_skips_untitled_and_corrupt_lines(tmp_path):
    claude, proj = tmp_path / "claude", tmp_path / "proj"
    write_session(claude, proj, "untitled", [{"type": "user"}, pr("https://github.com/o/n/pull/1")],
                  NOW - timedelta(hours=1))
    write_session(claude, proj, "corrupt", [
        '{"type":"ai-title","aiTitle": broken',
        title("Survives"),
        '{"type":"pr-link" not json',
        "[1, \"ai-title\"]",
        '{"type":"ai-title","aiTitle":42}',
    ], NOW - timedelta(hours=2))
    write_session(claude, proj, "binary", [], NOW - timedelta(hours=3))
    (claude / encode_claude_dir(proj) / "binary.jsonl").write_bytes(b"\xff\xfe\x00 \"ai-title\"\n")
    r = read_sessions(paths(claude), project(proj))
    assert [i["title"] for i in r["items"]] == ["Survives"]
    assert r["items"][0]["pr_url"] is None


def test_sessions_none_when_nothing(tmp_path):
    claude, proj = tmp_path / "claude", tmp_path / "proj"
    assert read_sessions(paths(claude), project(proj)) is None
    write_session(claude, proj, "u", [{"type": "user"}], NOW)
    assert read_sessions(paths(claude), project(proj)) is None


def test_sessions_never_returns_prompt_text(tmp_path):
    claude, proj = tmp_path / "claude", tmp_path / "proj"
    write_session(claude, proj, "a", [
        {"type": "last-prompt", "lastPrompt": "SECRET"},
        {"type": "user", "message": {"content": "SECRET ai-title pr-link"}},
        {"type": "ai-title", "aiTitle": "Title", "sessionId": "s", "extra": "SECRET"},
        {"type": "pr-link", "prUrl": "https://github.com/o/n/pull/1", "prRepository": "SECRET"},
        {"type": "summary", "summary": "SECRET \"ai-title\""},
    ], NOW)
    r = read_sessions(paths(claude), project(proj))
    assert "SECRET" not in json.dumps(r)
    assert r == {
        "kind": "sessions",
        "items": [{"title": "Title", "last_active": local_iso(NOW),
                   "pr_url": "https://github.com/o/n/pull/1"}],
    }


def test_sessions_rejects_non_github_pr_url(tmp_path):
    claude, proj = tmp_path / "claude", tmp_path / "proj"
    write_session(claude, proj, "a", [title("A"), pr("https://evil.example/o/n/pull/1")], NOW)
    write_session(claude, proj, "b", [title("B"), pr("javascript:alert(1)")], NOW - timedelta(hours=1))
    write_session(claude, proj, "c", [title("C"), {"type": "pr-link", "prUrl": 5}], NOW - timedelta(hours=2))
    write_session(claude, proj, "d", [title("D"), pr("http://github.com/o/n/pull/1")], NOW - timedelta(hours=3))
    r = read_sessions(paths(claude), project(proj))
    assert [i["pr_url"] for i in r["items"]] == [None, None, None, None]


def test_session_title_markup_passed_through(tmp_path):
    claude, proj = tmp_path / "claude", tmp_path / "proj"
    t = '<script>alert("x")</script> & <b>bold</b>'
    write_session(claude, proj, "a", [title(t)], NOW)
    assert read_sessions(paths(claude), project(proj))["items"][0]["title"] == t


def test_oversized_lines_are_skipped_but_later_records_are_read(tmp_path):
    claude, proj = tmp_path / "claude", tmp_path / "proj"
    huge = {"type": "ai-title", "aiTitle": "quoted", "x": "y" * 300_000}
    write_session(claude, proj, "a", [title("Real"), huge], NOW)
    write_session(claude, proj, "b", [huge, title("After")], NOW - timedelta(hours=1))
    items = read_sessions(paths(claude), project(proj))["items"]
    assert [i["title"] for i in items] == ["Real", "After"]
