import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from glance.config import ProjectConfig
from glance.discovery import Project
from glance.paths import Paths
from glance.sources.signals import ISSUES_QUERY, LABEL_SLOTS, git_signals, github_signals, issues_block, wiki_signals

import ghfake

TZ = timezone(timedelta(hours=1))
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=TZ)


def make_project(path: Path, **cfg) -> Project:
    return Project(
        slug="p", name="p", path=path, paths=cfg.pop("paths", [path]),
        cfg=ProjectConfig(path=path, **cfg),
        last_commit=NOW - timedelta(hours=1), last_session=None,
    )


def make_paths(tmp_path: Path) -> Paths:
    return Paths(
        config=tmp_path / "c.toml", overrides=tmp_path / "o.json",
        board=tmp_path / "b.json", github_cache=tmp_path / "state" / "cache.json",
        status_dir=tmp_path / "s", claude_dir=tmp_path / "cl",
    )


class FakeRun:
    def __init__(self, answers):
        self.answers = answers  # list of (argv prefix tuple, (rc, out))
        self.calls = []

    def __call__(self, argv, cwd, timeout):
        self.calls.append((list(argv), cwd, timeout))
        for prefix, result in self.answers:
            if tuple(argv[: len(prefix)]) == tuple(prefix):
                return result
        return (1, "")


def no_run(argv, cwd, timeout):
    raise AssertionError(f"run called: {argv}")


class GhRun(FakeRun):
    """Answers the issue query from made-up issues, `gh pr list` from prs."""

    def __init__(self, issues, prs, remote=None):
        answers = [(("gh", "pr", "list"), (0, json.dumps(prs)))]
        if remote is not None:
            answers.append((("git", "remote", "get-url"), (0, remote + "\n")))
        super().__init__(answers)
        self.issues = issues

    def __call__(self, argv, cwd, timeout):
        if ghfake.is_issue_query(argv):
            self.calls.append((list(argv), cwd, timeout))
            return 0, ghfake.response(list(argv), self.issues)
        return super().__call__(argv, cwd, timeout)


def gh_run(issues, prs, remote=None):
    return GhRun(issues, prs, remote)


_numbers = iter(range(1000, 100000))


def issue(*labels):
    return ghfake.issue(next(_numbers), "2026-12-13T10:00:00Z", labels=labels)


def test_git_signals_clean_and_dirty(tmp_path):
    p = make_project(tmp_path, paths=[tmp_path, tmp_path / "wt"])
    base = [
        (("git", "rev-parse"), (0, "true\n")),
        (("git", "log"), (0, "x" * 200 + "\n")),
    ]
    clean = git_signals(p, FakeRun(base + [(("git", "status"), (0, ""))]))
    assert clean == {
        "last_commit": p.last_commit.isoformat(), "subject": "x" * 120,
        "dirty": False, "worktrees": 2,
    }
    dirty = git_signals(p, FakeRun(base + [(("git", "status"), (0, " M a.py\n"))]))
    assert dirty["dirty"] is True


def test_git_signals_none_outside_repo(tmp_path):
    p = make_project(tmp_path)
    assert git_signals(p, FakeRun([(("git", "rev-parse"), (128, ""))])) is None
    assert git_signals(p, FakeRun([(("git", "rev-parse"), (0, "false\n"))])) is None
    assert git_signals(p, FakeRun([(("git", "rev-parse"), (-1, ""))])) is None


def test_github_counts_issues_prs_and_labels(tmp_path):
    p = make_project(tmp_path, github="o/n", labels=["P0", "P1"])
    issues = [issue("P0")] * 3 + [issue("P1", "bug")] * 5 + [issue()] * 2
    run = gh_run(issues, [{"number": i} for i in range(4)])
    out = github_signals(p, make_paths(tmp_path), NOW, run, True)
    assert out == {
        "issues": 10, "prs": 4, "labels": {"P0": 3, "P1": 5},
        "fetched": NOW.isoformat(), "old": False,
    }
    cmds = [c for c in run.calls if c[0][0] == "gh"]
    assert all(c[2] == 8 for c in cmds)
    assert ["gh", "api", "graphql", "-f", "query=" + ISSUES_QUERY, "-f", "owner=o", "-f", "name=n",
            "-f", "l0=P0", "-f", "l1=P1"] in [c[0] for c in cmds]
    assert len([c for c in cmds if c[0][:3] == ["gh", "api", "graphql"]]) == 1
    assert ["gh", "pr", "list", "-R", "o/n", "--state", "open", "--limit", "200",
            "--json", "number,title,updatedAt,url"] in [c[0] for c in cmds]


