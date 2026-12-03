"""The page's copy of a Markdown section: each block's source span, each stretch (the
text between two figures) wrapped with its span, and the save of a stretch."""

from __future__ import annotations

import re

import pytest

from view_concept.render import blocks, md, render_page, replace_stretch, spans_over, stretches

SECTION = r"""## Thresholds ##

A **gate** sits before
  the transcriber.

- the silence ratio of a segment,
  measured on 20 ms frames
  - frames under -40 dB count as silent
- the threshold

> Silence is not noise:
> a quiet room still has a floor.

| silence gate | ratio or length |
|---|---|
| ratio \| x | length |

$$
r > 0.8
$$
"""


def test_each_block_carries_its_span():
    html, _ = render_page(SECTION)
    assert set(blocks(SECTION)) == {
        "L0-1",
        "L2-4",
        "L5-7",
        "L7-8",
        "L8-9",
        "L10-12",
        "C13:2-14",
        "C13:17-32",
        "C15:2-12",
        "C15:15-21",
    }
    assert blocks(SECTION)["L2-4"].text == "A **gate** sits before\nthe transcriber."
    assert '<h2 data-span="L0-1">' in html
    assert '<li data-span="L5-7">' in html  # a tight list: the <li> carries it
    assert '<td data-span="C15:2-12">' in html
    # A display maths block holds none.
    assert html.count("data-span") == len(blocks(SECTION))


def test_figures_cut_a_section_into_stretches():
    html, found = render_page(SECTION)
    # The table and the display formula are figures: the text before them is one stretch.
    assert found == {"L0-12": SECTION.split("\n\n| silence")[0]}
    assert found == stretches(SECTION)
    assert html.startswith('<div class="stretch" data-stretch="L0-12">\n<h2')
    assert html.index("</div>") < html.index("<table>")
    text = "One.\n\n```mermaid\ngraph\n```\n\nTwo.\n\n- a\n- b\n"
    assert stretches(text) == {"L0-1": "One.", "L6-10": "Two.\n\n- a\n- b"}


def test_the_marks_change_no_rendered_word():
    """The green highlight compares the rendered words of the page's copy with the shared
    renderer's: the span attributes and the stretch wrappers change none of them."""
    html, _ = render_page(SECTION)
    # A stretch holds no <div>: its wrapper ends at the first </div> after it opens.
    while (m := re.search(r'<div class="stretch" data-stretch="[^"]*">\n', html)) is not None:
        end = html.index("</div>\n", m.end())
        html = html[: m.start()] + html[m.end() : end] + html[end + len("</div>\n") :]
    assert re.sub(r' data-span="[^"]*"', "", html) == md.render(SECTION)


def test_a_loose_list_item_holds_its_first_paragraph():
    text = "1. one\n\n   two\n2. three\n"
    html, _ = render_page(text)
    assert set(blocks(text)) == {"L0-1", "L2-3", "L3-4"}
    assert '<li>\n<p data-span="L0-1">one</p>' in html


def test_a_stretch_save_replaces_its_lines_and_names_its_new_span():
    text = "# Gate\n\nOne.\n\n| a |\n|---|\n| x |\n\nEnd.\n"
    new, before, after, span = replace_stretch(text, "L0-3", "# Gate\n\nOne.\n\nTwo.\n")
    assert new == "# Gate\n\nOne.\n\nTwo.\n\n| a |\n|---|\n| x |\n\nEnd.\n"
    assert (before, after, span) == ("# Gate\n\nOne.", "# Gate\n\nOne.\n\nTwo.", "L0-5")
    with pytest.raises(KeyError):
        replace_stretch(text, "L0-2", "x")  # no stretch has those lines


def test_an_emptied_stretch_is_deleted_with_one_blank_line():
    text = "First.\n\n| a |\n|---|\n| x |\n\nEnd.\n"
    new, _, _, span = replace_stretch(text, "L6-7", "  ")
    assert (new, span) == ("First.\n\n| a |\n|---|\n| x |\n", "")
    assert replace_stretch(text, "L0-1", "")[0] == "| a |\n|---|\n| x |\n\nEnd.\n"


def test_a_passage_of_the_file_is_found_in_the_blocks_it_overlaps():
    text = "# Gate\n\n- one\n  - two\n\n| a | b |\n|---|---|\n| x | why |\n"
    at = text.index("why")
    assert spans_over(text, at, at + 3) == ["C7:6-9"]
    at = text.index("- one")
    assert spans_over(text, at, at + len("- one")) == ["L2-3"]
    assert spans_over(text, 0, len(text)) == list(blocks(text))
