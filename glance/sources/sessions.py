from __future__ import annotations

from glance.agents import describe, sessions_for
from glance.discovery import Project
from glance.paths import Paths

SCAN_FACTOR = 4  # look at most limit * SCAN_FACTOR sessions to fill `limit` titled ones


def read_sessions(paths: Paths, project: Project, limit: int = 5) -> dict | None:
    items = []
    for session in sessions_for(paths, project.paths)[: limit * SCAN_FACTOR]:
        try:
            title, pr_url = describe(session)
        except OSError:
            continue
        if title is None:
            continue
        items.append({"title": title, "last_active": session.modified.isoformat(), "pr_url": pr_url})
        if len(items) >= limit:
            break
    return {"kind": "sessions", "items": items} if items else None
