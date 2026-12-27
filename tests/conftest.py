import pytest


@pytest.fixture(autouse=True)
def no_real_agent_or_xdg_folders(monkeypatch):
    """Paths.default() must follow each test's HOME, not this machine's variables."""
    for var in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME", "CLAUDE_CONFIG_DIR", "CODEX_HOME",
                "PI_CODING_AGENT_DIR"):
        monkeypatch.delenv(var, raising=False)
