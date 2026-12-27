from pathlib import Path

import pytest

from glance.config import load_config, load_overrides, set_override, slug_for
from glance.paths import Paths


def make_paths(tmp_path: Path) -> Paths:
    return Paths(
        config=tmp_path / "config" / "config.toml",
        overrides=tmp_path / "state" / "overrides.json",
        board=tmp_path / "state" / "board.json",
        github_cache=tmp_path / "state" / "github-cache.json",
        status_dir=tmp_path / "share" / "status",
        claude_dir=tmp_path / "claude" / "projects",
    )


def write_config(paths: Paths, text: str) -> None:
    paths.config.parent.mkdir(parents=True, exist_ok=True)
    paths.config.write_text(text)


SAMPLE = """
limit = 5
window_days = 14
roots = ["~/Projects", "~/Games", "~/code", "~/code/acme"]

[[project]]
path = "~/Documents/vaults/notes"
name = "Wiki"
sources = ["log", "files"]
vault = true
files_mode = "changed"
pin = false
hide = false
open = ["xdg-terminal-exec", "--dir={path}"]
github = "acme/orbit"
labels = ["P0", "P1"]
"""


def test_missing_config_gives_defaults(tmp_path):
    cfg = load_config(make_paths(tmp_path))
    assert cfg.limit == 5
    assert cfg.window_days == 14
    home = Path.home()
    assert cfg.roots == [
        home / "Work",
        home / "Projects",
        home / "code",
        home / "src",
        home / "dev",
    ]
    assert cfg.projects == []


def test_reads_project_entries(tmp_path):
    paths = make_paths(tmp_path)
    write_config(paths, SAMPLE)
    cfg = load_config(paths)
    assert len(cfg.projects) == 1
    p = cfg.projects[0]
    assert p.path == Path.home() / "Documents/vaults/notes"
    assert p.name == "Wiki"
    assert p.vault is True
    assert p.sources == ["log", "files"]
    assert p.files_mode == "changed"
    assert p.labels == ["P0", "P1"]
    assert p.open == ["xdg-terminal-exec", "--dir={path}"]
    assert p.github == "acme/orbit"


def test_project_defaults_and_missing_path(tmp_path):
    paths = make_paths(tmp_path)
    write_config(
        paths,
        '[[project]]\nname = "nopath"\n[[project]]\npath = "/x/y"\nfiles_mode = "weird"\n',
    )
    cfg = load_config(paths)
    assert len(cfg.projects) == 1
    p = cfg.projects[0]
    assert (p.name, p.sources, p.pin, p.hide, p.open, p.github) == (
        None, None, False, False, None, None,
    )
    assert (p.labels, p.vault, p.files_mode) == ([], False, "changed")


def test_files_mode_opened(tmp_path):
    paths = make_paths(tmp_path)
    write_config(paths, '[[project]]\npath = "/x"\nfiles_mode = "opened"\n')
    assert load_config(paths).projects[0].files_mode == "opened"


@pytest.mark.parametrize("raw,expected", [(12, 9), (9, 9), (0, 1), (3, 3)])
def test_limit_is_clamped(tmp_path, raw, expected):
    paths = make_paths(tmp_path)
    write_config(paths, f"limit = {raw}\n")
    assert load_config(paths).limit == expected


def test_unknown_source_is_dropped(tmp_path):
    paths = make_paths(tmp_path)
    write_config(paths, '[[project]]\npath = "/x"\nsources = ["status", "bogus"]\n')
    assert load_config(paths).projects[0].sources == ["status"]


def test_invalid_toml_gives_defaults(tmp_path):
    paths = make_paths(tmp_path)
    write_config(paths, "this is = = not [toml")
    cfg = load_config(paths)
    assert (cfg.limit, cfg.window_days, cfg.projects) == (5, 14, [])


def test_slug_for():
    assert slug_for(Path("/home/u/code/acme/orbit")) == "orbit"
    assert slug_for(Path("/home/u/My Project_1")) == "my-project-1"


