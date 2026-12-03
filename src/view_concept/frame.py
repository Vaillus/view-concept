"""The section frame: the separate web page an HTML section runs in.

An HTML section (sections/<id>.html, see store.py) is not pasted into the page: the page
draws it in an <iframe> whose `sandbox` gives it an origin of its own, as claude.ai draws
an artifact. Its scripts run there, its styles apply only there, and neither it nor the
page can reach into the other. The separation is between the section and the page only:
the section may load from any site.

The page does not serve the section's file as it is: it adds a short head, which defines
the theme tokens (`tokens_css`), keeps the prose written straight in the body and the
figure captions to the page's text width, centred, adds the base style (static/frame.css:
the Markdown sections' size and line height, a type scale, data tables that scroll
sideways, and the component kit, classes such as .label, .panel or .tabs a section reuses
instead of inventing its own), and loads static/frame.js. The base style is a default:
each of its rules has zero specificity (:where()), so a section's own rule wins. The theme
tokens are the named colours of the page (--bg, --ink, --accent, --flag… of
terminal.css) and its light or dark mode: a frame is a separate web page, where the
page's names would mean nothing, so the head brings them, and the page tells the frame
which theme it is in, at load and at every change of theme. A section paints with
var(--ink) and matches the page without copying its palette. Where no page tells it, the
section takes the page's default theme: Catppuccin Latte in light mode, Tokyo Night in
dark mode. frame.js also tells the page the height of the section's content, which the
frame takes, and brings passages back across the separation: the reader's selection goes
to the page, which comments or asks on it as on a passage of a Markdown section; the
page sends the passages its comments and side threads quote, which frame.js highlights,
and a passage to reveal; a click on a side thread's passage goes to the page, which
opens that thread. The page also sends the words added since the highlight baseline,
found by comparing the file's visible text now and then, and the lexicon terms and
audited words, which frame.js underlines by painting over the words, never wrapping
them; the term under the pointer goes back to the page, which shows its tip. frame.js
typesets the `$…$` and `$$…$$` of the section's text with KaTeX, as the page does for a
Markdown section. The
published page and the vault note add the same head. Kept apart from the server so
publishing and exporting do not import FastAPI.

An inline edit opens one stretch of an explanation section: the text between two
figures, edited at once. A stretch is a run of prose elements standing side by side
(paragraphs, lists, headings, quotes), or the content of a box of the component kit that
holds text only (a callout, a panel, a side of a pair, a tab panel); a figure, a table, or
an element holding an `id` or an empty element (what a script finds and fills) is in
none (`stretches`). The page cannot find a stretch by its lines, so the server marks
each one on the copy it serves the frame, never in the file (`mark_document`):
`data-stretch="<n>"` on a box, a <div class="vc-stretch"> around a run. A save sends
the stretch's HTML as the frame serialized it, and the server writes it over the
stretch's range in the file (`replace_stretch`). The same copy carries a block mark on
each paragraph, item, heading and cell (`mark_blocks`: `data-block="<n>"`, counted in
document order outside scripts, styles and templates; a block a script draws has
none), which names the blocks that hold the writer's rewrite of an inline edit
(`marks_over`), sent to the frame with the changes for the rewrite highlight.
"""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from pathlib import Path

STATIC = Path(__file__).parent / "static"
# What the iframe of a section frame allows: scripts, and links that open a new tab.
# No allow-same-origin: the section gets an origin of its own, so it cannot reach the page.
SANDBOX = "allow-scripts allow-popups allow-popups-to-escape-sandbox allow-forms"

_HEAD = re.compile(r"<head\b[^>]*>", re.I)
_HTML = re.compile(r"<html\b[^>]*>", re.I)
_DOCTYPE = re.compile(r"^\s*<!doctype\b[^>]*>", re.I)


# The semantic layer of the omarchy skin: the first :root block of terminal.css.
_TOKENS_BLOCK = re.compile(r"^:root \{.*?^\}", re.M | re.S)

# The frame is wider than the page's text column, for the figures; the prose written
# straight in the body, and every figure caption, keeps that column's width and is
# centred on it, as the prose of a Markdown section. The centring is !important, since a
# section's own `p { margin: … }` would undo it; the width has no weight (:where()), so a
# section may widen its prose.
_PROSE_CSS = (
    "body > :where(p, ul, ol, blockquote, h3, h4), body > .vc-stretch > :where(p, ul, ol, "
    "blockquote, h3, h4), :where(figcaption) "
    "{ max-width: 78ch; margin-left: auto !important; margin-right: auto !important; }\n"
    # A stretch open for an inline edit: no focus ring, the text keeps its look.
    "[data-vc-editing] { outline: none; }\n"
)


