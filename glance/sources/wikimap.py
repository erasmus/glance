"""An Obsidian vault's front-door note read as areas with pages, for the overlay's map.

Both notes are untrusted text. Links are resolved with `[[target]]` rules inside the vault only:
a link whose real path leaves the vault, or that is not a regular file, is dropped before
anything is read from it.
"""
from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path

from glance.sources.files import walk_names
from glance.text import clean

TEXT_MAX = 200
MAX_AREAS = 40
MAX_PAGES = 60
MAX_BYTES = 1_000_000
MAX_CANDIDATES = 400  # areas with a link that are looked at; the best MAX_AREAS are kept
MAX_RESOLVES = 6000  # distinct link targets looked up per read
MAX_LINE = 10_000  # longer lines are cut before anything is matched against them
WEEK = 7 * 86400

# Patterns only ever see one line of at most MAX_LINE characters (see `_lines`), and none of
# them has nested or overlapping quantifiers, so matching stays linear.
HEADING_PREFIX = re.compile(r"[ ]{0,3}(#{1,6})[ \t]+")
FENCE = re.compile(r"^\s*(```|~~~)")
RULE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$")
LINK = re.compile(r"\[\[([^\[\]|]+)(?:\|([^\[\]]*))?\]\]")
CATALOG_DASH = re.compile(r"\s*(?:—|–)\s*(.*)|\s+-\s+(.*)")


def _heading(line: str) -> tuple[int, str] | None:
    """(level, text) of an ATX heading line; closing hashes are dropped only after a space."""
    m = HEADING_PREFIX.match(line)
    if not m:
        return None
    rest = line[m.end():].strip()
    bare = rest.rstrip("#")
    if not bare:
        rest = ""
    elif len(bare) < len(rest) and bare[-1] in " \t":
        rest = bare.rstrip()
    return len(m.group(1)), rest


def _cap(text: str) -> str:
    return " ".join(clean(text).split())[:TEXT_MAX]


def _default_label(target: str) -> str:
    last = target.rsplit("/", 1)[-1]
    if last.lower().endswith(".md"):
        last = last[:-3]
    return last.replace("-", " ")


def _link_label(m: re.Match) -> str:
    label = (m.group(2) or "").strip()
    return label or _default_label(m.group(1).split("#", 1)[0].strip())


def _plain(text: str) -> str:
    return _cap(LINK.sub(_link_label, text))


def _read_capped(path: str) -> str | None:
    try:
        with open(path, "rb") as f:
            return f.read(MAX_BYTES).decode("utf-8", errors="replace")
    except OSError:
        return None


def _lines(text: str) -> list[str]:
    """Lines without the front matter and without fenced code."""
    lines = text.lstrip("﻿").splitlines()
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                lines = lines[i + 1:]
                break
    out, fenced = [], False
    for line in lines:
        line = line[:MAX_LINE]
        if FENCE.match(line):
            fenced = not fenced
        elif not fenced:
            out.append(line)
    return out


class Resolver:
    """Link targets to files inside one vault."""

    def __init__(self, vault: Path):
        self.vault = vault
        self.real = os.path.realpath(vault)
        self._index: dict[str, list[Path]] | None = None
        self._cache: dict[str, tuple[str, str] | None] = {}
        self._spent = 0

    def reset_budget(self) -> None:
        """Each note gets its own MAX_RESOLVES lookups."""
        self._spent = 0

    def inside(self, candidate: Path | str) -> str | None:
        """The real path of candidate when it is a regular file inside the vault."""
        real = os.path.realpath(candidate)
        if not Path(real).is_relative_to(self.real):
            return None  # never looked at beyond its link
        return real if os.path.isfile(real) else None

    @staticmethod
    def _parts(target: str) -> list[str] | None:
        target = re.split(r"[#^]", target, maxsplit=1)[0].strip()
        if not target or target.startswith("/") or "\x00" in target:
            return None
        parts = [p for p in target.split("/") if p not in ("", ".")]
        if not parts or ".." in parts:
            return None
        return parts

    def resolve(self, target: str) -> tuple[str, str] | None:
        """(path inside the vault with `/`, real path) or None."""
        if target in self._cache:
            return self._cache[target]
        found = None
        self._spent += 1
        parts = self._parts(target) if self._spent <= MAX_RESOLVES else None
        if parts:
            rel = "/".join(parts)
            if not rel.lower().endswith(".md"):
                rel += ".md"
            real = self.inside(self.vault / rel)
            if real:
                found = (rel, real)
            else:
                found = self._by_name(parts[-1])
        if self._spent <= MAX_RESOLVES:
            self._cache[target] = found
        return found

    def _by_name(self, name: str) -> tuple[str, str] | None:
        if self._index is None:
            self._index = {}
            for path in walk_names(self.vault):
                if path.suffix == ".md":
                    self._index.setdefault(path.stem, []).append(path)
        stem = name[:-3] if name.lower().endswith(".md") else name
        matches = self._index.get(stem, [])
        if len(matches) != 1:
            return None
        real = self.inside(matches[0])
        return (matches[0].relative_to(self.vault).as_posix(), real) if real else None


