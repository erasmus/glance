import os
import time
from datetime import datetime, timezone
from pathlib import Path

from glance.sources.wikimap import read_wikimap

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
OLD = NOW.timestamp() - 30 * 86400
FRESH = NOW.timestamp() - 86400


def vault(tmp_path, files, home=None, catalog=None):
    root = tmp_path / "vault"
    root.mkdir()
    for name, text in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        os.utime(p, (OLD, OLD))
    if home is not None:
        (root / "Home.md").write_text(home)
    if catalog is not None:
        (root / "index.md").write_text(catalog)
    return root


def read(root, map_name="Home.md", catalog="index.md"):
    return read_wikimap(root, map_name, catalog, NOW)


def by_name(result):
    return {a["name"]: a for a in result["areas"]}


PAGES = {f"wiki/{n}.md": "x" for n in ("a", "b", "c", "multi-word-page")}


def test_missing_map_file(tmp_path):
    r = read(vault(tmp_path, PAGES))
    assert r == {"missing": "Home.md", "missing_reason": "unreadable", "areas": [], "totals": []}


def test_missing_map_still_reads_catalog_totals(tmp_path):
    r = read(vault(tmp_path, PAGES, catalog="## Concepts\n- [[a]] — x\n- [[b]] — y\n## Empty\n"))
    assert r["missing"] == "Home.md" and r["areas"] == []
    assert r["totals"] == [{"type": "Concepts", "count": 2}]


def test_no_headings_gives_no_areas(tmp_path):
    r = read(vault(tmp_path, PAGES, home="# Home\n\nIntro [[a]]\n\n> [!tip]\n> [[b]]\n"))
    assert r["missing"] == "Home.md" and r["missing_reason"] == "empty" and r["areas"] == []


def test_headings_whose_links_resolve_nowhere_give_empty(tmp_path):
    r = read(vault(tmp_path, PAGES, home="## X\n- [[nowhere]]\n## Y\n"))
    assert r["missing"] == "Home.md" and r["missing_reason"] == "empty" and r["areas"] == []


def test_a_map_with_areas_has_no_missing_reason(tmp_path):
    r = read(vault(tmp_path, PAGES, home="## X\n- [[a]]\n"))
    assert r["missing"] is None and r["missing_reason"] == "" and len(r["areas"]) == 1


def test_front_matter_intro_and_callouts_belong_to_no_area(tmp_path):
    home = "---\ntitle: x\n## Fake\n- [[a]]\n---\n# Home\n[[b]]\n> [!tip] go\n> [[c]]\n---\n## Real\n- [[a]]\n"
    r = read(vault(tmp_path, PAGES, home=home))
    assert [a["name"] for a in r["areas"]] == ["Real"]
    assert [p["file"] for p in r["areas"][0]["pages"]] == ["wiki/a.md"]


def test_section_versus_area(tmp_path):
    home = (
        "## Research areas\n\n### One\nAbout one.\n- Hubs: [[wiki/a|A]] · [[wiki/b|B]]\n- [[wiki/c]]\n"
        "### Two\n- [[wiki/b]]\n\n"
        "## Projects and ideas\n- [[wiki/a|A]]: first\n- [[wiki/c|C]]: second\n"
    )
    r = by_name(read(vault(tmp_path, PAGES, home=home)))
    assert set(r) == {"One", "Two", "Projects and ideas"}
    assert r["One"]["section"] == "Research areas" and r["Two"]["section"] == "Research areas"
    assert r["Projects and ideas"]["section"] == ""
    assert "Research areas" not in r


def test_heading_without_links_is_not_an_area(tmp_path):
    home = "## Empty\nJust words.\n- no links\n## Full\n- [[a]]\n"
    assert [a["name"] for a in read(vault(tmp_path, PAGES, home=home))["areas"]] == ["Full"]


def test_unresolvable_links_do_not_make_an_area(tmp_path):
    home = "## Ghost\n- [[nowhere]]\n## Full\n- [[a]]\n"
    assert [a["name"] for a in read(vault(tmp_path, PAGES, home=home))["areas"]] == ["Full"]


