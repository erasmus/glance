"""Golden detail files that feed plugin-tests/detail.test.mjs.

Regenerate with GLANCE_UPDATE_GOLDEN=1 python3 -m pytest tests/test_golden_detail.py
(then run node --test plugin-tests/ to check the overlay still reads them).
Everything in them is made up: projects, titles, pages, paths (under PLACEHOLDER).
"""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from glance import board, detail
from glance.config import load_config
from glance.discovery import discover

from test_board import (  # noqa: F401  (isolated is an autouse fixture, utc a fixture)
    PLACEHOLDER, by_slug, folder, git, isolated, local_run, make_paths, make_repo, session,
    utc, write_config,
)

FIXTURES = Path(__file__).parent / "fixtures"
CODE_GOLDEN = FIXTURES / "detail.code.golden.json"
WIKI_GOLDEN = FIXTURES / "detail.wiki.golden.json"
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)


def stamp(path: Path, when: datetime) -> None:
    os.utime(path, (when.timestamp(), when.timestamp()))


def commit(cwd: Path, name: str, subject: str, when: datetime) -> None:
    (cwd / name).write_text(subject)
    git(cwd, "add", name)
    git(cwd, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
        "commit", "-q", "-m", subject, when=when)


def render(paths, slug: str, tmp_path: Path) -> str:
    cfg = load_config(paths)
    projects = discover(cfg, paths, NOW, local_run)
    b = board.build_board(paths, NOW, local_run, False, cfg)
    project = next(p for p in projects if p.slug == slug)
    d = detail.build_detail(project, cfg, paths, NOW, local_run, by_slug(b)[slug])
    text = json.dumps(d, indent=2, ensure_ascii=True) + "\n"
    for prefix in {str(tmp_path.resolve()), str(tmp_path)}:
        text = text.replace(prefix, PLACEHOLDER)
    return text


def golden_code(tmp_path: Path) -> str:
    """A code project with every section of the code view filled."""
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    app = make_repo(root / "app", NOW - timedelta(days=6))
    commit(app, "f.txt", "Add the settings page", NOW - timedelta(days=2))
    commit(app, "f.txt", "Fix <b>bold</b> labels", NOW - timedelta(hours=20))
    git(app, "branch", "spike")
    git(app, "worktree", "add", "-q", "-b", "form-wizard", str(tmp_path / "wt"))
    commit(tmp_path / "wt", "w.txt", "Sketch the form wizard", NOW - timedelta(hours=3))
    git(app, "checkout", "-q", "spike")
    commit(app, "s.txt", "Try a cache", NOW - timedelta(days=1))
    git(app, "checkout", "-q", "main")

    s = session(paths, app, "s1", NOW - timedelta(hours=2), title="Make the settings page")
    with s.open("a") as f:
        f.write(json.dumps({"type": "pr-link", "prUrl": "https://github.com/o/app/pull/12"}) + "\n")
    stamp(s, NOW - timedelta(hours=2))
    session(paths, app, "s2", NOW - timedelta(days=1), title='Explain <img src="x"> & {file}')
    session(paths, app, "s3", NOW - timedelta(days=4), title="Set up the repository")

    paths.status_dir.mkdir(parents=True)
    (paths.status_dir / "app.md").write_text(
        f"---\nupdated: {(NOW - timedelta(hours=5)).isoformat()}\n---\n"
        "## Status\nSettings page works.\n- Form wizard on a branch.\nCache idea parked.\n"
        "## Open questions\n- Which settings are per user?\n- Keep the cache?\n"
        "## Next steps\n- Write the wizard tests\n- Ask about defaults\n- Tidy the labels\n"
    )
    paths.github_cache.parent.mkdir(parents=True)
    paths.github_cache.write_text(json.dumps({"o/app": {
        "issues": 3, "prs": 2, "labels": {"P0": 1}, "fetched": (NOW - timedelta(minutes=3)).isoformat(),
        "top": [
            {"number": 41, "title": "Settings page loses focus on error", "comments": 3,
             "updated": "2026-12-15T08:00:00Z", "url": "https://github.com/o/app/issues/41"},
            {"number": 7, "title": "Add a dark logo", "comments": 0,
             "updated": "2026-12-11T12:00:00Z", "url": "https://github.com/o/app/issues/7"},
            {"number": 30, "title": "Labels show <b>markup</b>", "comments": 1,
             "updated": "2026-12-13T12:00:00Z", "url": "https://github.com/o/app/issues/30"},
        ],
        "pr_items": [
            {"number": 12, "title": "Settings page", "updated": "2026-12-15T10:00:00Z",
             "url": "https://github.com/o/app/pull/12"},
            {"number": 9, "title": "Form wizard draft", "updated": "2026-12-14T09:00:00Z",
             "url": "https://github.com/o/app/pull/9"},
        ],
    }}))
    write_config(paths, [root], f'[[project]]\npath = "{app}"\ngithub = "o/app"\nlabels = ["P0"]\ncolor = "blue"\n')
    return render(paths, "app", tmp_path)


