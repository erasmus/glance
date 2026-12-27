from __future__ import annotations

import re
from datetime import datetime, timedelta
from pathlib import Path

from glance.text import clean, read_capped

STATUS_MAX = 400
ITEM_MAX = 160
ITEM_COUNT = 5
DETAIL_COUNT = 20
DETAIL_LINE_MAX = 400
STALE_AFTER = timedelta(days=7)

_HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$")
_NONE = re.compile(r"none\.?$", re.IGNORECASE)  # "- None." says the list is empty
_SECTIONS = {"status": "status", "open questions": "questions", "next steps": "next"}


def _split_front_matter(text: str) -> tuple[dict[str, str], list[str]]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, lines
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            meta = {}
            for line in lines[1:i]:
                key, sep, value = line.partition(":")
                if sep:
                    meta[key.strip().lower()] = value.strip().strip("\"'")
            return meta, lines[i + 1:]
    return {}, lines


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.astimezone()


def read_status(
    status_dir: Path,
    slug: str,
    now: datetime,
    last_commit: datetime | None,
    last_activity: datetime | None,
    whole: bool = False,
) -> dict | None:
    path = Path(status_dir) / f"{slug}.md"
    try:
        text = read_capped(path).removeprefix("\ufeff")  # an editor's byte order mark
        mtime = path.stat().st_mtime
    except (OSError, UnicodeError, ValueError):
        return None

    meta, body = _split_front_matter(text)
    updated = _parse_time(meta.get("updated"))
    if updated is None:
        try:
            updated = datetime.fromtimestamp(mtime).astimezone()
        except (OSError, OverflowError, ValueError):
            return None

    sections: dict[str, list[str]] = {"status": [], "questions": [], "next": []}
    current: str | None = None
    for line in body:
        m = _HEADING.match(line.strip())
        if m:
            current = _SECTIONS.get(m.group(1).strip().lower())
            continue
        if current is not None:
            sections[current].append(clean(line).strip())

    count = DETAIL_COUNT if whole else ITEM_COUNT
    if whole:  # the detail view shows every line of the section, not one joined string
        lines = [l[2:].strip() if l.startswith("- ") else l for l in sections["status"] if l]
        status = [l[:DETAIL_LINE_MAX].strip() for l in lines if l.strip()][:count]
    else:
        status = " ".join(l for l in sections["status"] if l)[:STATUS_MAX].strip()

    def bullets(lines: list[str]) -> list[str]:
        limit = DETAIL_LINE_MAX if whole else ITEM_MAX
        items = [l[2:].strip() for l in lines if l.startswith("- ")]
        items = [i if len(i) <= limit else i[:limit - 1].rstrip() + "…" for i in items]
        return [i for i in items if i and not _NONE.match(i)][:count]

    questions = bullets(sections["questions"])
    nxt = bullets(sections["next"])
    if not status and not questions and not nxt:
        return None

    stale = False
    try:
        if last_commit is not None and last_commit > updated:
            stale = True
        elif (
            now - updated > STALE_AFTER
            and last_activity is not None
            and last_activity > updated
        ):
            stale = True
    except TypeError:
        stale = False

    return {
        "kind": "status",
        "updated": updated.isoformat(),
        "stale": stale,
        "status": status,
        "questions": questions,
        "next": nxt,
    }
