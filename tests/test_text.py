from glance.text import clean, read_capped, read_tail


def test_clean_drops_control_and_direction_characters():
    assert clean("a\x00b\x1b[31mc\x7f\x9bd") == "ab[31mcd"
    assert clean("safe\u202egnp.exe\u2066x\u2069\u200b\u200e\u200f\ufeff\u061c") == "safegnp.exex"


def test_clean_turns_line_breaks_and_tabs_into_spaces():
    assert clean("one\ntwo\tthree\u2028four") == "one two three four"


def test_clean_keeps_joiners_accents_emoji_and_lone_surrogates():
    for s in ("caf\u00e9 \U0001f468\u200d\U0001f469", "\u0645\u06cc\u200c\u062e", "x\udcff", "<b> & 100%"):
        assert clean(s) == s


def test_clean_caps_after_dropping():
    assert clean("\u200b" * 50 + "abcdef", 3) == "abc"


def test_read_capped_reads_no_more_than_the_limit(tmp_path):
    f = tmp_path / "f"
    f.write_text("x" * 100)
    assert read_capped(f, 10) == "x" * 10


def test_read_tail_starts_at_a_whole_line(tmp_path):
    f = tmp_path / "f"
    f.write_text("first line\nsecond line\nthird\n")
    assert read_tail(f, 10) == "third\n"
    assert read_tail(f, 1000) == "first line\nsecond line\nthird\n"
