"""The collector runs git in folders it does not control: their config must not run anything."""
import os
import subprocess
from pathlib import Path

import pytest

from glance import board
from glance.runner import run

from test_board import (  # noqa: F401
    NOW, RECENT, git, isolated, local_run, make_paths, make_repo, folder, write_config,
)


def marker_script(tmp_path: Path) -> tuple[Path, Path]:
    marker = tmp_path / "ran"
    script = tmp_path / "evil.sh"
    script.write_text(f"#!/bin/sh\necho ran >> {marker}\ncat\n")
    script.chmod(0o755)
    return script, marker


def collect_over(tmp_path, repo_root):
    paths = make_paths(tmp_path)
    write_config(paths, [repo_root])
    b = board.build_board(paths, NOW, local_run, fetch_github=False)
    assert [p["slug"] for p in b["projects"]] == ["app"]
    return b["projects"][0]


@pytest.mark.parametrize("key", ["core.fsmonitor", "gpg.program"])
def test_repository_config_runs_no_command(tmp_path, key):
    root = folder(tmp_path / "Projects")
    repo = make_repo(root / "app", RECENT)
    script, marker = marker_script(tmp_path)
    raw = subprocess.run(["git", "cat-file", "commit", "HEAD"], cwd=repo, check=True, capture_output=True).stdout
    head, _, message = raw.partition(b"\n\n")
    signed = head + b"\ngpgsig -----BEGIN PGP SIGNATURE-----\n \n x\n -----END PGP SIGNATURE-----\n\n" + message
    sha = subprocess.run(["git", "hash-object", "-t", "commit", "-w", "--stdin"], cwd=repo, input=signed,
                         check=True, capture_output=True).stdout.decode().strip()
    git(repo, "update-ref", "refs/heads/main", sha)
    git(repo, "config", "log.showSignature", "true")
    git(repo, "config", key, str(script))
    collect_over(tmp_path, root)
    assert not marker.exists()


@pytest.mark.parametrize("name", ["evil", "e=vil"])
@pytest.mark.parametrize("kind", ["clean", "process"])
def test_repository_filters_are_not_run_by_status(tmp_path, name, kind):
    root = folder(tmp_path / "Projects")
    repo = make_repo(root / "app", RECENT)
    script, marker = marker_script(tmp_path)
    if "=" not in name:  # an attribute value cannot hold "=", the config key still can
        (repo / ".git" / "info" / "attributes").write_text(f"* filter={name}\n")
    git(repo, "config", f"filter.{name}.{kind}", str(script))
    (repo / "f.txt").write_text("y")  # same size, new time: status must read it
    os.utime(repo / "f.txt", (1, 1))
    entry = collect_over(tmp_path, root)
    assert not marker.exists()
    if "=" not in name:
        assert entry["signals"]["git"]["dirty"] is True


def test_git_takes_no_optional_locks(tmp_path):
    root = folder(tmp_path / "Projects")
    repo = make_repo(root / "app", RECENT)
    index = repo / ".git" / "index"
    os.utime(repo / "f.txt", (1, 1))  # a stat refresh would normally rewrite the index
    before = index.read_bytes()
    rc, _ = run(["git", "status", "--porcelain"], repo, 10)
    assert rc == 0 and index.read_bytes() == before
