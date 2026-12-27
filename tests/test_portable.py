import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from glance import agents
from glance.board import run_cli
from glance.paths import Paths
from glance.runner import run

NOW = datetime.now().astimezone()


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    h.mkdir()
    for var in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME", "CLAUDE_CONFIG_DIR", "CODEX_HOME",
                "PI_CODING_AGENT_DIR"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", "/dev/null")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    return h


def repo(path: Path) -> Path:
    path.mkdir(parents=True)
    for args in (["init", "-q"], ["-c", "user.name=t", "-c", "user.email=t@x.invalid",
                                  "commit", "-q", "--allow-empty", "-m", "c"]):
        assert run(["git", *args], path, 10)[0] == 0
    return path


def cli(capsys, *argv):
    code = run_cli(list(argv), Paths.default(), NOW, run)
    return code, capsys.readouterr().out


def board():
    return json.loads(Paths.default().board.read_text())


def codex_db(home: Path, rows):
    (home / ".codex").mkdir(exist_ok=True)
    db = sqlite3.connect(home / ".codex" / "state_5.sqlite")
    db.execute("create table threads (cwd text, title text, name text, first_user_message text,"
               " preview text, updated_at integer)")
    db.executemany("insert into threads values (?,?,?,?,?,?)", rows)
    db.commit()
    db.close()


def test_paths_follow_xdg_and_agent_variables(home, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "c"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "s"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "cl"))
    p = Paths.default()
    assert p.config == tmp_path / "c" / "glance" / "config.toml"
    assert p.board == tmp_path / "s" / "glance" / "board.json"
    assert p.claude_dir == tmp_path / "cl" / "projects"


def test_codex_never_shows_a_prompt_as_a_title(home):
    work = home / "Work" / "a"
    work.mkdir(parents=True)
    ts = int(NOW.timestamp())
    codex_db(home, [(str(work), "secret prompt text", None, "secret prompt text and more", "secret", ts),
                    (str(work / "sub"), "x", "Named by me", "hello", "hello", ts - 5)])
    found = agents.sessions_for(Paths.default(), [work])
    assert [agents.describe(s)[0] for s in found] == [None, "Named by me"]


def test_opencode_and_pi_sessions_are_found(home):
    work = home / "Work" / "a"
    work.mkdir(parents=True)
    oc = home / ".local" / "share" / "opencode"
    oc.mkdir(parents=True)
    db = sqlite3.connect(oc / "opencode.db")
    db.execute("create table session (directory text, title text, time_updated integer, parent_id text)")
    ms = int(NOW.timestamp() * 1000)
    db.executemany("insert into session values (?,?,?,?)", [
        (str(work), "Fix the parser", ms, None), (str(work), "New session - 2026", ms - 1, None),
        (str(work), "a subagent", ms, "p")])
    db.commit()
    db.close()
    pi = home / ".pi" / "agent" / "sessions" / "--x--"
    pi.mkdir(parents=True)
    (pi / "1.jsonl").write_text(json.dumps({"type": "session", "cwd": str(work)}) + "\n"
                                + json.dumps({"type": "session_info", "name": "Pi work"}) + "\n")
    titles = {agents.describe(s)[0] for s in agents.sessions_for(Paths.default(), [work])}
    assert titles == {"Fix the parser", None, "Pi work"}


def test_a_broken_database_is_skipped(home):
    (home / ".codex").mkdir()
    (home / ".codex" / "state_5.sqlite").write_text("not a database")
    assert agents.sessions_for(Paths.default(), [home / "x"]) == []


def test_first_run_finds_projects_and_asks_for_setup(home, capsys):
    repo(home / "Work" / "tries" / "deep")
    repo(home / "dev" / "plain")
    elsewhere = repo(home / "stuff" / "from-agent")
    codex_db(home, [(str(elsewhere), "", None, "", "", int(NOW.timestamp()))])
    assert cli(capsys)[0] == 0
    b = board()
    assert b["setup"] is True
    assert {p["slug"] for p in b["projects"]} == {"deep", "plain", "from-agent"}


def test_first_run_with_nothing_at_all(home, capsys):
    assert cli(capsys)[0] == 0
    assert board()["setup"] is True and board()["projects"] == []
    listing = json.loads(cli(capsys, "candidates")[1])
    assert listing["projects"] == [] and "~/Work" in listing["searched"]


def test_an_existing_config_skips_setup_and_keeps_its_roots(home, capsys):
    cfg = home / ".config" / "glance" / "config.toml"
    cfg.parent.mkdir(parents=True)
    repo(home / "only" / "one")
    repo(home / "Work" / "other")
    cfg.write_text('roots = ["~/only"]\n')
    cli(capsys)
    assert board()["setup"] is False
    assert [p["slug"] for p in board()["projects"]] == ["one"]


def test_candidates_recommend_five_to_nine(home, capsys):
    for i in range(12):
        repo(home / "Work" / f"p{i:02}")
    listing = json.loads(cli(capsys, "candidates")[1])
    assert listing["recommended"] == 9 and listing["max"] == 9
    assert sum(p["recommended"] for p in listing["projects"]) == 9


def test_selection_is_what_the_board_shows(home, capsys):
    odd = repo(home / "far away" / "my 'ünï' project")
    a = repo(home / "Work" / "a")
    repo(home / "Work" / "b")
    assert cli(capsys, "select", "3", "0", "0", str(odd), str(a))[0] == 0
    b = board()
    assert b["setup"] is False
    assert {p["path"] for p in b["projects"]} == {str(odd), str(a)}
    assert not (home / ".config" / "glance" / "config.toml").exists()
    cli(capsys, "select", "3", "1", "0", str(odd), str(a))
    assert len(board()["projects"]) == 3
    a.rename(home / "gone")
    cli(capsys, "select", "2", "0", "0", str(odd))
    assert len(board()["projects"]) == 1


def test_select_unhides_and_rejects_bad_input(home, capsys):
    a = repo(home / "Work" / "a")
    cli(capsys, "hide", "a")
    cli(capsys, "select", "1", "0", "1", str(a))
    assert [p["slug"] for p in board()["projects"]] == ["a"]
    assert cli(capsys, "select", "10", "0", "0", str(a))[0] == 2
    assert cli(capsys, "select", "1", "0", "0", str(home / "nope"))[0] == 1
    assert "not a folder" in json.loads(cli(capsys, "candidates", "~/nope")[1])["error"]


def test_status_setup_previews_then_appends_once(home, capsys):
    (home / ".claude").mkdir()
    (home / ".claude" / "CLAUDE.md").write_text("mine\n")
    preview = json.loads(cli(capsys, "status-setup")[1])
    assert [f["path"] for f in preview["files"]] == ["~/.claude/CLAUDE.md"]
    assert (home / ".claude" / "CLAUDE.md").read_text() == "mine\n"
    cli(capsys, "status-setup", "apply")
    cli(capsys, "status-setup", "apply")
    text = (home / ".claude" / "CLAUDE.md").read_text()
    assert text.startswith("mine\n") and text.count("## Glance status files") == 1