def test_github_no_labels_configured(tmp_path):
    p = make_project(tmp_path, github="o/n")
    out = github_signals(p, make_paths(tmp_path), NOW, gh_run([issue("P0")], []), True)
    assert out["labels"] == {}


def test_github_repo_derived_from_remote(tmp_path):
    for remote in ("git@github.com:o/n.git", "https://github.com/o/n"):
        p = make_project(tmp_path)
        paths = make_paths(tmp_path / remote.replace("/", "_").replace(":", "_"))
        run = gh_run([], [], remote=remote)
        out = github_signals(p, paths, NOW, run, True)
        assert out is not None
        assert any(c[0][:3] == ["gh", "api", "graphql"] and ghfake.variables(c[0])["owner"] == "o"
                   and ghfake.variables(c[0])["name"] == "n" for c in run.calls)
        assert "o/n" in json.loads(paths.github_cache.read_text())


def test_github_repo_unknown(tmp_path):
    p = make_project(tmp_path)
    run = FakeRun([(("git", "remote"), (0, "git@gitlab.com:o/n.git\n"))])
    assert github_signals(p, make_paths(tmp_path), NOW, run, True) is None
    bad = make_project(tmp_path, github="o/n; rm -rf")
    assert github_signals(bad, make_paths(tmp_path), NOW, no_run, True) is None


def write_cache(paths, fetched, repo="o/n", pr_items=()):
    entry = {"issues": 7, "prs": 2, "labels": {"P0": 1}, "fetched": fetched.isoformat()}
    if pr_items is not None:
        entry["pr_items"] = list(pr_items)
    paths.github_cache.parent.mkdir(parents=True, exist_ok=True)
    paths.github_cache.write_text(json.dumps({repo: entry}))


def test_github_uses_cache_within_ten_minutes(tmp_path):
    paths = make_paths(tmp_path)
    fetched = NOW - timedelta(minutes=9)
    write_cache(paths, fetched)
    p = make_project(tmp_path, github="o/n", labels=["P0"])
    out = github_signals(p, paths, NOW, no_run, True)
    assert out == {"issues": 7, "prs": 2, "labels": {"P0": 1},
                   "fetched": fetched.isoformat(), "old": False}


def test_github_refetches_when_a_configured_label_is_not_in_the_cache(tmp_path):
    paths = make_paths(tmp_path)
    write_cache(paths, NOW - timedelta(minutes=1))
    p = make_project(tmp_path, github="o/n", labels=["P0", "P1"])
    out = github_signals(p, paths, NOW, gh_run([issue("P1"), issue("P0", "P1")], []), True)
    assert out["labels"] == {"P0": 1, "P1": 2}
    assert out["old"] is False


def test_github_fetch_false_returns_cache_marked_old_when_expired(tmp_path):
    paths = make_paths(tmp_path)
    write_cache(paths, NOW - timedelta(minutes=11))
    p = make_project(tmp_path, github="o/n", labels=["P0"])
    out = github_signals(p, paths, NOW, no_run, False)
    assert out["old"] is True and out["issues"] == 7
    assert github_signals(p, make_paths(tmp_path / "none"), NOW, no_run, False) is None


def test_github_failure_keeps_previous_values_marked_old(tmp_path):
    paths = make_paths(tmp_path)
    write_cache(paths, NOW - timedelta(minutes=11))
    p = make_project(tmp_path, github="o/n", labels=["P0"])
    out = github_signals(p, paths, NOW, lambda a, c, t: (-1, ""), True)
    assert out["old"] is True and out["issues"] == 7 and out["prs"] == 2


def test_github_failure_without_cache_returns_none(tmp_path):
    p = make_project(tmp_path, github="o/n")
    assert github_signals(p, make_paths(tmp_path), NOW, lambda a, c, t: (-1, ""), True) is None