def test_description_is_first_plain_line(tmp_path):
    home = "## X\n\n- [[a]]\n> [!note]\n---\n### sub\nThe description.\n- [[b]]\n"
    r = by_name(read(vault(tmp_path, PAGES, home=home)))
    assert r["X"]["description"] == ""
    assert r["sub"]["description"] == "The description."
    home = "## X\n\n> quote\n---\n  Plain words here.\n- [[a]]\nlater\n"
    other = tmp_path / "second"
    other.mkdir()
    assert by_name(read(vault(other, PAGES, home=home)))["X"]["description"] == "Plain words here."


def test_groups(tmp_path):
    home = (
        "## X\n- Hubs: [[a|A]] · [[b|B]]\n- [[c|C]]: some text\n- [[a#Sec|Sec]] and [[b]]\n"
        "- Hub for issues: [[multi-word-page#Sec|Sec]]\n"
    )
    pages = by_name(read(vault(tmp_path, PAGES, home=home)))["X"]["pages"]
    got = {p["file"]: (p["group"], p["label"]) for p in pages}
    assert got["wiki/b.md"] == ("Hubs", "B")  # first occurrence wins
    assert got["wiki/a.md"] == ("Hubs", "A")
    assert got["wiki/c.md"] == ("", "C")
    assert got["wiki/multi-word-page.md"] == ("Hub for issues", "Sec")
    assert len(pages) == 4


def test_label_defaults_and_heading_stripped(tmp_path):
    home = "## X\n- [[wiki/multi-word-page#Part two]]\n- [[wiki/a|Label, with: punctuation!]]\n- [[wiki/b|]]\n"
    pages = by_name(read(vault(tmp_path, PAGES, home=home)))["X"]["pages"]
    assert [p["label"] for p in pages] == ["multi word page", "Label, with: punctuation!", "b"]
    assert pages[0]["file"] == "wiki/multi-word-page.md"


def test_page_description_from_bullet_then_catalog(tmp_path):
    home = "## X\n- [[a|A]]: from the map\n- [[b|B]]\n- [[c|C]]\n"
    cat = "## Concepts\n- [[a]] — catalog a\n- [[b]] – catalog b\n- [[wiki/c]] - catalog c\n"
    pages = by_name(read(vault(tmp_path, PAGES, home=home, catalog=cat)))["X"]["pages"]
    assert [p["description"] for p in pages] == ["from the map", "catalog b", "catalog c"]


def test_basename_resolution_only_when_unique(tmp_path):
    files = {"one/dup.md": "x", "two/dup.md": "x", "deep/er/solo.md": "x"}
    home = "## X\n- [[dup]]\n- [[solo]]\n- [[wrong/dir/solo]]\n"
    pages = by_name(read(vault(tmp_path, files, home=home)))["X"]["pages"]
    assert [p["file"] for p in pages] == ["deep/er/solo.md"]


def test_exact_path_beats_basename(tmp_path):
    files = {"a.md": "x", "wiki/a.md": "x"}
    pages = by_name(read(vault(tmp_path, files, home="## X\n- [[wiki/a]]\n- [[a]]\n")))["X"]["pages"]
    assert [p["file"] for p in pages] == ["wiki/a.md", "a.md"]


def test_traversal_absolute_and_symlinks_are_dropped(tmp_path, monkeypatch):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.md").write_text("secret")
    (tmp_path / "up.md").write_text("x")
    root = vault(tmp_path, {"in.md": "x"})
    os.symlink(outside / "secret.md", root / "link.md")
    os.symlink(outside, root / "linkdir")
    home = (
        "## X\n- [[in]]\n- [[../up]]\n- [[../outside/secret]]\n- [[wiki/../../up]]\n"
        f"- [[{outside}/secret]]\n- [[/etc/passwd]]\n- [[link]]\n- [[linkdir/secret]]\n- [[secret]]\n"
    )
    (root / "Home.md").write_text(home)
    touched = []
    real_stat = os.stat

    def spy(path, *a, **k):
        if str(path).startswith(str(outside)) or str(path).startswith(str(tmp_path / "up")):
            touched.append(str(path))
        return real_stat(path, *a, **k)

    monkeypatch.setattr(os, "stat", spy)
    pages = by_name(read(root))["X"]["pages"]
    assert [p["file"] for p in pages] == ["in.md"]
    assert touched == []


