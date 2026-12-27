"""Atomic JSON file writes shared by the board and the detail files."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


def write_json(data: object, path: Path) -> None:
    """Write data as JSON via a temp file in the same folder and an atomic rename.

    ASCII escapes keep a name that is not valid UTF-8 (a lone surrogate) from failing the write.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=True)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
