"""The frame head's stylesheet: tokens_css() carries the theme tokens, the prose width
and the base style with its component kit, every base-style rule a default."""

from __future__ import annotations

import re

import pytest

from view_concept import frame

_COMMENT = re.compile(r"/\*.*?\*/", re.S)


def _base_selectors() -> list[str]:
    """The selector of each rule of the base style (static/frame.css)."""
    css = _COMMENT.sub("", (frame.STATIC / "frame.css").read_text(encoding="utf-8"))
    return [" ".join(s.split()) for s in re.findall(r"([^{}]+)\{", css)]


def _single_where(selector: str) -> bool:
    """Whether `selector` is one :where(...) group from start to end: zero specificity."""
    if not selector.startswith(":where("):
        return False
    depth = 0
    for i, ch in enumerate(selector):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i == len(selector) - 1
    return False


def test_tokens_css_carries_tokens_prose_width_and_base_style() -> None:
    css = frame.tokens_css()
    assert "--ink:" in css and "--om-" in css
    assert "max-width: 78ch" in css
    base = (frame.STATIC / "frame.css").read_text(encoding="utf-8")
    assert css.endswith(base)
    assert css.index("max-width: 78ch") < css.index(base)


def test_every_base_style_selector_has_zero_specificity() -> None:
    selectors = _base_selectors()
    assert selectors
    for selector in selectors:
        assert _single_where(selector), selector


def test_type_scale_variables_exist() -> None:
    css = frame.tokens_css()
    for name, size in (("--fs-body", "14px"), ("--fs-small", "12px"), ("--fs-label", "11px")):
        assert f"{name}: {size}" in css
    assert re.search(r":where\(body\)\s*\{[^}]*font-size: var\(--fs-body\)", css)
    assert re.search(r":where\(body\)\s*\{[^}]*line-height: 1\.64", css)
    assert re.search(r":where\(body\)\s*\{[^}]*font-family: var\(--mono\)", css)


def test_kit_classes_are_defined() -> None:
    selectors = " ".join(_base_selectors())
    kit = (".label", ".chip", ".panel", ".pair", ".steps", ".callout", ".defaults")
    tabs = (".tab-row", ".tab", '.tab[aria-selected="true"]', ".tab-panel[hidden]")
    for cls in kit + tabs:
        assert cls in selectors, cls


# ---- block marks and stretches ----

GATE = """<html><head><style>p { color: red }</style></head><body>
<h2>The gate</h2>
<p>A gate removes segments that are mostly <strong>silence</strong> &amp; noise.</p>
<ul><li>the ratio <em>r</em><ul><li>on 20 ms frames</li></ul> per segment</li><li>two
<li>three</ul>
<table><tr><td>a<td>b &lt; c</tr></table>
<template><p>kept for later</p></template>
<script>
chart.append(Object.assign(document.createElement("p"), {textContent: "<p>42</p>"}));
</script>
</body></html>"""


def test_block_marks_number_the_blocks_written_in_the_file():
    marked = frame.mark_blocks(GATE)
    assert re.sub(r' data-block="\d+"', "", marked) == GATE
    assert re.findall(r'<(\w+) data-block="(\d+)"', marked) == [
        ("h2", "1"),
        ("p", "2"),
        ("li", "3"),
        ("li", "4"),
        ("li", "5"),
        ("li", "6"),
        ("td", "7"),
        ("td", "8"),
    ]
    # The paragraph the script draws, and the template's, have none.
    assert "<p>kept for later</p>" in marked and '"<p>42</p>"' in marked


def test_an_element_the_file_holds_empty_gets_no_mark():
    doc = '<table><tr><td>a</td><td id="n">  </td><td></td></tr></table><p>b</p>'
    marked = frame.mark_blocks(doc)
    assert re.findall(r'<(\w+) data-block="(\d+)"', marked) == [("td", "1"), ("p", "2")]
    assert '<td id="n">  </td><td></td>' in marked


def test_a_passage_of_the_file_is_found_in_the_blocks_it_overlaps():
    doc = "<p>Fig</p><ul><li>A <em>gate</em>.<p>nested</p></li></ul>"
    at = doc.index("A <em>")
    assert frame.marks_over(doc, at, at + len("A <em>gate</em>.")) == [2]
    at = doc.index("nested")
    assert frame.marks_over(doc, at, at + 6) == [3]


STRETCHY = """<style>.x { color: red }</style>
<h2>The gate</h2>
<p>A gate <b>drops</b> segments.</p>
<ol class="steps"><li>Measure.</li><li>Drop.</li></ol>

<figure><div class="panel"><b id="v"></b><input type="range"></div>
<figcaption>Drawn by the script.</figcaption></figure>
<p>After the figure.</p>
<div class="callout"><div class="label">verdict</div><p>Keep it.</p></div>
<div class="panel"><span id="out"></span> filled by a script</div>
<script>document.getElementById("out").textContent = "42";</script>
"""


def test_figures_and_boxes_cut_an_html_section_into_stretches():
    found = frame.stretches(STRETCHY)
    texts = [STRETCHY[s.start : s.end] for s in found]
    assert texts == [
        "<h2>The gate</h2>\n<p>A gate <b>drops</b> segments.</p>\n"
        '<ol class="steps"><li>Measure.</li><li>Drop.</li></ol>',
        "<p>After the figure.</p>",
        '<div class="label">verdict</div><p>Keep it.</p>',  # a box of text: its content
    ]
    # The panel a script fills (an id, an empty element) is no stretch, nor the figure.
    assert [s.box is not None for s in found] == [False, False, True]


def test_the_frame_copy_wraps_a_run_and_marks_a_box():
    marked = frame.mark_document(STRETCHY)
    assert '<div class="vc-stretch" data-stretch="1"><h2 data-block="1">The gate</h2>' in marked
    assert "</ol></div>\n\n<figure>" in marked
    assert '<div data-stretch="3" class="callout"><div class="label">' in marked
    unmarked = re.sub(r' data-(block|stretch)="\d+"', "", marked)
    assert (
        re.sub(r'<div class="vc-stretch">|(?<=</ol>)</div>|(?<=figure.</p>)</div>', "", unmarked)
        == STRETCHY
    )


def test_a_stretch_save_replaces_its_html_and_a_blank_one_deletes_it():
    new, before, after = frame.replace_stretch(STRETCHY, 2, "<p>After the <i>figure</i>.</p>")
    assert (before, after) == ("<p>After the figure.</p>", "<p>After the <i>figure</i>.</p>")
    assert new == STRETCHY.replace(before, after)
    gone = frame.replace_stretch(STRETCHY, 3, "<p> </p>")[0]
    assert "callout" not in gone and '<p>After the figure.</p>\n<div class="panel">' in gone
    with pytest.raises(ValueError):
        frame.replace_stretch(STRETCHY, 4, "<p>x</p>")
