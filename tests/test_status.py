import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from glance.sources.status import read_status

TZ = timezone(timedelta(hours=1))
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=TZ)

FULL = """---
project: orbit
updated: 2026-12-13T10:40:00+01:00
---
## Status
Claim flow designed, forum not yet working.
Marketing waits on social previews.

## Open questions
- How do owners claim via website: file, header or DNS?
- Start without voting?

## Next steps
- Fix P0: disable email/password provider
- Social preview images
"""


def write(tmp_path: Path, text: str, slug: str = "p") -> Path:
    f = tmp_path / f"{slug}.md"
    f.write_text(text, encoding="utf-8")
    return f


def doc(updated: str, body: str = "## Status\nok\n") -> str:
    return f"---\nupdated: {updated}\n---\n{body}"


def test_parses_full_file(tmp_path):
    write(tmp_path, FULL)
    r = read_status(tmp_path, "p", NOW, None, None)
    assert r == {
        "kind": "status",
        "updated": "2026-12-13T10:40:00+01:00",
        "stale": False,
        "status": "Claim flow designed, forum not yet working. Marketing waits on social previews.",
        "questions": [
            "How do owners claim via website: file, header or DNS?",
            "Start without voting?",
        ],
        "next": ["Fix P0: disable email/password provider", "Social preview images"],
    }


def test_missing_file_returns_none(tmp_path):
    assert read_status(tmp_path, "nope", NOW, None, None) is None


def test_no_front_matter_uses_mtime(tmp_path):
    f = write(tmp_path, "## Status\nhello\n")
    ts = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc).timestamp()
    os.utime(f, (ts, ts))
    r = read_status(tmp_path, "p", NOW, None, None)
    got = datetime.fromisoformat(r["updated"])
    assert got.tzinfo is not None
    assert got == datetime.fromtimestamp(ts, tz=timezone.utc)
    assert r["status"] == "hello"


def test_missing_sections_still_returns_block(tmp_path):
    write(tmp_path, doc("2026-12-13T10:40:00+01:00", "## Status\nonly this\n"))
    r = read_status(tmp_path, "p", NOW, None, None)
    assert r["status"] == "only this"
    assert r["questions"] == []
    assert r["next"] == []


def test_empty_file_returns_none(tmp_path):
    write(tmp_path, "")
    assert read_status(tmp_path, "p", NOW, None, None) is None


def test_unreadable_file_returns_none(tmp_path):
    (tmp_path / "p.md").write_bytes(b"\xff\xfe\x00bad")
    assert read_status(tmp_path, "p", NOW, None, None) is None


def test_bounds(tmp_path):
    bullets = "\n".join("- " + "x" * 300 for _ in range(9))
    body = "## Status\n" + "y" * 1000 + "\n\n## Open questions\n" + bullets + "\n\n## Next steps\n" + bullets + "\n"
    write(tmp_path, doc("2026-12-13T10:40:00+01:00", body))
    r = read_status(tmp_path, "p", NOW, None, None)
    assert len(r["status"]) == 400
    assert r["questions"] == ["x" * 159 + "…"] * 5  # cut text says so
    assert r["next"] == ["x" * 159 + "…"] * 5


def test_details_keep_the_whole_item(tmp_path):
    body = "## Open questions\n- " + "q" * 390 + "\n## Next steps\n- (you) " + "n" * 300 + "\n"
    write(tmp_path, doc("2026-12-13T10:40:00+01:00", body))
    r = read_status(tmp_path, "p", NOW, None, None, whole=True)
    assert r["questions"] == ["q" * 390]
    assert r["next"] == ["(you) " + "n" * 300]


def test_items_that_say_none_are_dropped(tmp_path):
    body = "## Status\nok\n## Open questions\n- None.\n- none\n- None of the fonts load?\n## Next steps\n- None\n"
    write(tmp_path, doc("2026-12-13T10:40:00+01:00", body))
    r = read_status(tmp_path, "p", NOW, None, None)
    assert r["questions"] == ["None of the fonts load?"]
    assert r["next"] == []


def test_stale_when_commit_after_update(tmp_path):
    write(tmp_path, FULL)
    commit = datetime(2026, 12, 13, 11, 0, tzinfo=TZ)
    assert read_status(tmp_path, "p", NOW, commit, None)["stale"] is True


def test_stale_when_week_old_and_active_since(tmp_path):
    write(tmp_path, doc("2026-12-01T10:00:00+01:00"))
    act = datetime(2026, 12, 10, 10, 0, tzinfo=TZ)
    assert read_status(tmp_path, "p", NOW, None, act)["stale"] is True


def test_not_stale_when_week_old_and_idle(tmp_path):
    write(tmp_path, doc("2026-12-01T10:00:00+01:00"))
    act = datetime(2026, 11, 30, 10, 0, tzinfo=TZ)
    assert read_status(tmp_path, "p", NOW, None, act)["stale"] is False
    assert read_status(tmp_path, "p", NOW, None, None)["stale"] is False


def test_not_stale_when_fresh(tmp_path):
    write(tmp_path, FULL)
    commit = datetime(2026, 12, 13, 9, 0, tzinfo=TZ)
    act = datetime(2026, 12, 13, 10, 0, tzinfo=TZ)
    assert read_status(tmp_path, "p", NOW, commit, act)["stale"] is False


def test_naive_updated_treated_as_local(tmp_path):
    write(tmp_path, doc("2026-12-13T10:40:00"))
    r = read_status(tmp_path, "p", NOW, None, None)
    assert datetime.fromisoformat(r["updated"]).tzinfo is not None


def test_markup_is_passed_through_unchanged(tmp_path):
    tag = '<img src="https://example.invalid/x">'
    write(tmp_path, doc("2026-12-13T10:40:00+01:00", f"## Status\nok\n\n## Next steps\n- {tag}\n"))
    assert read_status(tmp_path, "p", NOW, None, None)["next"] == [tag]


def test_byte_order_mark_does_not_hide_front_matter(tmp_path):
    f = tmp_path / "p.md"
    f.write_bytes(b"\xef\xbb\xbf" + FULL.encode("utf-8"))
    r = read_status(tmp_path, "p", NOW, None, None)
    assert r is not None and r["updated"] == "2026-12-13T10:40:00+01:00"
    assert r["status"].startswith("Claim flow designed")
