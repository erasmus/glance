from __future__ import annotations

import os
import signal
import subprocess
from collections.abc import Callable
from pathlib import Path

# The folders git runs in are not ours: nothing their own config names may run, and a
# background read must never take the index lock from a git the user is running.
GIT_SAFE = ["-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-c", "log.showSignature=false"]

Run = Callable[[list[str], Path | None, float], tuple[int, str]]


def _kill_group(pgid: int) -> None:
    try:
        os.killpg(pgid, signal.SIGKILL)
    except OSError:
        pass  # the group is already gone


def run(argv: list[str], cwd: Path | None, timeout: float) -> tuple[int, str]:
    """Run a command without a shell; (-1, "") on timeout or when it cannot start.

    The command gets its own process group, which is killed whenever this returns
    or unwinds (timeout, SIGTERM turned into SystemExit), so no git or gh process
    outlives the collector. Every git command gets GIT_SAFE and takes no optional locks.
    """
    env = None
    if argv[:1] == ["git"]:
        argv = ["git", *GIT_SAFE, *argv[1:]]
        env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    try:
        proc = subprocess.Popen(
            argv,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            start_new_session=True,
        )
    except OSError:
        return -1, ""
    with proc:
        try:
            out, _ = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            return -1, ""
        finally:
            _kill_group(proc.pid)
        return proc.returncode, out