def test_github_invalid_json_treated_as_failure(tmp_path):
    paths = make_paths(tmp_path)
    write_cache(paths, NOW - timedelta(minutes=11))
    p = make_project(tmp_path, github="o/n", labels=["P0"])
    for out_text in ("not json", "{}"):
        run = FakeRun([(("gh", "api"), (0, out_text)), (("gh", "pr"), (0, "[]"))])
        out = github_signals(p, paths, NOW, run, True)
        assert out["old"] is True and out["issues"] == 7
    run = FakeRun([(("gh", "api"), (0, ghfake.response(["gh", "api", "graphql"], []))), (("gh", "pr"), (1, "[]"))])
    assert github_signals(p, paths, NOW, run, True)["old"] is True


def test_github_corrupt_cache_is_empty(tmp_path):
    paths = make_paths(tmp_path)
    paths.github_cache.parent.mkdir(parents=True)
    paths.github_cache.write_text("{broken")
    p = make_project(tmp_path, github="o/n")
    assert github_signals(p, paths, NOW, no_run, False) is None
    out = github_signals(p, paths, NOW, gh_run([], []), True)
    assert out["issues"] == 0
    assert "o/n" in json.loads(paths.github_cache.read_text())


def test_wiki_signals_inbox_count(tmp_path):
    inbox = tmp_path / "_inbox"
    inbox.mkdir()
    (inbox / "a.md").write_text("x")
    (inbox / "b.md").write_text("x")
    (inbox / ".hidden").write_text("x")
    (inbox / "sub").mkdir()
    assert wiki_signals(make_project(tmp_path, vault=True)) == {"inbox": 2}


def test_wiki_signals_missing_inbox_is_zero(tmp_path):
    assert wiki_signals(make_project(tmp_path, vault=True)) == {"inbox": 0}


def test_wiki_signals_none_for_non_vault(tmp_path):
    assert wiki_signals(make_project(tmp_path)) is None


def test_git_subject_reads_local_branches_only(tmp_path):
    p = make_project(tmp_path)
    run = FakeRun([
        (("git", "rev-parse"), (0, "true\n")),
        (("git", "status"), (0, "")),
        (("git", "log"), (0, "mine\n")),
    ])
    assert git_signals(p, run)["subject"] == "mine"
    log = [c[0] for c in run.calls if c[0][:2] == ["git", "log"]]
    assert log == [["git", "log", "-1", "--format=%s", "--branches"]]


def test_cache_with_unencodable_text_is_still_saved(tmp_path):
    paths = make_paths(tmp_path)
    p = make_project(tmp_path, github="o/n", labels=["bad\udcfflabel"])
    out = github_signals(p, paths, NOW, gh_run([issue("bad\udcfflabel")], []), True)
    assert out["labels"] == {"bad\udcfflabel": 1}
    assert paths.github_cache.read_bytes().isascii()
    assert json.loads(paths.github_cache.read_text())["o/n"]["labels"] == {"bad\udcfflabel": 1}


def gh_issue(number, updated, comments=0, title=None, url=None, labels=()):
    return ghfake.issue(number, updated, comments, labels, title, url)