def _area_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "area"


def _split_areas(lines: list[str]) -> list[dict]:
    """Every `##` and `###` heading with the lines under it, up to the next heading of any
    level 1 to 3 (a `##`'s own lines are the ones before its first `###`)."""
    areas: list[dict] = []
    section = None
    current = None
    for line in lines:
        m = _heading(line)
        if m:
            level, name = m[0], _plain(m[1])
            if level == 1:
                section = current = None
            elif level == 2:
                section = name
                current = {"name": name, "section": "", "lines": []}
                areas.append(current)
            elif level == 3:
                current = {"name": name, "section": section or "", "lines": []}
                areas.append(current)
            continue  # deeper headings are just text under their area
        if current is not None:
            current["lines"].append(line)
    return [a for a in areas if a["name"]]


def _entries(area_lines: list[str]):
    """(description, [(group, inline description, target, label)]) of one area's lines."""
    description = ""
    links = []
    for line in area_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith(">") or RULE.match(line):
            continue
        b = BULLET.match(line)
        text = b.group(1) if b else line
        if not b and not description:
            description = _plain(line)
        group = ""
        head, colon, _ = text.partition(":")
        if b and colon and "[[" not in head:
            group = _cap(head)
        found = list(LINK.finditer(text))
        for n, m in enumerate(found):
            inline = ""
            rest = text[m.end():].lstrip()
            if n == 0 and b and not text[:m.start()].strip() and rest.startswith(":"):
                inline = _plain(rest[1:])
            links.append((group, inline, m.group(1), _link_label(m)))
    return description, links


def _catalog(res: Resolver, name: str) -> tuple[dict[str, str], list[dict]]:
    """(description by real path, totals per `##` section) of the catalog note."""
    descriptions: dict[str, str] = {}
    counts: dict[str, int] = {}
    real = _safe_name(res, name)
    text = _read_capped(real) if real else None
    if text is None:
        return descriptions, []
    kind = None
    for line in _lines(text):
        h = _heading(line)
        if h:
            level = h[0]
            if level == 1:
                kind = None
            elif level == 2:
                kind = _plain(h[1])
                counts.setdefault(kind, 0)
            continue
        b = BULLET.match(line)
        m = LINK.search(b.group(1)) if b else None
        if not m:
            continue
        if kind:
            counts[kind] += 1
        hit = res.resolve(m.group(1))
        d = CATALOG_DASH.match(b.group(1)[m.end():])
        if hit and d and hit[1] not in descriptions:
            descriptions[hit[1]] = _plain(d.group(1) or d.group(2) or "")
    return descriptions, [{"type": k, "count": n} for k, n in counts.items() if n]


def _safe_name(res: Resolver, name: str) -> str | None:
    parts = res._parts(name) if name else None
    return res.inside(res.vault / "/".join(parts)) if parts else None


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts).astimezone().isoformat()


def read_wikimap(vault: Path, map_name: str, catalog_name: str, now: datetime) -> dict:
    """`{missing, missing_reason, areas, totals}` of the detail contract; never raises on odd
    content. `missing` is the map file name when the map gives no areas, with `missing_reason`
    "unreadable" (absent, outside the vault, not a regular file, unreadable) or "empty" (read,
    but no area with a page); otherwise `missing` is None and `missing_reason` is ""."""
    res = Resolver(vault)
    descriptions, totals = _catalog(res, catalog_name)
    res.reset_budget()
    real = _safe_name(res, map_name)
    text = _read_capped(real) if real else None
    if text is None:
        return {"missing": map_name, "missing_reason": "unreadable", "areas": [], "totals": totals}

    week_ago = now.timestamp() - WEEK
    areas, used_ids = [], set()
    for raw in _split_areas(_lines(text)):
        if len(areas) >= MAX_CANDIDATES:
            break
        description, links = _entries(raw["lines"])
        pages, seen, changed = [], set(), 0
        for group, inline, target, label in links:
            if len(pages) >= MAX_PAGES:
                break
            hit = res.resolve(target)
            if hit is None or hit[0] in seen:
                continue
            try:
                modified = os.stat(hit[1]).st_mtime
            except OSError:
                continue
            seen.add(hit[0])
            changed += modified >= week_ago
            pages.append({
                "label": _cap(label), "file": hit[0],
                "description": inline or descriptions.get(hit[1], ""),
                "modified": _iso(modified), "group": group,
            })
        if not pages:
            continue
        base = ident = _area_slug(raw["name"])
        n = 1
        while ident in used_ids:
            n += 1
            ident = f"{base}-{n}"
        used_ids.add(ident)
        areas.append({
            "id": ident, "name": raw["name"], "section": raw["section"],
            "description": description, "weight": len(pages) + 2 * changed,
            "changed_week": changed, "pages": pages,
        })
    areas.sort(key=lambda a: (-a["weight"], a["name"], a["id"]))
    if not areas:
        return {"missing": map_name, "missing_reason": "empty", "areas": [], "totals": totals}
    return {"missing": None, "missing_reason": "", "areas": areas[:MAX_AREAS], "totals": totals}
