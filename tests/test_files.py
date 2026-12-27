import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from glance.config import ProjectConfig
from glance.discovery import Project
from glance.sources.files import read_files, read_log

TZ = timezone(timedelta(hours=1))
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=TZ)


def project(path: Path, **cfg) -> Project:
    return Project("p", "p", path, [path], ProjectConfig(path=path, **cfg), None, None)


def touch(root: Path, rel: str, hours_ago: float) -> Path:
    f = root / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("x")
    t = (NOW - timedelta(hours=hours_ago)).timestamp()
    os.utime(f, (t, t))
    return f


def local_iso(hours_ago: float) -> str:
    t = (NOW - timedelta(hours=hours_ago)).timestamp()
    return datetime.fromtimestamp(t).astimezone().isoformat()


def test_files_newest_first_and_skips_ignored_folders(tmp_path):
    for i, rel in enumerate(["a.py", "src/b.py", "src/deep/c.py", "d.md", "e.txt", "f.txt", "g.txt"]):
        touch(tmp_path, rel, i + 1)
    for ignored in [".git/x", "_build/x", "node_modules/x", "build/x", "dist/x", "target/x",
                    "vendor/x", "__pycache__/x", "src/node_modules/y", "src/.cache/z"]:
        touch(tmp_path, ignored, 0)
    r = read_files(project(tmp_path))
    assert r == {
        "kind": "files",
        "label": "changed",
        "items": [
            {"path": "a.py", "modified": local_iso(1)},
            {"path": "src/b.py", "modified": local_iso(2)},
            {"path": "src/deep/c.py", "modified": local_iso(3)},
            {"path": "d.md", "modified": local_iso(4)},
            {"path": "e.txt", "modified": local_iso(5)},
        ],
    }
    assert [i["path"] for i in read_files(project(tmp_path), limit=2)["items"]] == ["a.py", "src/b.py"]


def test_files_vault_defaults_to_changed(tmp_path):
    touch(tmp_path, "notes/a.md", 1)
    touch(tmp_path, "b.md", 2)
    touch(tmp_path, ".obsidian/workspace.json", 0).write_text(
        json.dumps({"lastOpenFiles": ["b.md"]})
    )
    r = read_files(project(tmp_path, vault=True))
    assert r["label"] == "changed"
    assert [i["path"] for i in r["items"]] == ["notes/a.md", "b.md"]


def test_files_vault_opened_mode_uses_recently_opened(tmp_path):
    for i, rel in enumerate(["a.md", "b.md", "c.md", "d.md", "e.md", "f.md", "g.md"]):
        touch(tmp_path, rel, i + 1)
    touch(tmp_path, ".obsidian/workspace.json", 0).write_text(json.dumps({
        "lastOpenFiles": ["g.md", "gone.md", "../outside.md", 7, "c.md", "a.md", "f.md", "b.md", "d.md"]
    }))
    touch(tmp_path.parent, "outside.md", 0)
    r = read_files(project(tmp_path, vault=True, files_mode="opened"))
    assert r == {
        "kind": "files",
        "label": "opened",
        "items": [
            {"path": "g.md", "modified": local_iso(7)},
            {"path": "c.md", "modified": local_iso(3)},
            {"path": "a.md", "modified": local_iso(1)},
            {"path": "f.md", "modified": local_iso(6)},
            {"path": "b.md", "modified": local_iso(2)},
        ],
    }


def test_files_vault_opened_mode_without_workspace_json_falls_back_to_changed(tmp_path):
    touch(tmp_path, "a.md", 1)
    p = project(tmp_path, vault=True, files_mode="opened")
    r = read_files(p)
    assert r == {"kind": "files", "label": "changed", "items": [{"path": "a.md", "modified": local_iso(1)}]}
    touch(tmp_path, ".obsidian/workspace.json", 0).write_text("{not json")
    assert read_files(p)["label"] == "changed"
    (tmp_path / ".obsidian/workspace.json").write_text('{"lastOpenFiles": "a.md"}')
    assert read_files(p)["label"] == "changed"
    # opened mode is ignored outside vaults
    (tmp_path / ".obsidian/workspace.json").write_text('{"lastOpenFiles": ["a.md"]}')
    assert read_files(project(tmp_path, files_mode="opened"))["label"] == "changed"


LOG = """# Log

## [2026-12-01] ingest | First
some text
## [2026-12-05] query | Second
## not a match
## [2026-12-07] lint | Third
- ## [2026-12-08] ingest | Indented is not a match
## [2026-12-10] ingest |   Fourth <b>bold</b>
## [2026-12-11] ingest | {long}
"""


def test_log_returns_last_three_newest_first(tmp_path):
    (tmp_path / "log.md").write_text(LOG.replace("{long}", "y" * 200), encoding="utf-8")
    r = read_log(project(tmp_path, vault=True))
    assert r == {
        "kind": "log",
        "items": [
            {"date": "2026-12-11", "title": "y" * 120},
            {"date": "2026-12-10", "title": "Fourth <b>bold</b>"},
            {"date": "2026-12-07", "title": "Third"},
        ],
    }
    assert read_log(project(tmp_path, vault=True), limit=1)["items"] == [
        {"date": "2026-12-11", "title": "y" * 120}
    ]


def test_log_none_for_non_vault_or_missing_file(tmp_path):
    (tmp_path / "log.md").write_text(LOG, encoding="utf-8")
    assert read_log(project(tmp_path)) is None
    empty = tmp_path / "empty"
    empty.mkdir()
    assert read_log(project(empty, vault=True)) is None
    (empty / "log.md").write_text("# Log\n\nnothing here\n")
    assert read_log(project(empty, vault=True)) is None


def test_files_empty_project_returns_none(tmp_path):
    assert read_files(project(tmp_path)) is None
    touch(tmp_path, ".git/HEAD", 0)
    touch(tmp_path, "node_modules/x.js", 0)
    assert read_files(project(tmp_path)) is None
    assert read_files(project(tmp_path / "missing")) is None


def test_hidden_and_backup_file_names_are_skipped(tmp_path):
    touch(tmp_path, "kept.md", 3)
    touch(tmp_path, ".hidden.md", 1)
    touch(tmp_path, "notes.md~", 1)
    touch(tmp_path, "src/.DS_Store", 1)
    touch(tmp_path, "src/draft.txt~", 1)
    r = read_files(project(tmp_path))
    assert [i["path"] for i in r["items"]] == ["kept.md"]


def test_newest_log_entries_survive_a_log_over_the_read_limit(tmp_path):
    line = "## [2026-12-01] ingest | " + "x" * 80 + "\n"
    (tmp_path / "log.md").write_text(line * 12_000 + "## [2026-12-13] ingest | Newest\n")
    assert read_log(vault_project(tmp_path))["items"][0]["title"] == "Newest"


def test_file_paths_are_capped(tmp_path):
    deep = tmp_path / ("a" * 200) / ("b" * 200)
    deep.mkdir(parents=True)
    (deep / "f.md").write_text("x")
    assert len(read_files(vault_project(tmp_path))["items"][0]["path"]) <= 300


def vault_project(path):
    from glance.config import ProjectConfig
    return Project("p", "p", path, [path], ProjectConfig(path=path, vault=True), None, None)
