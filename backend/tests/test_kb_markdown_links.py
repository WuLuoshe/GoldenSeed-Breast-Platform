from app.breast_kb.parsers import markdown


def test_balanced_link_destinations_do_not_enter_knowledge_text():
    source = "# [guide](https://example.org/a(b)/guide.pdf) next\n![figure](img(v2).png) [ref](doc)"
    assert list(markdown(source)) == [(True, "guide next"), (False, "figure ref")]


def test_escaped_parentheses_in_link_destinations():
    assert list(markdown(r"[one](a\)b) [two](c\(d)")) == [(False, "one two")]


def test_unclosed_link_preserves_source_and_prior_label():
    tail = "[unfinished](" + "(" * 20_000 + ")"
    assert list(markdown("[guide](doc) " + tail)) == [(False, "guide " + tail)]
