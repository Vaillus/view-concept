"""Markdown rendering shared by the page (server.py) and the published page (publish.py),
so a section reads the same in both. Kept apart from the server so publishing does not
import FastAPI.

The page also renders its own copy of a Markdown section (`render_page`). Each stretch,
the text an inline edit opens at once, is wrapped in a <div class="stretch"
data-stretch="<span>">: a run of top-level blocks between two figures (a table, a code
block or a diagram, a display formula, raw HTML), its span `L<s>-<e>` its lines s..e-1;
a save writes the stretch's new Markdown over those lines (`replace_stretch`). Each
block (a paragraph, a list item, an ATX heading or a table cell) carries its source span
as `data-span`, which names the blocks of the writer's rewrite of an inline edit
(`spans_over`):

- `L<s>-<e>`: lines s..e-1 of the file (0-based, markdown-it's `map`), for a paragraph, a
  heading, a list item (the lines of its first paragraph only: a nested item is a block
  of its own) and a quoted paragraph;
- `C<line>:<a>-<b>`: a table cell, characters a..b-1 of its row's line, the cell's
  trimmed content between its two pipes.

The `<p>` of a paragraph carries it; in a tight list, where the paragraph has no `<p>`,
the `<li>` does. A block whose lines markdown-it read otherwise than as written (a tab
it expanded) gets no span. The published page keeps `md`, so its HTML carries no span
nor wrapper, and the green highlight, which compares rendered words, is the same with
or without them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from markdown_it import MarkdownIt
from markdown_it.token import Token
from mdit_py_plugins.dollarmath import dollarmath_plugin

md = (
    MarkdownIt("commonmark", {"html": True})
    .enable(["table", "strikethrough"])
    .use(dollarmath_plugin, double_inline=True)
)

# What a line's prefix may hold: indentation, the `>` of a quote, list markers.
_PREFIX = re.compile(r"[ \t>*+\-\d.)]*")
# The container prefix of a table row: the `>` of quotes and indentation.
_ROW_PREFIX = re.compile(r"(?:[ \t]*>)*[ \t]*")


@dataclass
class Block:
    """A block of a Markdown section, found in its file: its span, its text with its
    Markdown markers left out, and where its markers stand."""

    span: str
    text: str
    kind: str  # "lines" (a paragraph, a list item, a quote), "heading" or "cell"
    start: int  # its first line
    end: int  # one past its last line
    prefixes: list[str] = field(default_factory=list)  # each line's markers and indent
    suffix: str = ""  # a heading's closing `#`s and trailing spaces
    a: int = 0  # a cell's content: characters a..b-1 of line `start`
    b: int = 0


def _line_block(lines: list[str], start: int, end: int, content: str) -> Block | None:
    """A paragraph (alone, in a quote or in a list item) as lines start..end-1, its
    editable text taken from markdown-it's content: each line's text with its markers
    and indent left out."""
    parts = content.split("\n")
    if len(parts) != end - start:
        return None
    prefixes, texts = [], []
    for src, part in zip(lines[start:end], parts, strict=True):
        text = part.lstrip(" \t")
        kept, bare = text.rstrip(), src.rstrip()
        if not kept or not bare.endswith(kept):
            return None
        prefix = bare[: len(bare) - len(kept)]
        if not _PREFIX.fullmatch(prefix):
            return None
        prefixes.append(prefix)
        texts.append(text)
    texts[-1] = texts[-1].rstrip()
    return Block(f"L{start}-{end}", "\n".join(texts), "lines", start, end, prefixes)


def _heading_block(lines: list[str], start: int, content: str) -> Block | None:
    """An ATX heading's one line: its text between its `#`s and the closing ones. An
    empty heading's prefix (`#` alone) gains the space a heading's text needs after it."""
    line = lines[start]
    m = re.search(r"#{1,6}[ \t]*", line)
    if m is None or not _PREFIX.fullmatch(line[: m.start()]):
        return None
    k = m.end()
    if not line[k:].startswith(content):
        return None
    prefix = line[:k]
    if not prefix.endswith((" ", "\t")):
        prefix += " "
    return Block(
        f"L{start}-{start + 1}",
        content,
        "heading",
        start,
        start + 1,
        [prefix],
        suffix=line[k + len(content) :],
    )


def _cell_ranges(line: str) -> list[tuple[int, int]]:
    """The cells of a table row's line, each as the range of its raw text between two
    unescaped pipes, split as markdown-it splits it: a leading and a trailing pipe open
    and close the row."""
    lead = _ROW_PREFIX.match(line)
    start = lead.end() if lead else 0
    stop = len(line.rstrip())
    body = line[start:stop]
    cuts, escaped = [], False
    for i, ch in enumerate(body):
        if ch == "|" and not escaped:
            cuts.append(start + i)
        escaped = ch == "\\"
    bounds = [start - 1, *cuts, stop]
    ranges = [(bounds[i] + 1, bounds[i + 1]) for i in range(len(bounds) - 1)]
    if body.startswith("|"):
        ranges = ranges[1:]
    if cuts and cuts[-1] == stop - 1 and len(body) > 1:
        ranges = ranges[:-1]
    return ranges


def _cell_block(line: str, n: int, raw: tuple[int, int], content: str) -> Block | None:
    """A table cell: the trimmed raw text of its range, checked against markdown-it's
    content, where `\\|` reads `|`. An empty cell's span is the empty point one space
    past its opening pipe, so a save inserts there and keeps the padding."""
    a, b = raw
    seg = line[a:b]
    if seg.strip():
        a += len(seg) - len(seg.lstrip())
        b -= len(seg) - len(seg.rstrip())
    else:
        a = b = min(a + 1, b)
    text = line[a:b].replace("\\|", "|")
    if text != content:
        return None
    return Block(f"C{n}:{a}-{b}", text, "cell", n, n + 1, a=a, b=b)


def _annotate(text: str) -> tuple[list[Token], dict[str, Any], dict[str, Block]]:
    """The tokens of `text` with `data-span` set on each block's element, the env the
    renderer needs, and the blocks by span."""
    env: dict[str, Any] = {}
    tokens = md.parse(text, env)
    lines = text.split("\n")
    found: dict[str, Block] = {}
    row: tuple[int, list[tuple[int, int]]] | None = None
    cell = 0
    for i, tok in enumerate(tokens):
        block, target = None, tok
        if tok.type == "paragraph_open" and tok.map:
            block = _line_block(lines, tok.map[0], tok.map[1], tokens[i + 1].content)
            if tok.hidden:
                # A tight list's item: its <li> carries the span, when the paragraph opens it.
                target = tokens[i - 1]
                if target.type != "list_item_open":
                    block = None
        elif tok.type == "heading_open" and tok.map and tok.markup.startswith("#"):
            block = _heading_block(lines, tok.map[0], tokens[i + 1].content)
        elif tok.type == "tr_open" and tok.map:
            row, cell = (tok.map[0], _cell_ranges(lines[tok.map[0]])), 0
        elif tok.type in ("th_open", "td_open") and row is not None:
            n, ranges = row
            if cell < len(ranges):
                block = _cell_block(lines[n], n, ranges[cell], tokens[i + 1].content)
            cell += 1
        if block is not None:
            target.attrSet("data-span", block.span)
            found[block.span] = block
    return tokens, env, found


# The top-level blocks that are figures, which cut a section into stretches.
FIGURE_TOKENS = frozenset(
    {"table_open", "fence", "code_block", "math_block", "math_block_label", "html_block"}
)


def _top_blocks(tokens: list[Token]) -> list[tuple[int, int, bool]]:
    """The top-level blocks of a token stream: (first token, last token, is a figure)."""
    out, i = [], 0
    while i < len(tokens):
        tok, j = tokens[i], i
        if tok.nesting == 1:
            depth = 1
            while depth:
                j += 1
                depth += tokens[j].nesting
        out.append((i, j, tok.type in FIGURE_TOKENS))
        i = j + 1
    return out


def _stretch_groups(tokens: list[Token], lines: list[str]) -> list[tuple[int, int, int, int]]:
    """The stretches of a token stream: (first token, last token, first line, end line)
    of each run of top-level blocks that are no figure, the blank lines that end it (a
    list's map holds the blank line after it) left out."""
    groups: list[tuple[int, int, int, int]] = []
    run: list[tuple[int, int]] = []

    def close() -> None:
        first, last = run[0][0], run[-1][1]
        starts = [m for a, _ in run if (m := tokens[a].map)]
        if starts:
            a, b = starts[0][0], starts[-1][1]
            while b > a and not lines[b - 1].strip():
                b -= 1
            groups.append((first, last, a, b))
        run.clear()

    for a, b, figure in _top_blocks(tokens):
        if figure:
            if run:
                close()
        else:
            run.append((a, b))
    if run:
        close()
    return groups


def stretches(text: str) -> dict[str, str]:
    """The stretches of a Markdown section by span (`L<s>-<e>`, lines s..e-1): each run of
    top-level blocks between figures (a table, a code block or a diagram, a display
    formula, raw HTML), as its raw Markdown."""
    lines = text.split("\n")
    groups = _stretch_groups(md.parse(text), lines)
    return {f"L{s}-{e}": "\n".join(lines[s:e]) for _, _, s, e in groups}


def render_page(text: str) -> tuple[str, dict[str, str]]:
    """The page's copy of a Markdown section: its HTML with `data-span` on each block (the
    blocks a rewrite highlight names) and each stretch wrapped in a <div class="stretch"
    data-stretch="<span>">, and each stretch's raw Markdown by span."""
    tokens, env, _ = _annotate(text)
    lines = text.split("\n")
    texts: dict[str, str] = {}
    out: list[Token] = []
    at = 0
    for first, last, s, e in _stretch_groups(tokens, lines):
        span = f"L{s}-{e}"
        texts[span] = "\n".join(lines[s:e])
        opening, closing = Token("html_block", "", 0), Token("html_block", "", 0)
        opening.content = f'<div class="stretch" data-stretch="{span}">\n'
        closing.content = "</div>\n"
        out += [*tokens[at:first], opening, *tokens[first : last + 1], closing]
        at = last + 1
    out += tokens[at:]
    return md.renderer.render(out, md.options, env), texts


def replace_stretch(text: str, span: str, new: str) -> tuple[str, str, str, str]:
    """`text` with stretch `span` replaced by `new`, Markdown as the user left it; a blank
    `new` deletes the stretch with one blank line beside it. Refused with KeyError when
    `span` names no stretch of `text`. Returns (the new file, the raw text before, after,
    the stretch's new span)."""
    if span not in stretches(text):
        raise KeyError(span)
    s, e = (int(x) for x in span[1:].split("-"))
    lines = text.split("\n")
    before = "\n".join(lines[s:e])
    body = new.strip("\n")
    if not body.strip():
        del lines[s:e]
        if s < len(lines) and not lines[s].strip() and (s == 0 or not lines[s - 1].strip()):
            del lines[s]
        return "\n".join(lines), before, "", ""
    new_lines = body.split("\n")
    lines[s:e] = new_lines
    return "\n".join(lines), before, body, f"L{s}-{s + len(new_lines)}"


def blocks(text: str) -> dict[str, Block]:
    """The blocks of a Markdown section, by span."""
    return _annotate(text)[2]


def spans_over(text: str, start: int, end: int) -> list[str]:
    """The spans of the blocks of `text` whose source overlaps characters start..end-1 of
    it, in document order: where a passage of the file shows in the page's copy."""
    offsets = [0]
    for line in text.split("\n"):
        offsets.append(offsets[-1] + len(line) + 1)
    out = []
    for span, b in blocks(text).items():
        if b.kind == "cell":
            a, z = offsets[b.start] + b.a, offsets[b.start] + b.b
        else:
            a, z = offsets[b.start], offsets[b.end] - 1
        if a < end and start < z:
            out.append(span)
    return out
