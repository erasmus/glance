"""The projects the user picked in the setup selector. Glance's own state, never the config file."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from glance.atomic import write_json
from glance.lock import locked
from glance.paths import Paths

MAX_COUNT = 9
RECOMMENDED_MIN = 5


@dataclass
class Selection:
    count: int
    projects: list[Path] = field(default_factory=list)
    fill: bool = False  # fill empty places with the most recent others
    github: bool = True


def load_selection(paths: Paths) -> Selection | None:
    try:
        data = json.loads(paths.selection.read_text())
        count = data["count"]
        projects = [Path(p) for p in data["projects"] if isinstance(p, str) and p.startswith("/")]
        if type(count) is not int:
            return None
        return Selection(max(1, min(MAX_COUNT, count)), projects,
                         data.get("fill") is True, data.get("github") is not False)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save_selection(paths: Paths, selection: Selection) -> None:
    with locked(paths.selection.parent):
        write_json({"version": 1, "count": selection.count, "projects": [str(p) for p in selection.projects],
                    "fill": selection.fill, "github": selection.github}, paths.selection)


def recommended(active: int, total: int) -> int:
    """Five to nine: as many as were recently active, within that, and no more than exist."""
    return min(total, max(RECOMMENDED_MIN, min(MAX_COUNT, active)))
