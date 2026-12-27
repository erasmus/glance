import json
import os
from datetime import timedelta

import pytest

from glance import board, detail
from glance.config import load_config
from glance.discovery import discover
from glance.runner import run as real_run

from test_board import (  # noqa: F401  (isolated is an autouse fixture)
    NOW, RECENT, by_slug, folder, git, isolated, local_run, make_paths, make_repo, make_vault,
    session, status_file, write_config,
)

PR_ITEMS = [
    {"number": n, "title": f"Made-up PR {n}", "updated": (NOW - timedelta(hours=n)).isoformat(),
     "url": f"https://github.com/o/app/pull/{n}"}
    for n in range(1, 4)
]


def commit(path, subject, when, branch_args=()):
    (path / "f.txt").write_text(subject)
    git(path, "add", "f.txt")
    git(path, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
        "commit", "-q", "-m", subject, when=when)


def cache(paths, top=None, pr_items=PR_ITEMS):
    entry = {"issues": 30, "prs": 3, "labels": {}, "fetched": (NOW - timedelta(minutes=1)).isoformat()}
    if top is not None:
        entry["top"] = top
    if pr_items is not None:
        entry["pr_items"] = pr_items
    paths.github_cache.parent.mkdir(parents=True, exist_ok=True)
    paths.github_cache.write_text(json.dumps({"o/app": entry}))


def top_issue(n, hours_ago, comments=0):
    return {"number": n, "title": f"Made-up issue {n}", "comments": comments,
            "updated": (NOW - timedelta(hours=hours_ago)).isoformat(),
            "url": f"https://github.com/o/app/issues/{n}"}


def build(paths, slug, run=local_run):
    cfg = load_config(paths)
    projects = discover(cfg, paths, NOW, run)
    b = board.build_board(paths, NOW, run, False, cfg)
    project = next(p for p in projects if p.slug == slug)
    return detail.build_detail(project, cfg, paths, NOW, run, by_slug(b)[slug]), b, projects, cfg


def code_project(tmp_path, extra=""):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    app = make_repo(root / "app", NOW - timedelta(days=3))
    write_config(paths, [root], f'[[project]]\npath = "{app}"\ngithub = "o/app"\n' + extra)
    return paths, app


def test_code_detail_contract_keys_and_caps(tmp_path):
    paths, app = code_project(tmp_path)
    for i in range(30):
        commit(app, f"change {i}", NOW - timedelta(hours=40 - i))
    for i in range(25):
        session(paths, app, f"s{i}", NOW - timedelta(hours=i + 1), title=f"Session {i}")
    status_file(paths, "app")
    cache(paths, top=[top_issue(n, n) for n in range(1, 21)])

    d = build(paths, "app")[0]

    assert set(d) == {"version", "generated", "slug", "kind", "name", "path", "color", "pinned",
                      "signals", "weight", "window_days", "sessions", "status", "issues", "prs",
                      "commits", "branches", "activity"}
    assert d["version"] == 1 and d["kind"] == "code" and d["slug"] == "app"
    assert d["window_days"] == 14 and d["generated"] == NOW.isoformat()
    assert len(d["sessions"]) == 20
    assert set(d["sessions"][0]) == {"title", "last_active", "pr_url"}
    assert d["sessions"][0]["title"] == "Session 0"
    assert len(d["commits"]) == 15
    assert set(d["commits"][0]) == {"subject", "when", "branch", "url"}
    assert d["commits"][0]["subject"] == "change 29" and d["commits"][0]["branch"] == "main"
    json.dumps(d)


def test_status_is_the_whole_file_with_lists(tmp_path):
    paths, app = code_project(tmp_path)
    paths.status_dir.mkdir(parents=True)
    (paths.status_dir / "app.md").write_text(
        f"---\nupdated: {RECENT.isoformat()}\n---\n## Status\nLine one.\nLine two.\n"
        "## Open questions\n" + "".join(f"- Q{i}\n" for i in range(25)) +
        "## Next steps\n- <b>Do</b> it\n"
    )
    st = build(paths, "app")[0]["status"]
    assert set(st) == {"updated", "stale", "status", "questions", "next"}
    assert st["status"] == ["Line one.", "Line two."]
    assert len(st["questions"]) == 20 and st["questions"][0] == "Q0"
    assert st["next"] == ["<b>Do</b> it"]


