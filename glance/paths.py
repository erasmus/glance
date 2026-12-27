from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env_dir(name: str, fallback: Path) -> Path:
    """The folder an environment variable names; the fallback unless it is absolute."""
    value = os.environ.get(name, "")
    return Path(value) if value.startswith("/") else fallback


@dataclass(frozen=True)
class Paths:
    config: Path
    overrides: Path
    board: Path
    github_cache: Path
    status_dir: Path
    claude_dir: Path
    detail_dir: Path = None  # type: ignore[assignment]  # default: next to the board
    # The other agents' folders; None means that agent is not looked at.
    codex_dir: Path | None = None
    opencode_dir: Path | None = None
    pi_dir: Path | None = None

    def __post_init__(self) -> None:
        if self.detail_dir is None:
            object.__setattr__(self, "detail_dir", self.board.parent / "detail")

    @property
    def selection(self) -> Path:
        return self.board.parent / "selection.json"

    @classmethod
    def default(cls) -> "Paths":
        home = Path.home()
        config = _env_dir("XDG_CONFIG_HOME", home / ".config")
        state = _env_dir("XDG_STATE_HOME", home / ".local" / "state") / "glance"
        data = _env_dir("XDG_DATA_HOME", home / ".local" / "share")
        return cls(
            config=config / "glance" / "config.toml",
            overrides=state / "overrides.json",
            board=state / "board.json",
            github_cache=state / "github-cache.json",
            status_dir=data / "glance" / "status",
            claude_dir=_env_dir("CLAUDE_CONFIG_DIR", home / ".claude") / "projects",
            detail_dir=state / "detail",
            codex_dir=_env_dir("CODEX_HOME", home / ".codex"),
            opencode_dir=data / "opencode",
            pi_dir=_env_dir("PI_CODING_AGENT_DIR", home / ".pi" / "agent"),
        )