def test_overrides_apply_over_config(tmp_path):
    paths = make_paths(tmp_path)
    write_config(paths, '[[project]]\npath = "/home/u/code/acme/orbit"\n')
    set_override(paths, "orbit", "pin", True)
    set_override(paths, "ghost", "hide", True)
    cfg = load_config(paths)
    assert cfg.projects[0].pin is True
    assert cfg.projects[0].hide is False
    assert load_overrides(paths) == {
        "orbit": {"pin": True},
        "ghost": {"hide": True},
    }


def test_missing_or_invalid_overrides_give_empty(tmp_path):
    paths = make_paths(tmp_path)
    assert load_overrides(paths) == {}
    paths.overrides.parent.mkdir(parents=True)
    paths.overrides.write_text("{nope")
    assert load_overrides(paths) == {}


def test_set_override_rejects_other_keys(tmp_path):
    with pytest.raises(ValueError):
        set_override(make_paths(tmp_path), "x", "open", True)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ('"blue"', "blue"),
        ('"bright_cyan"', "bright_cyan"),
        ('"Blue"', None),
        ('"#ff0000"', None),
        ('"bright-cyan"', None),
        ('""', None),
        ('"a_very_long_colour_name"', None),  # 23 characters
        ('"abcdefghijklmnopqrst"', "abcdefghijklmnopqrst"),  # exactly 20
        ("3", None),
        ("true", None),
    ],
)
def test_project_color(tmp_path, raw, expected):
    paths = make_paths(tmp_path)
    write_config(paths, f'[[project]]\npath = "/x"\ncolor = {raw}\n')
    assert load_config(paths).projects[0].color == expected


def test_project_color_defaults_to_none(tmp_path):
    paths = make_paths(tmp_path)
    write_config(paths, '[[project]]\npath = "/x"\n')
    assert load_config(paths).projects[0].color is None


def test_invalid_toml_prints_one_line_with_position(tmp_path, capsys):
    paths = make_paths(tmp_path)
    write_config(paths, 'limit = 3\n[[project]]\npath = "/x"\nname = = "y"\n')
    cfg = load_config(paths)
    assert (cfg.limit, cfg.projects) == (5, [])
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1
    assert "glance" in err[0] and "line 4" in err[0] and str(paths.config) in err[0]


def test_missing_config_is_silent(tmp_path, capsys):
    load_config(make_paths(tmp_path))
    assert capsys.readouterr().err == ""


def test_unknown_source_prints_project_path_and_name(tmp_path, capsys):
    paths = make_paths(tmp_path)
    write_config(paths, '[[project]]\npath = "/x/app"\nsources = ["status", "bogus"]\n')
    assert load_config(paths).projects[0].sources == ["status"]
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1 and "/x/app" in err[0] and "bogus" in err[0]


def test_unknown_keys_print_one_line_each(tmp_path, capsys):
    paths = make_paths(tmp_path)
    write_config(paths, 'limt = 3\nroots = []\n[[project]]\npath = "/x/app"\ncolour = "blue"\n')
    cfg = load_config(paths)
    assert cfg.limit == 5 and cfg.projects[0].color is None
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 2
    assert any("limt" in line for line in err)
    assert any("colour" in line and "/x/app" in line for line in err)


def test_valid_config_prints_nothing(tmp_path, capsys):
    paths = make_paths(tmp_path)
    write_config(paths, SAMPLE + 'color = "blue"\n')
    load_config(paths)
    assert capsys.readouterr().err == ""


def test_slug_for_never_empty():
    import hashlib

    for path in ("/home/u/___", "/home/u/日本語", "/"):
        digest = hashlib.sha1(path.encode()).hexdigest()[:8]
        assert slug_for(Path(path)) == f"p-{digest}"
    assert slug_for(Path("/home/u/app")) == "app"


def test_set_override_writes_ascii_json_for_any_slug(tmp_path):
    paths = make_paths(tmp_path)
    set_override(paths, "bad\udcffslug", "hide", True)
    raw = paths.overrides.read_bytes()
    assert raw.isascii()
    assert load_overrides(paths) == {"bad\udcffslug": {"hide": True}}