def test_no_status_file_gives_null(tmp_path):
    paths, app = code_project(tmp_path)
    d = build(paths, "app")[0]
    assert d["status"] is None and d["issues"] is None and d["prs"] == []
    assert d["sessions"] == []


def test_issues_up_to_20_with_configured_sort(tmp_path):
    paths, app = code_project(tmp_path, 'issues_sort = "comments"\n')
    cache(paths, top=[top_issue(n, n, comments=n % 4) for n in range(1, 21)])
    iss = build(paths, "app")[0]["issues"]
    assert iss["sort"] == "comments" and len(iss["items"]) == 20
    assert set(iss["items"][0]) == {"number", "title", "updated", "comments", "url"}
    assert [i["comments"] for i in iss["items"]] == sorted((i["comments"] for i in iss["items"]), reverse=True)


def test_issues_null_when_not_a_source(tmp_path):
    paths, app = code_project(tmp_path, 'sources = ["sessions"]\n')
    cache(paths, top=[top_issue(1, 1)])
    d = build(paths, "app")[0]
    assert d["issues"] is None and len(d["prs"]) == 3


def test_prs_come_from_the_cache(tmp_path):
    paths, app = code_project(tmp_path)
    cache(paths, top=[top_issue(1, 1)])
    prs = build(paths, "app")[0]["prs"]
    assert prs == PR_ITEMS


def test_detail_never_calls_github(tmp_path):
    paths, app = code_project(tmp_path)
    cache(paths, top=[top_issue(1, 1)], pr_items=None)  # old format: board would refetch

    def no_gh(argv, cwd, timeout):
        assert argv[0] != "gh", argv
        return real_run(argv, cwd, timeout)

    d = build(paths, "app", no_gh)[0]
    assert d["prs"] == []


def test_git_commands_are_fixed_argument_lists(tmp_path):
    paths, app = code_project(tmp_path)
    seen = []

    def spy(argv, cwd, timeout):
        seen.append(list(argv))
        return real_run(argv, cwd, timeout)

    cfg = load_config(paths)
    projects = discover(cfg, paths, NOW, spy)
    entry = by_slug(board.build_board(paths, NOW, spy, False, cfg))["app"]
    seen.clear()
    detail.build_detail(projects[0], cfg, paths, NOW, spy, entry)
    logs = [a for a in seen if a[:2] == ["git", "log"] and "-n" in a]
    assert len(logs) == 1
    assert "--branches" in logs[0] and logs[0][logs[0].index("-n") + 1] == "15"
    assert any(a.startswith("--format=") and "%x00" in a for a in logs[0])
    assert ["git", "worktree", "list", "--porcelain"] in seen
    assert any(a[:3] == ["git", "for-each-ref", "--sort=-committerdate"] and "refs/heads" in a for a in seen)


def test_markup_and_non_utf8_subjects_survive(tmp_path):
    paths, app = code_project(tmp_path)
    msg = tmp_path / "msg.txt"
    msg.write_bytes(b"<img src=x onerror=1> {file} 100% \"q\" & caf\xe9 \xff")
    (app / "f.txt").write_text("m")
    git(app, "add", "f.txt")
    git(app, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
        "-c", "i18n.commitEncoding=latin1", "commit", "-q", "-F", str(msg), when=NOW - timedelta(hours=1))
    d = build(paths, "app")[0]
    top = d["commits"][0]["subject"]
    assert top.startswith("<img src=x onerror=1> {file} 100% \"q\" & caf")
    json.dumps(d, ensure_ascii=True).encode("ascii")


def test_replacement_and_surrogate_subjects_are_written_and_load(tmp_path):
    paths, app = code_project(tmp_path)

    def stub(argv, cwd, timeout):
        if argv[:2] == ["git", "log"]:
            return 0, "\x00" + "a" * 40 + "\x00" + NOW.isoformat() + "\x00refs/heads/main\x00bad \ufffd and \udcff <b>"
        return local_run(argv, cwd, timeout)

    cfg = load_config(paths)
    projects = discover(cfg, paths, NOW, local_run)
    b = board.build_board(paths, NOW, local_run, False, cfg)
    detail.write_details(b, projects, cfg, paths, NOW, stub)
    raw = (paths.detail_dir / "app.json").read_bytes()
    raw.decode("ascii")
    loaded = json.loads(raw)
    assert loaded["commits"][0]["subject"].startswith("bad \ufffd and ")
    assert loaded["commits"][0]["subject"].endswith(" <b>")