def utc(hours_ago):
    return (NOW - timedelta(hours=hours_ago)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_issue_query_is_one_fixed_query_with_values_as_variables():
    # The repository and labels are never part of the query text.
    assert "$owner" in ISSUES_QUERY and "$name" in ISSUES_QUERY
    for slot in range(LABEL_SLOTS):
        assert f"$l{slot}" in ISSUES_QUERY
    assert "comments { totalCount }" in ISSUES_QUERY  # a count, never the bodies
    assert "endCursor" not in ISSUES_QUERY  # one page: the time does not grow with the repo
    for order in ("UPDATED_AT", "COMMENTS"):
        assert f"orderBy: {{field: {order}, direction: DESC}}" in ISSUES_QUERY


def test_repo_and_labels_go_in_raw_string_variables(tmp_path):
    p = make_project(tmp_path, github="o-1/2048", labels=["true", "@x", "a=b"])
    run = gh_run([], [])
    github_signals(p, make_paths(tmp_path), NOW, run, True)
    argv = next(c[0] for c in run.calls if c[0][:3] == ["gh", "api", "graphql"])
    assert "-F" not in argv  # -F would turn "2048" into a number and read "@x" as a file
    assert ghfake.variables(argv) == {"query": ISSUES_QUERY, "owner": "o-1", "name": "2048",
                                      "l0": "true", "l1": "@x", "l2": "a=b"}


def test_open_count_and_label_counts_are_exact_beyond_five_hundred(tmp_path):
    p = make_project(tmp_path, github="o/n", labels=["P0"])
    issues = [ghfake.issue(n, utc(n % 50), labels=["P0"] if n % 3 == 0 else []) for n in range(1, 1201)]
    out = github_signals(p, make_paths(tmp_path), NOW, gh_run(issues, []), True)
    assert out["issues"] == 1200 and out["labels"] == {"P0": 400}


def test_labels_past_the_query_slots_are_not_counted(tmp_path):
    names = [f"L{i}" for i in range(LABEL_SLOTS + 2)]
    p = make_project(tmp_path, github="o/n", labels=names)
    run = gh_run([ghfake.issue(1, utc(1), labels=names)], [])
    paths = make_paths(tmp_path)
    out = github_signals(p, paths, NOW, run, True)
    assert out["labels"] == {n: 1 for n in names[:LABEL_SLOTS]}
    # Not refetched for ever because of the labels it cannot ask for.
    assert github_signals(p, paths, NOW, no_run, True)["old"] is False


def test_github_query_errors_or_missing_repository_are_failures(tmp_path):
    paths = make_paths(tmp_path)
    write_cache(paths, NOW - timedelta(minutes=11))
    p = make_project(tmp_path, github="o/n")
    for body in ('{"data": {"repository": null}, "errors": [{"message": "x"}]}',
                 '{"errors": [{"message": "x"}]}', '{"data": {"repository": {"open": 3}}}', "[]"):
        run = FakeRun([(("gh", "api"), (0, body)), (("gh", "pr"), (0, "[]"))])
        out = github_signals(p, paths, NOW, run, True)
        assert out["old"] is True and out["issues"] == 7, body


def test_github_top_issues_returned_and_cached_when_wanted(tmp_path):
    paths = make_paths(tmp_path)
    p = make_project(tmp_path, github="o/n")
    issues = [gh_issue(1, utc(5), 2), gh_issue(2, utc(1), 0, labels=["P0"])]
    out = github_signals(p, paths, NOW, gh_run(issues, []), True, issues=True)
    assert out["issues"] == 2 and out["old"] is False
    assert out["top"] == [
        {"number": 2, "title": "Issue 2", "updated": utc(1), "comments": 0,
         "url": "https://github.com/o/n/issues/2"},
        {"number": 1, "title": "Issue 1", "updated": utc(5), "comments": 2,
         "url": "https://github.com/o/n/issues/1"},
    ]
    assert json.loads(paths.github_cache.read_text())["o/n"]["top"] == out["top"]
    # The cached path serves the same list without running anything.
    again = github_signals(p, paths, NOW, no_run, True, issues=True)
    assert again["top"] == out["top"] and again["old"] is False


def test_github_top_not_returned_when_not_wanted(tmp_path):
    paths = make_paths(tmp_path)
    p = make_project(tmp_path, github="o/n")
    out = github_signals(p, paths, NOW, gh_run([gh_issue(1, utc(1))], []), True)
    assert "top" not in out
    assert "top" in json.loads(paths.github_cache.read_text())["o/n"]  # cached anyway
    assert "top" not in github_signals(p, paths, NOW, no_run, True)


def test_github_top_drops_malformed_issues(tmp_path):
    paths = make_paths(tmp_path)
    p = make_project(tmp_path, github="o/n")
    issues = [
        gh_issue(1, utc(1), comments=2),
        gh_issue(2, utc(2), title="x" * 300),
        gh_issue(3, utc(3), url="javascript:alert(1)"),
        {**gh_issue(4, utc(4)), "number": "4"},
        {**gh_issue(5, utc(5)), "title": None},
        {**gh_issue(6, utc(6)), "updatedAt": "yesterday"},
        {**gh_issue(7, utc(7)), "comments": -3},
        gh_issue(True, utc(8)),
    ]
    out = github_signals(p, paths, NOW, gh_run(issues, []), True, issues=True)
    assert out["issues"] == 8  # the count is every open issue
    top = {i["number"]: i for i in out["top"]}
    assert sorted(top) == [1, 2, 3, 7]
    assert top[1]["comments"] == 2
    assert top[2]["title"] == "x" * 200
    assert top[3]["url"] == ""
    assert top[7]["comments"] == 0


def test_github_comment_count_is_not_capped(tmp_path):
    p = make_project(tmp_path, github="o/n")
    out = github_signals(p, make_paths(tmp_path), NOW, gh_run([gh_issue(1, utc(1), comments=731)], []),
                         True, issues=True)
    assert out["top"][0]["comments"] == 731


def test_github_top_keeps_at_most_twenty_covering_both_sorts(tmp_path):
    paths = make_paths(tmp_path)
    p = make_project(tmp_path, github="o/n")
    # 30 issues: newer ones have fewer comments, so the two orders disagree.
    issues = [gh_issue(n, utc(n), comments=n) for n in range(1, 31)]
    out = github_signals(p, paths, NOW, gh_run(issues, []), True, issues=True)
    numbers = [i["number"] for i in out["top"]]
    assert len(numbers) == 20
    assert set(numbers) == set(range(1, 11)) | set(range(21, 31))
    assert [i["number"] for i in issues_block(out["top"], "recent")["items"]] == list(range(1, 8))
    assert [i["number"] for i in issues_block(out["top"], "comments")["items"]] == list(range(30, 23, -1))


def test_github_cache_without_top_is_refetched_only_when_issues_are_wanted(tmp_path):
    paths = make_paths(tmp_path)
    write_cache(paths, NOW - timedelta(minutes=1))  # written before the issue list existed
    p = make_project(tmp_path, github="o/n", labels=["P0"])
    assert "top" not in github_signals(p, paths, NOW, no_run, True)
    stale = github_signals(p, paths, NOW, no_run, False, issues=True)
    assert stale["old"] is True and "top" not in stale
    fresh = github_signals(p, paths, NOW, gh_run([gh_issue(9, utc(1), labels=["P0"])], []), True, issues=True)
    assert fresh["old"] is False and [i["number"] for i in fresh["top"]] == [9]


def test_github_failure_with_cache_without_top_stays_old(tmp_path):
    paths = make_paths(tmp_path)
    write_cache(paths, NOW - timedelta(minutes=1))
    p = make_project(tmp_path, github="o/n")
    out = github_signals(p, paths, NOW, lambda a, c, t: (-1, ""), True, issues=True)
    assert out["old"] is True and out["issues"] == 7 and "top" not in out


def test_github_malformed_cached_top_is_dropped(tmp_path):
    paths = make_paths(tmp_path)
    paths.github_cache.parent.mkdir(parents=True)
    paths.github_cache.write_text(json.dumps({"o/n": {
        "issues": 2, "prs": 0, "labels": {}, "fetched": (NOW - timedelta(minutes=1)).isoformat(),
        "pr_items": [],
        "top": [{"number": 1, "title": "ok", "updated": utc(1), "comments": 0, "url": ""},
                {"number": "2", "title": "bad"}, None],
    }}))
    p = make_project(tmp_path, github="o/n")
    out = github_signals(p, paths, NOW, no_run, False, issues=True)
    assert [i["number"] for i in out["top"]] == [1] and out["old"] is False


def test_issues_block_sorts_and_caps_at_seven():
    top = [
        {"number": 1, "title": "a", "updated": utc(3), "comments": 5, "url": ""},
        {"number": 2, "title": "b", "updated": utc(1), "comments": 0, "url": ""},
        {"number": 3, "title": "c", "updated": utc(2), "comments": 5, "url": ""},
    ]
    recent = issues_block(top, "recent")
    assert recent["kind"] == "issues" and recent["sort"] == "recent"
    assert [i["number"] for i in recent["items"]] == [2, 3, 1]
    assert set(recent["items"][0]) == {"number", "title", "updated", "comments", "url"}
    by_comments = issues_block(top, "comments")
    assert by_comments["sort"] == "comments"
    assert [i["number"] for i in by_comments["items"]] == [3, 1, 2]  # ties: newer first
    many = [{"number": n, "title": "t", "updated": utc(n), "comments": 0, "url": ""} for n in range(1, 12)]
    assert len(issues_block(many, "recent")["items"]) == 7
    assert issues_block([], "recent") is None
    assert issues_block(None, "recent") is None
    assert issues_block(top, "bogus")["sort"] == "recent"


def pr(number, hours_ago, title=None, url=None):
    return {"number": number, "title": title if title is not None else f"Made-up PR {number}",
            "updatedAt": utc(hours_ago),
            "url": url if url is not None else f"https://github.com/o/n/pull/{number}"}


def test_github_fetch_keeps_the_newest_twenty_prs_in_the_cache(tmp_path):
    paths = make_paths(tmp_path)
    p = make_project(tmp_path, github="o/n")
    prs = [pr(n, n, title="<b>x</b> {file}") for n in range(1, 26)] + [{"number": 99}, "junk"]
    out = github_signals(p, paths, NOW, gh_run([], prs), True, pr_list=True)
    assert out["prs"] == 27
    assert [i["number"] for i in out["pr_items"]] == list(range(1, 21))
    assert set(out["pr_items"][0]) == {"number", "title", "updated", "url"}
    assert out["pr_items"][0]["title"] == "<b>x</b> {file}"
    saved = json.loads(paths.github_cache.read_text())["o/n"]
    assert len(saved["pr_items"]) == 20
    again = github_signals(p, paths, NOW, no_run, False, pr_list=True)
    assert again["pr_items"] == out["pr_items"] and again["old"] is False


def test_github_pr_list_is_hidden_unless_asked_for(tmp_path):
    paths = make_paths(tmp_path)
    write_cache(paths, NOW - timedelta(minutes=1), pr_items=[
        {"number": 1, "title": "t", "updated": utc(1), "url": "https://github.com/o/n/pull/1"}])
    p = make_project(tmp_path, github="o/n", labels=["P0"])
    assert "pr_items" not in github_signals(p, paths, NOW, no_run, False)
    assert len(github_signals(p, paths, NOW, no_run, False, pr_list=True)["pr_items"]) == 1


def test_github_cache_without_pr_items_is_refetched(tmp_path):
    paths = make_paths(tmp_path)
    write_cache(paths, NOW - timedelta(minutes=1), pr_items=None)  # before the PR list was kept
    p = make_project(tmp_path, github="o/n", labels=["P0"])
    stale = github_signals(p, paths, NOW, no_run, False)
    assert stale["old"] is True and "pr_items" not in stale
    fresh = github_signals(p, paths, NOW, gh_run([issue("P0")], [pr(3, 1)]), True)
    assert fresh["old"] is False
    assert [i["number"] for i in github_signals(p, paths, NOW, no_run, False, pr_list=True)["pr_items"]] == [3]


def test_github_pr_urls_outside_github_are_blanked(tmp_path):
    paths = make_paths(tmp_path)
    p = make_project(tmp_path, github="o/n")
    out = github_signals(p, paths, NOW, gh_run([], [pr(1, 1, url="https://evil.example/x")]), True, pr_list=True)
    assert out["pr_items"][0]["url"] == ""


def test_saving_one_repository_keeps_what_another_collector_saved_meanwhile(tmp_path):
    paths = make_paths(tmp_path)
    paths.github_cache.parent.mkdir(parents=True)

    class Racing(GhRun):
        def __call__(self, argv, cwd, timeout):
            paths.github_cache.write_text(json.dumps({"other/repo": {"issues": 1}}))
            return super().__call__(argv, cwd, timeout)

    p = make_project(tmp_path, github="o/n")
    assert github_signals(p, paths, NOW, Racing([], []), fetch=True) is not None
    assert set(json.loads(paths.github_cache.read_text())) == {"other/repo", "o/n"}


def test_gh_does_not_run_inside_the_project(tmp_path):
    run = gh_run([], [])
    github_signals(make_project(tmp_path, github="o/n"), make_paths(tmp_path), NOW, run, fetch=True)
    cwds = [c[1] for c in run.calls if c[0][0] == "gh"]
    assert cwds and all(c != tmp_path for c in cwds)