def test_issues_is_a_valid_source(tmp_path, capsys):
    paths = make_paths(tmp_path)
    write_config(paths, '[[project]]\npath = "/x/app"\nsources = ["sessions", "issues"]\n')
    assert load_config(paths).projects[0].sources == ["sessions", "issues"]
    assert capsys.readouterr().err == ""


def test_issues_sort_defaults_to_recent(tmp_path):
    paths = make_paths(tmp_path)
    write_config(paths, '[[project]]\npath = "/x/app"\n')
    assert load_config(paths).projects[0].issues_sort == "recent"


@pytest.mark.parametrize("raw", ['"recent"', '"comments"'])
def test_issues_sort_accepts_recent_and_comments(tmp_path, capsys, raw):
    paths = make_paths(tmp_path)
    write_config(paths, f'[[project]]\npath = "/x/app"\nissues_sort = {raw}\n')
    assert load_config(paths).projects[0].issues_sort == raw.strip('"')
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("raw", ['"newest"', "3", "true", '["comments"]'])
def test_unknown_issues_sort_warns_once_and_falls_back_to_recent(tmp_path, capsys, raw):
    paths = make_paths(tmp_path)
    write_config(paths, f'[[project]]\npath = "/x/app"\nissues_sort = {raw}\n')
    assert load_config(paths).projects[0].issues_sort == "recent"
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1 and "/x/app" in err[0] and "issues_sort" in err[0]


def test_more_than_ten_labels_warns_once(tmp_path, capsys):
    paths = make_paths(tmp_path)
    names = ", ".join(f'"L{i}"' for i in range(12))
    write_config(paths, f'[[project]]\npath = "/x/app"\nlabels = [{names}]\n')
    assert len(load_config(paths).projects[0].labels) == 12  # kept; only the first ten are counted
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1 and "L10" in err[0] and "L11" in err[0] and "/x/app" in err[0]


def test_map_catalog_and_open_note_defaults(tmp_path, capsys):
    paths = make_paths(tmp_path)
    write_config(paths, '[[project]]\npath = "/x/wiki"\nvault = true\n')
    p = load_config(paths).projects[0]
    assert (p.map, p.catalog) == ("Home.md", "index.md")
    assert p.open_note == ["xdg-open", "obsidian://open?vault={vault}&file={file}"]
    assert capsys.readouterr().err == ""


def test_map_catalog_and_open_note_are_read(tmp_path, capsys):
    paths = make_paths(tmp_path)
    write_config(
        paths,
        '[[project]]\npath = "/x/wiki"\nmap = "Front.md"\ncatalog = "Notes/idx.md"\n'
        'open_note = ["obsidian", "{file}"]\n',
    )
    p = load_config(paths).projects[0]
    assert (p.map, p.catalog, p.open_note) == ("Front.md", "Notes/idx.md", ["obsidian", "{file}"])
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("raw", ['"xdg-open"', "[]", "[1, 2]", '["a", 2]', "true"])
def test_bad_open_note_warns_once_and_uses_the_default(tmp_path, capsys, raw):
    paths = make_paths(tmp_path)
    write_config(paths, f'[[project]]\npath = "/x/wiki"\nopen_note = {raw}\n')
    assert load_config(paths).projects[0].open_note == [
        "xdg-open", "obsidian://open?vault={vault}&file={file}"]
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1 and "/x/wiki" in err[0] and "open_note" in err[0]


@pytest.mark.parametrize("key", ["map", "catalog"])
@pytest.mark.parametrize("raw", ['""', "3", '["a"]'])
def test_bad_map_or_catalog_warns_once_and_uses_the_default(tmp_path, capsys, key, raw):
    paths = make_paths(tmp_path)
    write_config(paths, f'[[project]]\npath = "/x/wiki"\n{key} = {raw}\n')
    p = load_config(paths).projects[0]
    assert getattr(p, key) == {"map": "Home.md", "catalog": "index.md"}[key]
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1 and key in err[0]


def test_overrides_set_at_once_by_two_processes_are_all_kept(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    paths = make_paths(tmp_path)
    with ThreadPoolExecutor(16) as pool:
        list(pool.map(lambda i: set_override(paths, f"p{i}", "pin", True), range(60)))
    assert len(load_overrides(paths)) == 60