def test_branches_worktrees_and_current(tmp_path):
    paths, app = code_project(tmp_path)
    git(app, "branch", "side")
    git(app, "worktree", "add", "-q", str(tmp_path / "wt"), "side")
    git(app, "branch", "idle")
    d = build(paths, "app")[0]
    by = {b["name"]: b for b in d["branches"]}
    assert set(by) == {"main", "side", "idle"}
    assert by["main"]["current"] is True and by["main"]["worktree"] is False
    assert by["side"]["worktree"] is True and by["side"]["current"] is False
    assert by["idle"]["worktree"] is False
    assert set(by["idle"]) == {"name", "when", "worktree", "current", "url"}


def test_branches_capped_at_20(tmp_path):
    paths, app = code_project(tmp_path)
    for i in range(25):
        git(app, "branch", f"b{i}")
    assert len(build(paths, "app")[0]["branches"]) == 20


def test_activity_has_window_days_entries(tmp_path):
    paths, app = code_project(tmp_path)
    paths.config.write_text("window_days = 30\n" + paths.config.read_text())
    session(paths, app, "s1", NOW - timedelta(hours=1))
    session(paths, app, "s2", NOW - timedelta(days=20))
    d = build(paths, "app")[0]
    a = d["activity"]
    assert d["window_days"] == 30 and len(a["days"]) == 30
    assert a["days"][-1] == 1 and a["days"][-21] == 1
    assert a["sessions_week"] == 1 and a["commits_week"] == 1


def test_window_days_equals_the_days_entries_when_capped(tmp_path):
    paths, app = code_project(tmp_path)
    paths.config.write_text("window_days = 1000\n" + paths.config.read_text())
    d = build(paths, "app")[0]
    assert len(d["activity"]["days"]) == 366 and d["window_days"] == 366


def test_branch_format_uses_lstrip_not_short():
    assert "refname:lstrip=2" in detail.BRANCH_FORMAT and "refname:short" not in detail.BRANCH_FORMAT


def test_plain_folder_has_no_git_data(tmp_path):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    plain = folder(root / "plain")
    session(paths, plain, "s1", RECENT)
    write_config(paths, [root])
    d = build(paths, "plain")[0]
    assert d["commits"] == [] and d["branches"] == [] and len(d["sessions"]) == 1


def test_vault_gets_the_wiki_shape(tmp_path):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    vault = make_vault(tmp_path / "my vault")
    write_config(paths, [root], f'[[project]]\npath = "{vault}"\nvault = true\npin = true\n')
    d = build(paths, "my-vault")[0]
    assert d["kind"] == "wiki" and "sessions" not in d
    assert d["map_file"] == "Home.md" and d["catalog_file"] == "index.md" and d["missing"] == "Home.md"
    assert d["vault"] == "my vault"
    assert d["areas"] == [] and d["totals"] == [] and d["inbox"] == 1
    assert d["log"] == [{"date": "2026-12-13", "title": "Second"}, {"date": "2026-12-12", "title": "First"}]
    assert {f["path"] for f in d["files"]} == {"log.md", "page.md"}


# --- write_details -----------------------------------------------------------------------------


def two_projects(tmp_path):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    a = folder(root / "alpha")
    session(paths, a, "s1", RECENT)
    session(paths, folder(root / "beta"), "s1", RECENT)
    write_config(paths, [root])
    cfg = load_config(paths)
    projects = discover(cfg, paths, NOW, local_run)
    return paths, cfg, projects, board.build_board(paths, NOW, local_run, False, cfg)


def test_write_details_writes_one_file_per_project_and_prunes(tmp_path):
    paths, cfg, projects, b = two_projects(tmp_path)
    paths.detail_dir.mkdir(parents=True)
    (paths.detail_dir / "gone.json").write_text("{}")
    (paths.detail_dir / "notes.txt").write_text("keep")
    (paths.detail_dir / "sub").mkdir()
    (paths.detail_dir / "sub" / "x.json").write_text("{}")

    detail.write_details(b, projects, cfg, paths, NOW, local_run)

    assert sorted(p.name for p in paths.detail_dir.iterdir()) == ["alpha.json", "beta.json", "notes.txt", "sub"]
    assert (paths.detail_dir / "sub" / "x.json").exists()
    data = json.loads((paths.detail_dir / "alpha.json").read_text())
    assert data["slug"] == "alpha" and data["kind"] == "code"