def test_directory_is_not_a_page(tmp_path):
    root = vault(tmp_path, {"d.md/inner.md": "x"}, home="## X\n- [[d]]\n- [[inner]]\n")
    assert [p["file"] for p in by_name(read(root))["X"]["pages"]] == ["d.md/inner.md"]


def test_symlinked_map_outside_vault_is_missing(tmp_path):
    outside = tmp_path / "other.md"
    outside.write_text("## X\n- [[a]]\n")
    root = vault(tmp_path, PAGES)
    os.symlink(outside, root / "Home.md")
    r = read(root)
    assert r["missing"] == "Home.md" and r["missing_reason"] == "unreadable"


def test_caps(tmp_path):
    files = {f"p{i}.md": "x" for i in range(70)}
    home = "".join(f"## Area {i}\n- [[p{i}]]\n" for i in range(45))
    home += "## Big\n" + "".join(f"- [[p{i}]]\n" for i in range(70))
    r = read(vault(tmp_path, files, home=home))
    assert len(r["areas"]) == 40
    assert len(by_name(r)["Big"]["pages"]) == 60


def test_long_text_is_capped_at_200(tmp_path):
    home = "## " + "N" * 500 + "\n" + "w" * 500 + "\n- " + "G" * 500 + ": [[p1|" + "L" * 500 + "]]\n"
    area = read(vault(tmp_path, {"p1.md": "x"}, home=home))["areas"][0]
    page = area["pages"][0]
    assert len(area["name"]) == len(area["description"]) == 200
    assert len(page["label"]) == len(page["group"]) == 200


def test_weight_changed_week_and_ordering(tmp_path):
    files = {n: "x" for n in ("a.md", "b.md", "c.md", "d.md")}
    root = vault(tmp_path, files, home=(
        "## Zed\n- [[a]]\n- [[b]]\n"
        "## Alpha\n- [[a]]\n- [[b]]\n"
        "## Fresh\n- [[c]]\n"
        "## Big\n- [[a]]\n- [[b]]\n- [[c]]\n- [[d]]\n"
    ))
    os.utime(root / "c.md", (FRESH, FRESH))
    r = read(root)
    assert [(a["name"], a["pages"] and len(a["pages"]), a["changed_week"], a["weight"]) for a in r["areas"]] == [
        ("Big", 4, 1, 6), ("Fresh", 1, 1, 3), ("Alpha", 2, 0, 2), ("Zed", 2, 0, 2),
    ]
    assert set(r["areas"][0]) == {"id", "name", "section", "description", "weight", "changed_week", "pages"}
    page = r["areas"][0]["pages"][2]
    assert set(page) == {"label", "file", "description", "modified", "group"}
    assert datetime.fromisoformat(page["modified"]).timestamp() == FRESH


def test_duplicate_names_get_unique_ids(tmp_path):
    home = "## Same\n- [[a]]\n## Same\n- [[b]]\n## same!\n- [[c]]\n## ???\n- [[a]]\n## ???\n- [[b]]\n"
    ids = [a["id"] for a in read(vault(tmp_path, PAGES, home=home))["areas"]]
    assert len(ids) == 5 and len(set(ids)) == 5
    assert all(i and i == i.lower() for i in ids)


def test_non_utf8_and_missing_catalog_do_not_raise(tmp_path):
    root = vault(tmp_path, PAGES)
    (root / "Home.md").write_bytes(b"## Caf\xe9 \xff\n- [[a|A \xfe]]\n")
    (root / "index.md").write_bytes(b"## T\xff\n- [[a]] \xe9 x\n")
    r = read(root)
    assert r["missing"] is None and len(r["areas"]) == 1
    assert "�" in r["areas"][0]["name"]
    assert r["totals"][0]["count"] == 1