HOME = """---
title: Home
---
# Home
Front door of a made-up vault.

## Research areas
> [!note] Start here.

### Agents
Agent runtimes and how they are set up.
- Hubs: [[wiki/agents/overview|Agents overview]], [[wiki/agents/runtimes]]
- Open: [[wiki/agents/questions]]
- [[wiki/agents/glossary]]: Words used across the notes

### Local models
Running models on a laptop.
- [[wiki/models/setup]]
- [[wiki/models/benchmarks|Benchmarks]]
- [[wiki/models/not-written-yet]]

### Hardware
- [[wiki/hardware/desk]]
- [[wiki/hardware/keyboard|Keyboard <i>notes</i>]]

### Networking
Home network notes.
- [[wiki/net/dns]]
- [[wiki/net/vpn]]

## Projects and ideas
### Garden planner
A planner for a small vegetable garden.
- Plans: [[projects/garden/beds]], [[projects/garden/calendar]]
- [[projects/garden/seeds]]

### Reading list
- [[projects/reading/now]]
- [[projects/reading/later]]

### Recipes
- [[projects/recipes/salt & pepper|Salt & pepper]]
- [[projects/recipes/bread]]

### Home lab
- [[projects/lab/rack]]
- [[projects/lab/backups]]

## Tools
Small helpers.
- [[wiki/tools/editor]]
"""

INDEX = """# Index
## Concepts
- [[wiki/agents/runtimes]] — Runtimes compared side by side
- [[wiki/models/setup]] - How the laptop runs models
- [[wiki/net/dns]] — Names on the home network
## Projects
- [[projects/garden/beds]] — Bed layout
- [[projects/recipes/bread]] — A plain loaf
"""


def golden_wiki(tmp_path: Path) -> str:
    """A vault with a map of 9 areas in 2 sections (and one area of its own), bullet groups, an
    unresolved link, a page changed this week, a catalog with descriptions, log and inbox."""
    paths = make_paths(tmp_path)
    root = folder(tmp_path / "Projects")
    vault = folder(tmp_path / "notes")
    pages = [
        "wiki/agents/overview", "wiki/agents/runtimes", "wiki/agents/questions", "wiki/agents/glossary",
        "wiki/models/setup", "wiki/models/benchmarks", "wiki/hardware/desk", "wiki/hardware/keyboard",
        "wiki/net/dns", "wiki/net/vpn", "projects/garden/beds", "projects/garden/calendar",
        "projects/garden/seeds", "projects/reading/now", "projects/reading/later",
        "projects/recipes/salt & pepper", "projects/recipes/bread", "projects/lab/rack",
        "projects/lab/backups", "wiki/tools/editor",
    ]
    fresh = {"wiki/agents/runtimes", "wiki/agents/questions", "projects/garden/seeds", "wiki/net/vpn"}
    (vault / "Home.md").write_text(HOME)
    (vault / "index.md").write_text(INDEX)
    (vault / "log.md").write_text(
        "## [2026-12-10] ingest | Garden seeds\n## [2026-12-13] lint | Fixed links\n"
        "## [2026-12-14] ingest | Agent runtimes\n"
    )
    folder(vault / "_inbox")
    (vault / "_inbox" / "clip-one.md").write_text("x")
    (vault / "_inbox" / "clip-two.md").write_text("x")
    for i, name in enumerate(pages):
        f = vault / f"{name}.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("x")
        age = timedelta(days=1, hours=i) if name in fresh else timedelta(days=30 + i)
        stamp(f, NOW - age)
    for i, name in enumerate(["Home.md", "index.md", "log.md", "_inbox/clip-one.md", "_inbox/clip-two.md"]):
        stamp(vault / name, NOW - timedelta(days=10 + i))
    write_config(paths, [root], f'[[project]]\npath = "{vault}"\nname = "Notes"\nvault = true\npin = true\ncolor = "green"\n')
    return render(paths, "notes", tmp_path)


def check(golden: Path, text: str) -> None:
    if os.environ.get("GLANCE_UPDATE_GOLDEN") == "1":
        golden.parent.mkdir(exist_ok=True)
        golden.write_text(text)
    assert golden.read_text() == text, f"{golden.name} is out of date; see this module's docstring"


def test_golden_code_detail_is_up_to_date(tmp_path, utc):
    text = golden_code(tmp_path)
    d = json.loads(text)
    assert d["kind"] == "code" and d["slug"] == "app"
    assert len(d["sessions"]) == 3 and d["sessions"][0]["pr_url"].startswith("https://github.com/")
    assert len(d["status"]["status"]) == 3 and len(d["status"]["questions"]) == 2 and len(d["status"]["next"]) == 3
    assert [i["number"] for i in d["issues"]["items"]] == [41, 30, 7]
    assert [p["number"] for p in d["prs"]] == [12, 9]
    assert {c["branch"] for c in d["commits"]} >= {"main", "spike", "form-wizard"}
    branches = {b["name"]: b for b in d["branches"]}
    assert branches["main"]["current"] and branches["form-wizard"]["worktree"]
    assert len(d["activity"]["days"]) == d["window_days"]
    assert "/home/" not in text and PLACEHOLDER in text
    check(CODE_GOLDEN, text)


def test_golden_wiki_detail_is_up_to_date(tmp_path, utc):
    text = golden_wiki(tmp_path)
    d = json.loads(text)
    assert d["kind"] == "wiki" and d["missing"] is None and d["missing_reason"] == "" and d["vault"] == "notes"
    areas = {a["name"]: a for a in d["areas"]}
    assert len(areas) == 9
    assert {a["section"] for a in d["areas"]} == {"Research areas", "Projects and ideas", ""}
    assert [p["label"] for p in areas["Local models"]["pages"]] == ["setup", "Benchmarks"]  # unresolved dropped
    assert {p["group"] for p in areas["Agents"]["pages"]} == {"Hubs", "Open", ""}
    assert areas["Agents"]["changed_week"] == 2 and areas["Hardware"]["changed_week"] == 0
    assert d["totals"] == [{"type": "Concepts", "count": 3}, {"type": "Projects", "count": 2}]
    assert d["inbox"] == 2 and len(d["log"]) == 3
    assert "/home/" not in text
    check(WIKI_GOLDEN, text)