def tokens_css() -> str:
    """The stylesheet of a frame head: the theme tokens, that is every theme's palette
    (themes.css) and the semantic names bound onto it (the :root block of terminal.css),
    without the skin's styles; the width of the section's prose; and the base style with
    its component kit (frame.css), last, every rule of it overridable by the section."""
    terminal = (STATIC / "terminal.css").read_text(encoding="utf-8")
    m = _TOKENS_BLOCK.search(terminal)
    if not m:
        raise RuntimeError("terminal.css has no :root block of theme tokens")
    themes = (STATIC / "themes.css").read_text(encoding="utf-8")
    base = (STATIC / "frame.css").read_text(encoding="utf-8")
    return themes + "\n" + m.group(0) + "\n" + _PROSE_CSS + base


def frame_js() -> str:
    return (STATIC / "frame.js").read_text(encoding="utf-8")


def inject(document: str, head: str) -> str:
    """`document` with `head` written at the start of its head: after <head>, else after
    <html>, else after the doctype, else at the very start. The section's own head comes
    after it, so the section can override what it sets."""
    for pattern in (_HEAD, _HTML, _DOCTYPE):
        m = pattern.search(document)
        if m:
            return document[: m.end()] + head + document[m.end() :]
    return head + document


class _VisibleText(HTMLParser):
    """Collects the text of a document outside its <script> and <style> elements."""

    HIDDEN = frozenset({"script", "style"})

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.HIDDEN:
            self.hidden += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in self.HIDDEN and self.hidden:
            self.hidden -= 1

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)


def visible_text(document: str) -> str:
    """The visible text of an HTML section: the words written in its file, outside its
    scripts and styles, whitespace collapsed. Text a script draws when the section runs
    does not count: the precedence check and the agents' context run without a browser."""
    parser = _VisibleText()
    parser.feed(document)
    parser.close()
    return " ".join(" ".join(parser.parts).split())


# ---- block marks: the blocks of an HTML section an inline edit opens ----