def test_map_is_capped_at_one_megabyte(tmp_path):
    root = vault(tmp_path, PAGES)
    (root / "Home.md").write_text("## X\n- [[a]]\n" + "z\n" * 600_000 + "## Late\n- [[b]]\n")
    assert [a["name"] for a in read(root)["areas"]] == ["X"]


def test_many_headings_are_fast_and_capped(tmp_path):
    root = vault(tmp_path, PAGES, home="".join(f"### H{i}\n- [[a]]\n" for i in range(5000)))
    start = time.monotonic()
    r = read(root)
    assert len(r["areas"]) == 40 and time.monotonic() - start < 2


def test_totals_from_catalog_sections_in_order(tmp_path):
    cat = "# Index\n- [[a]] — ignored top\n## Concepts\n- [[a]] — x\n- [[b]] - y\ntext\n## Sources\n- [[c]]\n"
    r = read(vault(tmp_path, PAGES, home="## X\n- [[a]]\n", catalog=cat))
    assert r["totals"] == [{"type": "Concepts", "count": 2}, {"type": "Sources", "count": 1}]


def test_hidden_folder_pages_are_not_basename_matched(tmp_path):
    root = vault(tmp_path, {".trash/gone.md": "x", "ok.md": "x"}, home="## X\n- [[gone]]\n- [[ok]]\n")
    assert [p["file"] for p in by_name(read(root))["X"]["pages"]] == ["ok.md"]


def test_fenced_code_is_ignored(tmp_path):
    home = "## X\n```\n## Fake\n- [[b]]\n```\n- [[a]]\n"
    r = read(vault(tmp_path, PAGES, home=home))
    assert [a["name"] for a in r["areas"]] == ["X"]
    assert [p["file"] for p in r["areas"][0]["pages"]] == ["wiki/a.md"]


def timed(root):
    start = time.monotonic()
    r = read(root)
    return r, time.monotonic() - start


def test_pathological_heading_lines_finish_quickly(tmp_path):
    for i, line in enumerate(["## a" + " " * 100_000 + "x", "## a" + "#" * 100_000 + "x",
                              "## " + " " * 1_000_000, "---" + " " * 100_000 + "x",
                              "- " + "[[" * 100_000, "- [[a|" + "b" * 100_000]):
        sub = tmp_path / str(i)
        sub.mkdir()
        _, took = timed(vault(sub, PAGES, home=line + "\n## Real\n- [[a]]\n", catalog=line + "\n"))
        assert took < 1, line[:10]


def test_overlong_lines_are_cut(tmp_path):
    home = "## X\n- [[a]] " + "z" * 20_000 + " [[b]]\n"
    pages = by_name(read(vault(tmp_path, PAGES, home=home)))["X"]["pages"]
    assert [p["file"] for p in pages] == ["wiki/a.md"]


def test_closing_hashes_only_after_a_space(tmp_path):
    home = "## C#\n- [[a]]\n## Closed ##\n- [[b]]\n### ###\n- [[c]]\n## F# ##\n- [[a]]\n"
    names = {a["name"] for a in read(vault(tmp_path, PAGES, home=home))["areas"]}
    assert names == {"C#", "Closed", "F#"}


def test_only_bullets_have_groups(tmp_path):
    home = "## X\nNote: see [[a]]\n- Hubs: [[b]]\n"
    pages = by_name(read(vault(tmp_path, PAGES, home=home)))["X"]["pages"]
    assert {p["file"]: p["group"] for p in pages} == {"wiki/a.md": "", "wiki/b.md": "Hubs"}


def test_map_has_its_own_resolve_budget(tmp_path):
    cat = "## C\n" + "".join(f"- [[nope{i}]]\n" for i in range(7000))
    r = read(vault(tmp_path, PAGES, home="## X\n- [[a]]\n", catalog=cat))
    assert [a["name"] for a in r["areas"]] == ["X"] and r["totals"] == [{"type": "C", "count": 7000}]