def test_detail_file_is_ascii_and_written_atomically(tmp_path, monkeypatch):
    paths, cfg, projects, b = two_projects(tmp_path)
    session(paths, projects[0].path, "s9", RECENT, title="café <b>")
    replaced = []
    real_replace = os.replace
    monkeypatch.setattr(os, "replace", lambda a, c: (replaced.append((a, c)), real_replace(a, c)))
    detail.write_details(b, projects, cfg, paths, NOW, local_run)
    assert len(replaced) == 2
    for src, dst in replaced:
        assert os.path.dirname(src) == os.path.dirname(dst) and src.endswith(".tmp")
    raw = (paths.detail_dir / "alpha.json").read_bytes()
    raw.decode("ascii")
    assert b"caf\\u00e9 <b>" in raw
    assert not list(paths.detail_dir.glob("*.tmp")) and not list(paths.detail_dir.glob(".*"))


def test_write_details_skips_a_failing_project(tmp_path, monkeypatch, capsys):
    paths, cfg, projects, b = two_projects(tmp_path)
    real = detail.build_detail

    def flaky(project, *a, **k):
        if project.slug == "alpha":
            raise RuntimeError("boom")
        return real(project, *a, **k)

    monkeypatch.setattr(detail, "build_detail", flaky)
    detail.write_details(b, projects, cfg, paths, NOW, local_run)
    assert [p.name for p in paths.detail_dir.iterdir()] == ["beta.json"]
    assert "alpha" in capsys.readouterr().err


def test_a_failed_build_removes_that_projects_old_detail(tmp_path, monkeypatch):
    paths, cfg, projects, b = two_projects(tmp_path)
    detail.write_details(b, projects, cfg, paths, NOW, local_run)
    (paths.detail_dir / "alpha.json.bak").write_text("keep")
    (paths.detail_dir / "other.txt").write_text("keep")
    beta_before = (paths.detail_dir / "beta.json").read_text()
    real = detail.build_detail

    def flaky(project, *a, **k):
        if project.slug == "alpha":
            raise RuntimeError("boom")
        return real(project, *a, **k)

    monkeypatch.setattr(detail, "build_detail", flaky)
    detail.write_details(b, projects, cfg, paths, NOW, local_run)
    assert sorted(p.name for p in paths.detail_dir.iterdir()) == ["alpha.json.bak", "beta.json", "other.txt"]
    assert (paths.detail_dir / "beta.json").read_text() == beta_before