# The elements that are blocks: a paragraph, a list item, a heading, a table cell.
BLOCK_TAGS = frozenset({"p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "td", "th"})
# Elements whose content is no text of the section: neither marked nor a run.
_UNREAD = frozenset({"script", "style", "template"})
# Elements with no end tag.
_VOID = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source"}
    | {"track", "wbr", "param"}
)
# A start tag that closes an open <p>, as the browser does.
_CLOSES_P = frozenset(
    {"address", "article", "aside", "blockquote", "details", "dialog", "div", "dl", "dd"}
    | {"dt", "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4"}
    | {"h5", "h6", "header", "hgroup", "hr", "li", "main", "menu", "nav", "ol", "p", "pre"}
    | {"section", "table", "ul"}
)
# The elements a closing search stops at, by the tag that searches.
_STOPS = {
    "p": frozenset({"table", "td", "th", "button", "template", "caption"}),
    "li": frozenset({"ul", "ol", "table", "td", "th"}),
    "cell": frozenset({"table"}),
}


class Block:
    """Block n of an HTML section as its file holds it: its tag, where its start tag
    starts and where its name ends (the mark goes there), its content (from the end of its
    start tag to its end tag or its first nested block, `nested` when that is where it
    ends), and its runs of text, each as a raw range of the file, `top` for each run that
    is a child of the block itself (not inside a link or a styled word)."""

    def __init__(self, tag: str, start: int, open_end: int) -> None:
        self.tag = tag
        self.start = start
        self.name_end = start + 1 + len(tag)
        self.open_end = open_end
        self.content_end: int | None = None
        self.nested = False
        self.runs: list[list[int]] = []
        self.top: list[bool] = []


class _Blocks(HTMLParser):
    """Finds the blocks of a document in order, outside its scripts, styles and
    templates, closing the elements the browser closes without an end tag (a <p> before
    a block, a <li> before the next, a cell before the next cell or row)."""

    def __init__(self, document: str) -> None:
        super().__init__(convert_charrefs=True)
        self.size = len(document)
        self.starts = [0] + [i + 1 for i, ch in enumerate(document) if ch == "\n"]
        self.blocks: list[Block] = []
        # The open elements: tag, its block when it is one, where its start tag starts.
        self.stack: list[tuple[str, Block | None, int]] = []
        self.unread = 0
        # The run being read: its block, its start, whether it is a child of the block.
        self.run: tuple[Block, int, bool] | None = None

    def here(self) -> int:
        line, col = self.getpos()
        return self.starts[line - 1] + col

    def end_run(self, at: int) -> None:
        if self.run is not None:
            block, start, top = self.run
            if at > start:
                block.runs.append([start, at])
                block.top.append(top)
            self.run = None

    def pop_through(self, i: int, at: int) -> None:
        """Close the open elements from the top of the stack down to index i."""
        while len(self.stack) > i:
            _, block, _ = self.stack.pop()
            if block is not None and block.content_end is None:
                block.content_end = at

    def find(self, tags: frozenset[str] | set[str], stops: frozenset[str]) -> int | None:
        for i in range(len(self.stack) - 1, -1, -1):
            tag = self.stack[i][0]
            if tag in tags:
                return i
            if tag in stops:
                return None
        return None

    def implied_ends(self, tag: str, at: int) -> None:
        if tag in _CLOSES_P and (i := self.find({"p"}, _STOPS["p"])) is not None:
            self.pop_through(i, at)
        if tag == "li" and (i := self.find({"li"}, _STOPS["li"])) is not None:
            self.pop_through(i, at)
        if tag in ("td", "th") and (i := self.find({"td", "th"}, _STOPS["cell"])) is not None:
            self.pop_through(i, at)
        rows = ("tr", "tbody", "thead", "tfoot")
        if tag in rows and (i := self.find({"tr"}, _STOPS["cell"])) is not None:
            self.pop_through(i, at)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        at = self.here()
        self.end_run(at)
        if self.unread:
            self.unread += tag in _UNREAD
            return
        if tag in _UNREAD:
            self.unread = 1
            return
        self.implied_ends(tag, at)
        if tag in _VOID:
            return
        block = None
        if tag in BLOCK_TAGS:
            text = self.get_starttag_text() or ""
            block = Block(tag, at, at + len(text))
            # The first nested block ends the content of every block it is in, at the
            # start of that block's child that holds it.
            for i, (_, outer, _) in enumerate(self.stack):
                if outer is not None and outer.content_end is None:
                    outer.content_end = self.stack[i + 1][2] if i + 1 < len(self.stack) else at
                    outer.nested = True
            self.blocks.append(block)
        self.stack.append((tag, block, at))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.end_run(self.here())

    def handle_endtag(self, tag: str) -> None:
        at = self.here()
        self.end_run(at)
        if self.unread:
            self.unread -= tag in _UNREAD
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                self.pop_through(i, at)
                return

    def handle_data(self, data: str) -> None:
        if self.unread or self.run is not None:
            return  # a script's text, or the rest of the run being read
        # A block's runs stop at its first nested block: text after it is in no run.
        block = next((b for _, b, _ in reversed(self.stack) if b is not None), None)
        if block is not None and block.content_end is None:
            self.run = (block, self.here(), self.stack[-1][1] is block)

    def handle_comment(self, data: str) -> None:  # a comment node ends a text node
        self.end_run(self.here())

    handle_pi = unknown_decl = handle_comment

    def close(self) -> None:
        super().close()
        self.end_run(self.size)
        self.pop_through(0, self.size)


def _blocks(document: str) -> list[Block]:
    """The blocks of a document that hold written text: a block whose runs are empty or
    blank (an element the file holds empty, which a script may fill) is none."""
    parser = _Blocks(document)
    parser.feed(document)
    parser.close()
    return [
        b for b in parser.blocks if any(html.unescape(document[x:y]).strip() for x, y in b.runs)
    ]


def mark_blocks(document: str) -> str:
    """The document a section frame receives: `data-block="<n>"` (n = 1, 2, … in document
    order) written on the start tag of every paragraph, list item, heading and table cell
    outside its scripts, styles and templates that holds written text. The file never
    holds the marks: a block a script draws, or fills from empty, has none, and does not
    open."""
    out, last = [], 0
    for n, block in enumerate(_blocks(document), 1):
        out += [document[last : block.name_end], f' data-block="{n}"']
        last = block.name_end
    return "".join(out) + document[last:]


def marks_over(document: str, start: int, end: int) -> list[int]:
    """The block marks (counted as `mark_blocks` counts) of the blocks whose content
    overlaps characters start..end-1 of `document`: where a passage of the file shows in
    the frame."""
    return [
        n
        for n, b in enumerate(_blocks(document), 1)
        if b.open_end < end and start < (b.content_end or len(document))
    ]


# ---- stretches ----
# A stretch is the text an inline edit opens at once (see the module docstring): a run of
# prose elements standing side by side, or the content of a box of text.
PROSE_TAGS = frozenset({"p", "ul", "ol", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6"})
# The tags a stretch may hold: prose, the inline tags of running text, and <div> (the
# .label of a box).
TEXT_TAGS = PROSE_TAGS | frozenset(
    {"li", "b", "strong", "i", "em", "code", "a", "sup", "sub", "br", "span", "small"}
    | {"mark", "s", "del", "ins", "kbd", "abbr", "u", "q", "cite", "dfn", "var", "time", "div"}
)
# The boxes of the component kit (frame.css) that hold text: their content is a stretch.
BOX_CLASSES = frozenset({"callout", "panel", "before", "after", "tab-panel", "defaults"})
# Elements nothing inside of opens: a figure, a table, a form and what a script draws in.
_NO_STRETCH = frozenset(
    {"figure", "table", "svg", "canvas", "button", "select", "form", "nav", "details"}
    | {"script", "style", "template", "noscript", "iframe", "math", "pre"}
)


class _Node:
    """An element as the file holds it: where its start tag starts and ends, where its
    end tag starts and ends (both at the point it closes when it has none)."""

    def __init__(self, tag: str, attrs: dict[str, str], start: int, open_end: int) -> None:
        self.tag = tag
        self.attrs = attrs
        self.start = start
        self.name_end = start + 1 + len(tag)
        self.open_end = open_end
        self.close_start = open_end
        self.end = open_end
        self.explicit_end = False
        self.children: list[_Node | str] = []  # elements, and text as "t" (blank) or "T"


class _Tree(HTMLParser):
    """The element tree of a document with each element's raw range, closing the
    elements the browser closes without an end tag (a <p> before a block, a <li> before
    the next one)."""

    def __init__(self, document: str) -> None:
        super().__init__(convert_charrefs=True)
        self.document = document
        self.starts = [0] + [i + 1 for i, ch in enumerate(document) if ch == "\n"]
        self.root = _Node("#root", {}, 0, 0)
        self.stack: list[_Node] = [self.root]

    def here(self) -> int:
        line, col = self.getpos()
        return self.starts[line - 1] + col

    def close_to(self, i: int, at: int) -> None:
        while len(self.stack) > i:
            node = self.stack.pop()
            node.close_start = node.end = at

    def find(self, tags: set[str], stops: frozenset[str]) -> int | None:
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag in tags:
                return i
            if self.stack[i].tag in stops:
                return None
        return None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        at = self.here()
        if tag in _CLOSES_P and (i := self.find({"p"}, _STOPS["p"])) is not None:
            self.close_to(i, at)
        if tag == "li" and (i := self.find({"li"}, _STOPS["li"])) is not None:
            self.close_to(i, at)
        text = self.get_starttag_text() or ""
        node = _Node(tag, {k: v or "" for k, v in attrs}, at, at + len(text))
        self.stack[-1].children.append(node)
        if tag not in _VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        at = self.here()
        text = self.get_starttag_text() or ""
        node = _Node(tag, {k: v or "" for k, v in attrs}, at, at + len(text))
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag: str) -> None:
        at = self.here()
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                self.close_to(i + 1, at)
                node = self.stack.pop()
                gt = self.document.find(">", at)
                node.close_start, node.end = at, (gt + 1 if gt >= 0 else len(self.document))
                node.explicit_end = True
                return

    def handle_data(self, data: str) -> None:
        self.stack[-1].children.append("T" if data.strip() else "t")

    def handle_comment(self, data: str) -> None:
        self.stack[-1].children.append("T")  # a comment ends a run of prose

    def close(self) -> None:
        super().close()
        self.close_to(1, len(self.document))


def _has_text(node: _Node) -> bool:
    return any(c == "T" or (isinstance(c, _Node) and _has_text(c)) for c in node.children)


def _text_only(node: _Node) -> bool:
    """Whether an element holds written text and nothing a script could draw in: text
    tags only, no `id` (what a script finds an element by), no `on…` handler, and no
    element left empty (what a script fills)."""
    if node.tag not in TEXT_TAGS or "id" in node.attrs:
        return False
    if any(k.startswith("on") for k in node.attrs):
        return False
    if node.tag != "br" and not _has_text(node):
        return False
    return all(isinstance(c, str) or _text_only(c) for c in node.children)


def _is_box(node: _Node) -> bool:
    classes = set(node.attrs.get("class", "").split())
    return (
        bool(classes & BOX_CLASSES)
        and node.explicit_end
        and "id" not in node.attrs
        and _has_text(node)
        and all(isinstance(c, str) or _text_only(c) for c in node.children)
    )


class Stretch:
    """Stretch n of a document: a run of prose elements (`box` None: the raw range of its
    elements, which the frame's copy wraps in a <div>) or the content of a box of text
    (`box` the box: the raw range between its tags)."""

    def __init__(self, start: int, end: int, box: _Node | None = None) -> None:
        self.start = start
        self.end = end
        self.box = box


def stretches(document: str) -> list[Stretch]:
    """The stretches of a document in document order: every box of the component kit
    that holds text only, and every run of prose elements side by side holding text only
    (nothing between them but blank text), outside figures, tables and the other
    elements of _NO_STRETCH."""
    tree = _Tree(document)
    tree.feed(document)
    tree.close()
    found: list[Stretch] = []

    def visit(node: _Node) -> None:
        run: list[_Node] = []

        def end_run() -> None:
            if run:
                found.append(Stretch(run[0].start, run[-1].end))
                run.clear()

        for c in node.children:
            if c == "t":
                continue
            if isinstance(c, _Node) and c.tag in PROSE_TAGS and _text_only(c):
                run.append(c)
                continue
            end_run()
            if not isinstance(c, _Node) or c.tag in _NO_STRETCH:
                continue
            if _is_box(c):
                found.append(Stretch(c.open_end, c.close_start, c))
            else:
                visit(c)
        end_run()

    visit(tree.root)
    return found


def mark_document(document: str) -> str:
    """The document a section frame receives for an explanation section: its block marks
    (`mark_blocks`, which name the blocks of a rewrite highlight) and its stretch marks:
    `data-stretch="<n>"` on a box of text, and a <div class="vc-stretch"
    data-stretch="<n>"> around a run of prose. The file never holds them."""
    inserts: list[tuple[int, int, str]] = []
    for n, block in enumerate(_blocks(document), 1):
        inserts.append((block.name_end, 2, f' data-block="{n}"'))
    for n, s in enumerate(stretches(document), 1):
        if s.box is not None:
            inserts.append((s.box.name_end, 2, f' data-stretch="{n}"'))
        else:
            inserts.append((s.start, 1, f'<div class="vc-stretch" data-stretch="{n}">'))
            inserts.append((s.end, 0, "</div>"))
    out, last = [], 0
    for at, _, text in sorted(inserts, key=lambda i: (i[0], i[1])):
        out += [document[last:at], text]
        last = at
    return "".join(out) + document[last:]


def replace_stretch(document: str, n: int, new: str) -> tuple[str, str, str]:
    """`document` with stretch n (counted as `stretches` counts) replaced by `new`, HTML
    as the frame serialized the edited stretch. A blank `new` deletes it: a run with the
    blank line it stood on, a box whole. Returns (the new document, the raw text before,
    after)."""
    found = stretches(document)
    if not 1 <= n <= len(found):
        raise ValueError(f"there is no stretch {n}")
    s = found[n - 1]
    a, b = s.start, s.end
    if not visible_text(new).strip():
        new = ""
        if s.box is not None:
            a, b = s.box.start, s.box.end
        line_start = document.rfind("\n", 0, a) + 1
        line_end = document.find("\n", b)
        line_end = len(document) if line_end < 0 else line_end
        if not document[line_start:a].strip() and not document[b:line_end].strip():
            a, b = line_start, min(line_end + 1, len(document))
    return document[:a] + new + document[b:], document[a:b], new
