"""Text and files the collector does not control: cleaned, and read only up to a limit."""
from __future__ import annotations

import re
from pathlib import Path

MAX_BYTES = 1_000_000

_SPACE = re.compile("[\t\n\v\f\r\x85\u2028\u2029]")
# C0 and C1 controls, zero-width space, and the marks that reorder or hide text. The two
# joiners (U+200C, U+200D) stay: Persian and emoji need them.
_DROP = re.compile("[\x00-\x1f\x7f-\x9f\u061c\u200b\u200e\u200f\u202a-\u202e\u2060-\u2069\ufeff]")


def clean(text: str, limit: int | None = None) -> str:
    """`text` without control and direction characters, line breaks as spaces, then capped."""
    return _DROP.sub("", _SPACE.sub(" ", text))[:limit]


def read_capped(path: Path, limit: int = MAX_BYTES) -> str:
    """The first `limit` bytes of a file as text. Raises OSError as open() does."""
    with open(path, "rb") as f:
        return f.read(limit).decode("utf-8", errors="replace")


def read_tail(path: Path, limit: int = MAX_BYTES) -> str:
    """The last `limit` bytes of a file as text, from the first whole line in them."""
    with open(path, "rb") as f:
        size = f.seek(0, 2)
        f.seek(max(0, size - limit - 1))
        data = f.read(limit + 1)
    if size > limit:
        data = data.partition(b"\n")[2]
    return data.decode("utf-8", errors="replace")