def test_a_failed_build_leaves_a_folder_named_like_its_file(tmp_path, monkeypatch):
    paths, cfg, projects, b = two_projects(tmp_path)
    (paths.detail_dir / "alpha.json").mkdir(parents=True)
    monkeypatch.setattr(detail, "build_detail", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    detail.write_details(b, projects, cfg, paths, NOW, local_run)
    assert (paths.detail_dir / "alpha.json").is_dir()


def test_write_details_never_raises(tmp_path):
    paths, cfg, projects, b = two_projects(tmp_path)
    paths.detail_dir.parent.mkdir(parents=True, exist_ok=True)
    paths.detail_dir.write_text("a file, not a folder")
    detail.write_details(b, projects, cfg, paths, NOW, local_run)


def test_removed_project_loses_only_its_json(tmp_path):
    paths, cfg, projects, b = two_projects(tmp_path)
    detail.write_details(b, projects, cfg, paths, NOW, local_run)
    b2 = {**b, "projects": [p for p in b["projects"] if p["slug"] == "beta"]}
    detail.write_details(b2, projects, cfg, paths, NOW, local_run)
    assert [p.name for p in paths.detail_dir.iterdir()] == ["beta.json"]


def test_collect_writes_board_before_details(tmp_path, monkeypatch):
    paths, cfg, projects, b = two_projects(tmp_path)
    order = []
    real_write = board.write_board
    monkeypatch.setattr(board, "write_board", lambda bd, path: (order.append("board"), real_write(bd, path)))
    real_details = board.write_details
    monkeypatch.setattr(board, "write_details", lambda *a: (
        order.append("details"), order.append(paths.board.exists()), real_details(*a)))
    assert board.collect(paths, NOW, local_run) == 0
    assert order == ["board", "details", True]
    assert (paths.detail_dir / "alpha.json").exists()


def test_collect_writes_details_after_each_board_write(tmp_path, monkeypatch):
    paths, cfg, projects, b = two_projects(tmp_path)
    p = projects[0].path
    paths.config.write_text(paths.config.read_text() + f'[[project]]\npath = "{p}"\ngithub = "o/app"\n')
    order = []
    real_write = board.write_board
    monkeypatch.setattr(board, "write_board", lambda bd, path: (order.append("board"), real_write(bd, path)))
    monkeypatch.setattr(board, "write_details", lambda *a: order.append("details"))

    def gh(argv, cwd, timeout):
        if argv[:3] == ["gh", "api", "graphql"]:
            return 0, json.dumps({"data": {"repository": {"open": {"totalCount": 1},
                                                          "recent": {"nodes": []}, "commented": {"nodes": []}}}})
        if argv[:3] == ["gh", "pr", "list"]:
            return 0, "[]"
        return real_run(argv, cwd, timeout)

    assert board.collect(paths, NOW, gh) == 0
    assert order == ["board", "details", "board", "details"]


def test_a_failing_details_step_does_not_fail_collect(tmp_path, monkeypatch):
    paths, cfg, projects, b = two_projects(tmp_path)

    def boom(*a):
        raise RuntimeError("x")

    monkeypatch.setattr(board, "write_details", boom)
    assert board.collect(paths, NOW, local_run) == 0
    assert paths.board.exists()


def vault_with_map(tmp_path, extra=""):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    vault = make_vault(tmp_path / "my vault")
    folder(vault / "wiki")
    (vault / "wiki" / "a b&c.md").write_text("x")
    (vault / "Front.md").write_text("## Area\nAbout.\n- Hubs: [[wiki/a b&c|A & <b>]]\n")
    (vault / "index.md").write_text("## Concepts\n- [[a b&c]] - the page\n")
    write_config(paths, [root], f'[[project]]\npath = "{vault}"\nvault = true\npin = true\n' + extra)
    return paths


def test_wiki_detail_is_filled_from_the_map(tmp_path):
    paths = vault_with_map(tmp_path, 'map = "Front.md"\nopen_note = ["obsidian", "{vault}", "{file}"]\n')
    d = build(paths, "my-vault")[0]
    assert set(d) == {"version", "generated", "slug", "kind", "name", "path", "color", "pinned",
                      "signals", "weight", "window_days", "map_file", "catalog_file", "missing", "missing_reason",
                      "vault", "areas", "log", "files", "inbox", "totals"}
    assert d["map_file"] == "Front.md" and d["catalog_file"] == "index.md" and d["missing"] is None
    assert d["missing_reason"] == ""
    [area] = d["areas"]
    assert area["name"] == "Area" and area["description"] == "About."
    assert area["pages"][0]["file"] == "wiki/a b&c.md"
    assert area["pages"][0]["label"] == "A & <b>" and area["pages"][0]["description"] == "the page"
    assert d["totals"] == [{"type": "Concepts", "count": 1}]
    assert [e["title"] for e in d["log"]] == ["Second", "First"] and d["inbox"] == 1
    json.dumps(d, ensure_ascii=True).encode("ascii")


def test_wiki_detail_reports_a_missing_map(tmp_path):
    paths = vault_with_map(tmp_path)  # default map name Home.md does not exist
    d = build(paths, "my-vault")[0]
    assert d["missing"] == "Home.md" and d["missing_reason"] == "unreadable" and d["areas"] == []


def test_only_pushed_commits_and_branches_have_a_github_address(tmp_path):
    paths, app = code_project(tmp_path)
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", str(origin))
    git(app, "checkout", "-q", "-b", "fix/a#1")
    git(app, "remote", "add", "origin", str(origin))
    git(app, "push", "-q", "origin", "fix/a#1")
    git(app, "checkout", "-q", "main")
    commit(app, "local only", NOW - timedelta(hours=1))
    head = git_out(app, "rev-parse", "fix/a#1")

    d = build(paths, "app")[0]
    urls = {c["subject"]: c["url"] for c in d["commits"]}
    assert urls == {"local only": "", "first": f"https://github.com/o/app/commit/{head}"}
    assert {b["name"]: b["url"] for b in d["branches"]} == {
        "main": "", "fix/a#1": "https://github.com/o/app/tree/fix/a%231"}


def test_no_repository_no_addresses(tmp_path):
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    make_repo(root / "app", RECENT)
    write_config(paths, [root])
    d = build(paths, "app")[0]
    assert [c["url"] for c in d["commits"]] == [""] and [b["url"] for b in d["branches"]] == [""]


def git_out(cwd, *args):
    import subprocess
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()
