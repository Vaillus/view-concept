"""The local web server: serves the page, streams file changes, receives comment batches,
runs side threads, keeps the parameters file and runs the channel's requests."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import sys
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import channel, dictation, frame, gate, launch, metrics, publish, push, threads
from .render import md, render_page, spans_over
from .store import (
    BLOCKING_PINS,
    DOC_KEY,
    FACTS_KEY,
    MOVES_KEY,
    TRIAGE_KEY,
    DocConflict,
    EditConflict,
    InlineEditLocked,
    Session,
    SessionError,
    format_fact,
    format_move,
    format_triage,
    list_sessions,
)

STATIC = Path(__file__).parent / "static"
# The verdicts an item can get, by session workflow, each list in the review table's order:
# {key, meaning, tone, sends_to?}. The build-feature and triage-code skills read the same file.
VERDICTS: dict[str, list[dict[str, str]]] = yaml.safe_load(
    (Path(__file__).parent / "verdicts.yaml").read_text(encoding="utf-8")
)
# A session created before workflows existed was a feature or had no items.
LEGACY_WORKFLOW = "build-feature"

# How often the server looks for sessions that started waiting for the user (push.py).
NOTICE_EVERY = 5.0


async def _notice_loop() -> None:
    while True:
        await asyncio.sleep(NOTICE_EVERY)
        try:
            await asyncio.to_thread(push.check_and_send)
        except Exception as e:  # a bad session file or the network: try again next time
            print(f"view-concept: notices: {e}", file=sys.stderr)


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    task = asyncio.create_task(_notice_loop())
    try:
        yield
    finally:
        task.cancel()


# The pages and their scripts and styles are checked with the server at each load: with no
# such header a browser reuses its copy for a time it chooses, and a home-screen app
# keeps showing the page of before an update.
FRESH = {"Cache-Control": "no-cache"}


class FreshStaticFiles(StaticFiles):
    """The static files, each sent with `FRESH` (an unchanged file still costs only a
    304: the browser sends back the ETag it has)."""

    def file_response(self, *args: Any, **kwargs: Any) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers.update(FRESH)
        return response


app = FastAPI(title="view-concept", lifespan=lifespan)
app.mount("/static", FreshStaticFiles(directory=STATIC), name="static")


def get_session(slug: str) -> Session:
    try:
        s = Session(slug)
    except SessionError as e:
        raise HTTPException(400, str(e)) from e
    if not s.exists():
        raise HTTPException(404, f"no session {slug!r}")
    return s


@app.get("/api/health")
def health() -> dict[str, bool]:
    return {"ok": True}


@app.get("/")
def home() -> FileResponse:
    return FileResponse(STATIC / "home.html", headers=FRESH)


# The home-screen app: the page added to a phone's home screen opens from its own icon,
# full screen (no address bar, no toolbar), on the home page and its list of sessions.
# No offline copy: away from the server, the phone shows its own page for a site it
# cannot reach. The icon is « vc » in the accent colour on the default theme's background.
MANIFEST = {
    "name": "view-concept",
    "short_name": "view-concept",
    "start_url": "/",
    "scope": "/",
    "display": "standalone",
    "background_color": "#1a1b26",
    "theme_color": "#1a1b26",
    "icons": [
        {"src": "/static/icon-192.png", "sizes": "192x192", "type": "image/png"},
        {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png"},
        {"src": "/static/icon.svg", "sizes": "any", "type": "image/svg+xml"},
    ],
}


@app.get("/manifest.webmanifest")
def manifest() -> Response:
    return Response(json.dumps(MANIFEST), media_type="application/manifest+json")


# ---- the notice when the agent is done (push.py) ----


@app.get("/sw.js")
def service_worker() -> FileResponse:
    """The home-screen app's service worker: it receives the notices while the app is
    closed. Served from the root, so it covers every page."""
    return FileResponse(
        STATIC / "sw.js",
        media_type="text/javascript",
        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
    )


@app.get("/api/push/key")
def push_key() -> dict[str, str]:
    try:
        return {"key": push.public_key()}
    except push.PushError as e:
        raise HTTPException(503, str(e)) from e


@app.get("/api/dictation")
def dictation_state() -> dict[str, bool]:
    return {"enabled": dictation.enabled()}


@app.post("/api/dictation")
async def dictate(request: Request) -> dict[str, str]:
    """Transcribe a recording: the request's body is the audio, its Content-Type the
    container the browser recorded in."""
    if not dictation.enabled():
        raise HTTPException(503, f"dictation is off: {dictation.URL_ENV} is not set")
    audio = await request.body()
    if not audio:
        raise HTTPException(400, "empty recording")
    if len(audio) > dictation.MAX_BYTES:
        raise HTTPException(413, "recording too long")
    kind = request.headers.get("content-type", "")
    try:
        return {"text": await asyncio.to_thread(dictation.transcribe, audio, kind)}
    except dictation.DictationError as e:
        raise HTTPException(502, str(e)) from e


class UnsubscribeIn(BaseModel):
    endpoint: str


@app.post("/api/push/subscribe")
def push_subscribe(body: dict[str, Any]) -> dict[str, bool]:
    """Turn notices on for a phone: keep its subscription."""
    try:
        push.subscribe(body)
    except push.PushError as e:
        raise HTTPException(400, str(e)) from e
    return {"ok": True}


@app.post("/api/push/unsubscribe")
def push_unsubscribe(body: UnsubscribeIn) -> dict[str, bool]:
    push.unsubscribe(body.endpoint)
    return {"ok": True}


@app.get("/s/{slug}")
def session_page(slug: str) -> FileResponse:
    get_session(slug)
    return FileResponse(STATIC / "session.html", headers=FRESH)


@app.get("/api/sessions")
def sessions() -> list[dict[str, Any]]:
    return list_sessions()


# The open pages listening to the global event stream: one queue each, where `focus`
# puts the session to show.
_pages: set[asyncio.Queue[str]] = set()


@app.get("/api/events")
async def global_events(request: Request) -> StreamingResponse:
    """What every open page hears, whatever session it shows: `sessions` when the session
    list or the pending launches changed (the sidebar reloads them) and `focus` when a
    session should be shown."""
    queue: asyncio.Queue[str] = asyncio.Queue()
    _pages.add(queue)

    def snapshot() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        rows = list_sessions()
        return rows, launch.pending(rows)

    async def stream():
        try:
            last = await asyncio.to_thread(snapshot)
            yield "event: hello\ndata: {}\n\n"
            while not await request.is_disconnected():
                try:
                    slug = await asyncio.wait_for(queue.get(), 2)
                    yield f"event: focus\ndata: {json.dumps({'slug': slug})}\n\n"
                except TimeoutError:
                    rows = await asyncio.to_thread(snapshot)
                    yield "event: sessions\ndata: {}\n\n" if rows != last else ": ping\n\n"
                    last = rows
        finally:
            _pages.discard(queue)

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )


@app.post("/api/focus/{slug}")
async def focus(slug: str) -> dict[str, int]:
    """Show session `slug` in the open pages (the last one the user was on takes it).
    `pages` is how many were told: with none, `view-concept open` opens the browser."""
    get_session(slug)
    for queue in _pages:
        queue.put_nowait(slug)
    return {"pages": len(_pages)}


class LaunchIn(BaseModel):
    project: str = ""
    request: str
    skill: str = launch.SKILLS[0]
    worktree: str = ""
    # A handoff from another computer (launch.py): the repository by its remote, at the
    # branch and commit that computer pushed, and the conversation that led to the request.
    remote: str = ""
    branch: str = ""
    commit: str = ""
    transcript: str = ""


@app.get("/api/skills")
def skills() -> list[str]:
    return list(launch.SKILLS)


@app.post("/api/launch")
def launch_session(body: LaunchIn) -> dict[str, Any]:
    """Start a new agent session in a project: a terminal window opens there and starts
    Claude Code on the skill, in auto mode. From now until the agent opens the session,
    every page's sidebar shows it as a pending launch (launch.py). The page names the
    project by its folder; a handoff names it by `remote`, and the agent starts in this
    machine's clone of it, on `branch`; a view-concept launch may name neither, and runs
    in no repository."""
    try:
        if body.remote:
            folder = str(launch.checkout(launch.clone_for(body.remote), body.branch, body.commit))
        elif body.project:
            folder = body.project
        elif body.skill == "view-concept":
            folder = ""
        else:
            raise SessionError(f"{body.skill} works in a repository: name a project")
        transcript = launch.save_transcript(body.transcript) if body.transcript.strip() else None
        line = launch.command(body.skill, body.request, body.worktree, transcript)
        launch.open_terminal(folder or str(launch.workdir()), line)
    except SessionError as e:
        raise HTTPException(400, str(e)) from e
    pending = launch.add_pending(folder, body.request, body.skill)
    return {"command": line, "folder": folder, "launch": pending}


@app.post("/api/s/{slug}/resume")
def resume_session(slug: str) -> dict[str, str]:
    """« Resume agent »: start a new agent conversation on the session's skill, in a
    terminal window of this machine, for a session no agent listens to (launch.py)."""
    s = get_session(slug)
    try:
        if s.is_listening():
            raise SessionError("an agent already listens to this session")
        plan = s.read_plan()
        line = launch.resume_command(str(plan.get("workflow", "")), slug)
        folder = launch.resume_folder(str(plan.get("repo") or ""))
        launch.open_terminal(folder, line)
    except SessionError as e:
        raise HTTPException(400, str(e)) from e
    return {"command": line, "folder": folder}


@app.get("/api/launches")
def launches() -> dict[str, Any]:
    """The pending launches, and after how many seconds one reads « not started »."""
    return {"launches": launch.pending(list_sessions()), "pending_for": launch.PENDING_FOR}


@app.delete("/api/launches/{lid}")
def drop_launch(lid: str) -> dict[str, bool]:
    """× on a pending launch: it leaves every page's sidebar."""
    launch.remove_pending(lid)
    return {"ok": True}


@app.get("/api/s/{slug}")
def state(slug: str) -> dict[str, Any]:
    s = get_session(slug)
    try:
        plan = s.read_plan()
        sections = s.read_sections()
        html_sections = s.html_sections()
        editable = s.explanation_sections()
        audit = s.read_audit()
        comments = s.read_comments()
        status = s.shown_status()
        activity = s.last_activity()
        batch = s.batch_progress()
        changes = s.read_changes()
        implemented = s.implemented_through()
        unimplemented = [d["id"] for d in s.unimplemented_changes()]
        questions = s.read_questions()
        pins = s.read_pins()
        pin_tones = s.pin_tones()
        grilling = s.is_grilling()
        docs = s.read_docs()
        doc_texts = {DOC_KEY + p: t for p, t in docs.items() if t is not None}
        seen = s.read_seen({**sections, **doc_texts, **s.baseline_texts()})
        published = published_view(s)
        doc_tab = docs_view(s, docs, seen)
        edits = s.pending_edits()
        record = s.read_inline_edits()
    except SessionError as e:
        raise HTTPException(422, str(e)) from e
    # The hover text of a term: its developed `tip` when the agent wrote one, else the
    # one-line definition. Rendered here so it can carry emphasis, code and maths.
    for t in plan["lexicon"]:
        t["tip_html"] = md.renderInline(str(t.get("tip") or t.get("definition") or ""))
    return {
        "slug": slug,
        "plan": plan,
        "listening": s.is_listening(),
        "workflow": plan.get("workflow", ""),
        "status": status,
        "sections": {
            k: section_view(
                v,
                seen[k],
                html=k in html_sections,
                editable=k in editable,
                edits=[e for e in record if e.get("section") == k],
            )
            for k, v in sections.items()
        },
        # The last session file the agent wrote (the banner's quiet notice), and where the
        # last batch sent stands (the batch indicator: processing, or done once the
        # end-of-run record names it).
        "activity": activity,
        "batch": batch,
        # The pending inline edits, which the next batch carries: the batch box lists them.
        "edits": [{k: e[k] for k in ("id", "section", "after")} for e in edits],
        "audit": audit,
        "comments": comments,
        "changes": changes,
        # How far the code carries the model in a feature: the last change an
        # implementer took into account, and the changes logged after it.
        "implemented": implemented,
        "unimplemented": unimplemented,
        "questions": questions,
        # The pin file: every pin of the drawing, open and closed.
        "pins": pins,
        # The colour of each open pin's box and index line, and of each marked element.
        "pin_tones": pin_tones,
        # The kinds of pin the session's skill places, and the kinds that hold « End
        # scoping » back while open: the page labels and counts pins from these lists.
        "pin_kinds": list(s.pin_kinds()),
        "blocking_kinds": list(BLOCKING_PINS),
        "grilling": grilling,
        "verdicts": VERDICTS.get(plan.get("workflow") or LEGACY_WORKFLOW, []),
        "published": published,
        # The Doc tab: the doc set and each doc read from the worktree.
        "docs": doc_tab,
    }


def docs_view(s: Session, docs: dict[str, str | None], seen: dict[str, str]) -> dict[str, Any]:
    """The Doc tab as the page reads it: {set: [{path, reason, stale (how many of its
    stale passages are shown), minor? and diff? (a minor doc), failing? (a README's failure
    indicator), from? (the old path of a doc the code moved), facts (how many missing facts
    it has), pending (how many of them wait for the user's decision)}] in the write order,
    removed, views: {path: view}, stale (the stale passages shown), facts: {path: {text,
    list}}, triage, moves, reference (the reference model, or None)}. A doc's view is its
    section view (the file rendered as Markdown, `updated` against its highlight baseline
    `doc:<path>`) with `exists` and the base mark's input: `base_html`, the doc at the merge
    base rendered, read at its old path for a doc the code moved (None when it was not
    there, or when git cannot tell), and `new`, whether the branch created it. A doc
    missing from the worktree is `{exists: false}` only. A README's missing facts are
    `list`, each fact with `updated` (its line is not in the baseline `facts:<path>`: a new
    fact, or a changed state), and `text`, what « mark read » records. The concept triage,
    `triage`, is {text, list} the same way, against the baseline `triage:`, and so is each
    README's move plan, `moves`: {path: {text, list}}, against `moves:<path>`."""
    data = s.read_doc_set()
    listed = {d["path"] for d in data["docs"]}
    facts: dict[str, dict[str, Any]] = {}
    for path, entries in s.read_missing_facts().items():
        if path not in listed:
            continue
        text = "\n".join(map(format_fact, entries))
        old = set(seen.get(FACTS_KEY + path, text).splitlines())
        facts[path] = {
            "text": text,
            "list": [{**f, "updated": format_fact(f) not in old} for f in entries],
        }
    rows = s.read_triage()
    text = "\n".join(map(format_triage, rows))
    old = set(seen.get(TRIAGE_KEY, text).splitlines())
    triage = {
        "text": text,
        "list": [{**r, "updated": format_triage(r) not in old} for r in rows],
    }
    moves: dict[str, dict[str, Any]] = {}
    for path, entries in s.read_moves().items():
        if path not in listed:
            continue
        text = "\n".join(map(format_move, entries))
        old = set(seen.get(MOVES_KEY + path, text).splitlines())
        moves[path] = {
            "text": text,
            "list": [{**r, "updated": format_move(r) not in old} for r in entries],
        }
    commit = s.merge_base() if any(t is not None for t in docs.values()) else ""
    views: dict[str, dict[str, Any]] = {}
    for path, text in docs.items():
        if text is None:
            views[path] = {"exists": False}
            continue
        base = s.base_text(s.base_path(path), commit) if commit else None
        views[path] = {
            "exists": True,
            **section_view(text, seen.get(DOC_KEY + path, text)),
            "base_html": md.render(base) if base else None,
            "new": base == "",
        }
    stale = [
        {k: f.get(k, "") for k in ("id", "doc", "quote", "section", "note")}
        for f in s.shown_stale(docs)
    ]
    return {
        "set": [
            {
                "path": d["path"],
                "reason": d.get("reason", ""),
                "stale": sum(f["doc"] == d["path"] for f in stale),
                **{k: d[k] for k in ("minor", "diff", "failing", "from") if d.get(k)},
                "facts": len(facts.get(d["path"], {}).get("list", [])),
                "pending": sum(
                    f["state"] == "pending" for f in facts.get(d["path"], {}).get("list", [])
                ),
            }
            for d in data["docs"]
        ],
        "removed": data["removed"],
        "views": views,
        "stale": stale,
        "facts": facts,
        "triage": triage,
        "moves": moves,
        "reference": reference_view(s),
    }


def reference_view(s: Session) -> dict[str, Any] | None:
    """The reference model as the page reads it: {slug, title, url (its session's page),
    lexicon (each term with its hover text rendered, `tip_html`)}; None without one."""
    ref = s.reference_model()
    if ref is None:
        return None
    lexicon = [
        {**t, "tip_html": md.renderInline(str(t.get("tip") or t.get("definition") or ""))}
        for t in ref["lexicon"]
    ]
    return {**ref, "url": f"/s/{ref['slug']}", "lexicon": lexicon}


def published_view(s: Session) -> dict[str, Any] | None:
    """The publish record as the page reads it: {url, at, out_of_date}, None when the
    session is not published."""
    record = s.read_published()
    if not record:
        return None
    return {"url": record.get("url"), "at": record.get("at"), "out_of_date": s.is_out_of_date()}


@app.get("/api/s/{slug}/published")
def published_record(slug: str) -> dict[str, Any]:
    """The publish record alone, {published: {url, at, out_of_date} | None}: the page
    reloads it when the parameters file changes."""
    return {"published": published_view(get_session(slug))}


def section_view(
    text: str,
    seen: str,
    html: bool = False,
    editable: bool = False,
    edits: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """A section as the page renders it. An updated section (its text differs from its
    highlight baseline, the text at the last batch or « mark read ») also carries the
    HTML of the baseline, which the page diffs against to highlight what changed.

    An HTML section is drawn in a section frame, which loads its file from the server
    (`section_document`): its view carries no rendered HTML but `version`, a hash of its
    text, so the page reloads the frame only when the file changed. An updated one
    carries its baseline file as `seen`: the page compares the visible text of both and
    sends the frame the passages added (the changes frame message).

    An explanation section (`editable`) opens for an inline edit: a Markdown one's `html`
    is the page's copy (`render_page`), each block carrying its source span, and `blocks`
    gives each span's editable text. A doc, the drawing and a refactor section carry none.
    `seen_html` keeps the shared renderer: the green highlight compares rendered words,
    which the spans do not change.

    An explanation section also carries `rewrites`, the writer's rewrites of your inline
    edits the page shows on them (`rewrites_shown`, from `edits`, the section's entries
    of the edit record)."""
    if html:
        version = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
        view = {"md": text, "kind": "html", "version": version, "updated": text != seen}
        if view["updated"]:
            view["seen"] = seen
        if editable:
            view["rewrites"] = rewrites_shown(text, seen, edits or [], html=True)
        return view
    page, stretches = render_page(text) if editable else (md.render(text), {})
    view: dict[str, Any] = {"md": text, "html": page, "updated": text != seen}
    if editable:
        view["stretches"] = stretches
        view["rewrites"] = rewrites_shown(text, seen, edits or [])
    if view["updated"]:
        view["seen_html"] = md.render(seen)
    return view


def _find_near(text: str, part: str, near: int | None) -> int:
    """Where `part` starts in `text`, the occurrence nearest to `near` when it is given;
    -1 when `text` does not hold it."""
    found, i = -1, text.find(part)
    while i >= 0:
        if near is None:
            return i
        if found < 0 or abs(i - near) < abs(found - near):
            found = i
        i = text.find(part, i + 1)
    return found


def rewrites_shown(
    text: str, seen: str, edits: list[dict[str, Any]], html: bool = False
) -> list[dict[str, Any]]:
    """The rewrite highlight of a section: for each of its inline edits the writer
    rewrote, its last rewrite, shown while the section's file holds the rewrite's text
    and its highlight baseline (`seen`) does not (« mark read », opening a block of the
    section or the next « Send » ends it). Each one gives the edit's `id`, the rewrite's
    `reason` and `batch`, the blocks that hold its text, and your text to diff its words
    against: in a Markdown section the spans of the blocks (`spans`) and your after
    rendered (`after_html`); in an HTML section the block marks (`marks`, as the frame's
    `data-block`) and your after as the file held it (`after`, a block's content with
    its inline tags)."""
    out: list[dict[str, Any]] = []
    for e in edits:
        rewrites = e.get("rewrites") or []
        if not rewrites:
            continue
        last = rewrites[-1]
        new = str(last.get("text") or "")
        if not new.strip() or new in seen:
            continue
        at = _find_near(text, new, e.get("offset"))
        if at < 0:
            continue
        shown: dict[str, Any] = {
            "id": e.get("id", ""),
            "reason": str(last.get("reason") or ""),
            "batch": str(last.get("batch") or ""),
        }
        after = str(e.get("after") or "")
        if html:
            shown["marks"] = frame.marks_over(text, at, at + len(new))
            shown["after"] = after
        else:
            shown["spans"] = spans_over(text, at, at + len(new))
            shown["after_html"] = md.render(after)
        out.append(shown)
    return out


# The head the page writes into an HTML section: its theme tokens, then frame.js.
FRAME_HEAD = (
    '<link rel="stylesheet" href="/frame/tokens.css"><script src="/static/frame.js"></script>'
)


# Sent with a section frame's document and its media files: the frame's sandbox flags as
# a header, so the browser gives them an origin of their own wherever they are opened
# (a new tab, their address), not only inside the page's <iframe>.
FRAME_SANDBOX_HEADER = {"Content-Security-Policy": f"sandbox {frame.SANDBOX}"}


@app.get("/frame/tokens.css")
def frame_tokens() -> Response:
    """The theme tokens of a section frame (frame.py)."""
    return Response(frame.tokens_css(), media_type="text/css")


@app.get("/s/{slug}/sections/{name}")
def section_document(slug: str, name: str) -> HTMLResponse:
    """The document a section frame loads: the HTML section's file, with the frame's head
    (frame.py) written in. Its relative addresses resolve against /s/<slug>/sections/.
    An explanation section's blocks also get their block marks (`frame.mark_blocks`),
    written on the served copy only: the drawing and a refactor section open nothing."""
    s = get_session(slug)
    sid = name.removesuffix(".html")
    if not name.endswith(".html") or sid not in s.html_sections():
        raise HTTPException(404, f"no HTML section {name!r}")
    text = s.section_files()[sid].read_text(encoding="utf-8")
    if sid in s.explanation_sections():
        text = frame.mark_document(text)
    return HTMLResponse(
        frame.inject(text, FRAME_HEAD),
        headers={"Cache-Control": "no-store", **FRAME_SANDBOX_HEADER},
    )


class SeenIn(BaseModel):
    sections: dict[str, str]


@app.post("/api/s/{slug}/seen")
def mark_seen(slug: str, body: SeenIn) -> dict[str, bool]:
    """Mark sections as read (set their highlight baseline): the body carries the
    markdown the page showed, so a rewrite that arrived meanwhile stays highlighted."""
    get_session(slug).mark_seen(body.sections)
    return {"ok": True}


class DocIn(BaseModel):
    path: str
    md: str
    # The text the edit started from: the doc must still hold it.
    base: str


@app.post("/api/s/{slug}/doc")
def write_doc(slug: str, body: DocIn) -> dict[str, bool]:
    """Write a doc of the doc set, edited by hand in the Doc tab. 409 when the file changed
    since the edit started."""
    try:
        get_session(slug).write_doc(body.path, body.md, body.base)
    except DocConflict as e:
        raise HTTPException(409, str(e)) from e
    except SessionError as e:
        raise HTTPException(400, str(e)) from e
    return {"ok": True}


class EditIn(BaseModel):
    section: str
    # The section's whole file as the stretch opened: the file must still hold it.
    base: str
    # The stretch (the text between two figures): its span in a Markdown section, its
    # number in an HTML section.
    stretch: str
    # Its new text: Markdown, or HTML as the frame serialized it; blank deletes it.
    text: str


@app.post("/api/s/{slug}/edit")
def save_inline_edit(slug: str, body: EditIn) -> dict[str, Any]:
    """Save an inline edit of one stretch of an explanation section (store.py
    `save_stretch_edit`). 423 while the last batch reads « processing », 409 when the file
    or the stretch changed since it opened, 400 for a section that is no written
    explanation section. `edit` is the edit record's entry, null when nothing changed or
    the edit went back to its before. A save that wrote the file also returns `md`, the
    section's file after it, and `view`, the section as the state gives it
    (`section_view`), which the page renders at once instead of reading the whole state
    again; in a Markdown section, `stretch` is the stretch's new span ("" once deleted),
    on which the page keeps it open."""
    out: dict[str, Any] = {}
    s = get_session(slug)
    try:
        edit = s.save_stretch_edit(body.section, body.base, body.stretch, body.text, out=out)
    except InlineEditLocked as e:
        raise HTTPException(423, str(e)) from e
    except EditConflict as e:
        raise HTTPException(409, str(e)) from e
    except SessionError as e:
        raise HTTPException(400, str(e)) from e
    if "md" in out:
        record = [e for e in s.read_inline_edits() if e.get("section") == body.section]
        seen = s.read_seen({body.section: out["md"]})[body.section]
        html = body.section in s.html_sections()
        out["view"] = section_view(out["md"], seen, html=html, editable=True, edits=record)
    return {"ok": True, "edit": edit, **out}


@app.get("/api/s/{slug}/events")
async def events(slug: str, request: Request) -> StreamingResponse:
    s = get_session(slug)

    async def stream():
        last, last_threads = s.signature(), s.thread_signature()
        last_drafts, last_params = s.drafts_signature(), s.params_signature()
        listening = s.is_listening()
        yield "event: hello\ndata: {}\n\n"
        ticks = 0
        while not await request.is_disconnected():
            await asyncio.sleep(0.4)
            sig, sig_threads = s.signature(), s.thread_signature()
            if sig != last:
                last = sig
                yield "event: changed\ndata: {}\n\n"
            if (sig_drafts := s.drafts_signature()) != last_drafts:
                last_drafts = sig_drafts
                yield "event: drafts\ndata: {}\n\n"
            # The parameters file changes the publish record only: the page reloads it.
            if (sig_params := s.params_signature()) != last_params:
                last_params = sig_params
                yield "event: params\ndata: {}\n\n"
            if sig_threads != last_threads:
                last_threads = sig_threads
                yield "event: threads\ndata: {}\n\n"
            # A heartbeat goes stale without any file changing: compare with the clock.
            if s.is_listening() != listening:
                listening = not listening
                yield f"event: listening\ndata: {json.dumps({'listening': listening})}\n\n"
            ticks += 1
            if ticks % 40 == 0:
                yield ": ping\n\n"

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )


class CommentIn(BaseModel):
    section: str = ""
    quote: str = ""
    prefix: str = ""
    text: str = ""
    thread: str = ""
    # A comment on a missing fact of a README: the fact's id.
    fact: str = ""
    # A comment on a selection in the drawing inside an element: the element's id.
    element: str = ""


class BatchIn(BaseModel):
    comments: list[CommentIn] = []
    note: str = ""
    action: str = ""
    # « Write docs and create PR »: the doc pass, then the PR with no pause (write-docs only).
    then_pr: bool = False
    # A rewrite request: the README of the doc set to write again (rewrite-readme only).
    path: str = ""
    # The ids of the drafts the batch carries: once sent, they leave the drafts file.
    drafts: list[str] = []


@app.post("/api/s/{slug}/batch")
def send_batch(slug: str, body: BatchIn) -> dict[str, Any]:
    s = get_session(slug)
    try:
        comments = [c.model_dump() for c in body.comments]
        batch = s.add_batch(comments, body.note, body.action, then_pr=body.then_pr, path=body.path)
    except SessionError as e:
        raise HTTPException(400, str(e)) from e
    s.clear_sent_drafts(body.drafts)
    return batch


# ---- the drafts file (store.py): what every page open on the session shows ----


class DraftIn(BaseModel):
    section: str = ""
    quote: str = ""
    prefix: str = ""
    text: str = ""
    thread: str = ""
    fact: str = ""
    element: str = ""


class NoteIn(BaseModel):
    note: str = ""


class DraftsImportIn(BaseModel):
    drafts: list[dict[str, Any]] = []
    note: str = ""


@app.get("/api/s/{slug}/drafts")
def drafts(slug: str) -> dict[str, Any]:
    s = get_session(slug)
    try:
        data = s.read_drafts()
    except SessionError as e:
        raise HTTPException(422, str(e)) from e
    return {"drafts": data["drafts"], "note": data["note"]}


@app.put("/api/s/{slug}/drafts/{did}")
def save_draft(slug: str, did: str, body: DraftIn) -> dict[str, bool]:
    """Add or edit a draft: the last edit wins. `saved` is false when the draft was
    deleted meanwhile (on another page), and the edit is dropped."""
    s = get_session(slug)
    try:
        return {"saved": s.save_draft({**body.model_dump(), "id": did})}
    except SessionError as e:
        raise HTTPException(400, str(e)) from e


@app.delete("/api/s/{slug}/drafts/{did}")
def delete_draft(slug: str, did: str) -> dict[str, bool]:
    get_session(slug).delete_drafts([did])
    return {"ok": True}


@app.put("/api/s/{slug}/note")
def save_note(slug: str, body: NoteIn) -> dict[str, bool]:
    get_session(slug).save_note(body.note)
    return {"ok": True}


@app.post("/api/s/{slug}/drafts/import")
def import_drafts(slug: str, body: DraftsImportIn) -> dict[str, bool]:
    """Move the drafts and the note a browser kept before the drafts file."""
    s = get_session(slug)
    try:
        s.import_drafts(body.drafts, body.note)
    except SessionError as e:
        raise HTTPException(400, str(e)) from e
    return {"ok": True}


# ---- the parameters file and the channel (store.py, channel.py) ----


class ParamsIn(BaseModel):
    saved: dict[str, Any] = {}


class AskIn(BaseModel):
    key: str
    instruction: str
    schema_: dict[str, Any] = Field(alias="schema")


@app.get("/api/s/{slug}/params/{sid}")
def section_params(slug: str, sid: str) -> dict[str, Any]:
    """The entry of the parameters file of HTML section `sid`: {saved, received}; what its
    script's `viewConcept.load()` resolves with."""
    try:
        return get_session(slug).section_params(sid)
    except SessionError as e:
        raise HTTPException(400, str(e)) from e


@app.put("/api/s/{slug}/params/{sid}")
def save_params(slug: str, sid: str, body: ParamsIn) -> dict[str, bool]:
    """`viewConcept.save(saved)`: replace what section `sid`'s script saved."""
    try:
        get_session(slug).save_params(sid, body.saved)
    except SessionError as e:
        raise HTTPException(400, str(e)) from e
    return {"ok": True}


# Sync: FastAPI runs it in a threadpool while the small agent answers (seconds).
@app.post("/api/s/{slug}/params/{sid}/ask")
def channel_ask(slug: str, sid: str, body: AskIn) -> dict[str, Any]:
    """`viewConcept.ask(key, instruction, schema)`: a small agent answers the request, held
    to its schema, and the answer is kept as the section's `received[key]`. 502 when the
    agent fails, times out or breaks the schema; the page hands the script the error."""
    s = get_session(slug)
    try:
        return {"answer": channel.ask(s, sid, body.key, body.instruction, body.schema_)}
    except channel.ChannelError as e:
        raise HTTPException(502, str(e)) from e
    except SessionError as e:
        raise HTTPException(400, str(e)) from e


class AnswerIn(BaseModel):
    choices: list[str] = []
    text: str = ""


@app.post("/api/s/{slug}/questions/{qid}/answer")
def answer_question(slug: str, qid: str, body: AnswerIn) -> dict[str, Any]:
    """Answer an agent question: sent to the session at once, as an answer batch."""
    s = get_session(slug)
    try:
        return s.answer_question(qid, body.choices, body.text)
    except SessionError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/s/{slug}/questions/{qid}/skip")
def skip_question(slug: str, qid: str) -> dict[str, Any]:
    """Skip an agent question: sent to the session at once, as an answer batch."""
    s = get_session(slug)
    try:
        return s.skip_question(qid)
    except SessionError as e:
        raise HTTPException(400, str(e)) from e


class UnclearIn(BaseModel):
    note: str = ""


@app.post("/api/s/{slug}/questions/{qid}/unclear")
def unclear_question(slug: str, qid: str, body: UnclearIn) -> dict[str, Any]:
    """« I don't understand » an agent question: sent to the session at once, as an answer
    batch; the question is deferred until the agent asks it again."""
    s = get_session(slug)
    try:
        return s.unclear_question(qid, body.note)
    except SessionError as e:
        raise HTTPException(400, str(e)) from e


class ThreadIn(BaseModel):
    section: str = ""
    quote: str = ""
    prefix: str = ""
    question: str = ""
    # A thread opened on a missing fact carries its id, as a comment on it does.
    fact: str = ""
    # A thread opened on a selection in the drawing: the element it is in.
    element: str = ""
    text: str


@app.get("/api/s/{slug}/metrics")
def session_metrics(slug: str) -> dict[str, Any]:
    """The metrics report of a feature (the Metrics tab): its runs, waiting and
    quality signals, and every feature of its repository by variant. 404 for a
    session of another workflow."""
    s = get_session(slug)
    try:
        if s.read_plan().get("workflow") != "build-feature":
            raise HTTPException(404, f"{slug!r} is not a feature")
        return metrics.session_metrics(s)
    except SessionError as e:
        raise HTTPException(422, str(e)) from e


class MessageIn(BaseModel):
    text: str


def thread_view(s: Session, t: dict[str, Any]) -> dict[str, Any]:
    t = threads.view(s, t)
    messages = [{**m, "html": md.render(m["text"])} for m in t["messages"]]
    return {**t, "messages": messages}


@app.get("/api/s/{slug}/threads")
def list_threads(slug: str) -> dict[str, Any]:
    s = get_session(slug)
    try:
        rows = [thread_view(s, t) for t in s.read_threads()]
        # A coordinated session's threads start from the folder: they need no fork.
        return {"forkable": bool(s.fork_parent()) or s.coordinated, "threads": rows}
    except SessionError as e:
        raise HTTPException(422, str(e)) from e


@app.post("/api/s/{slug}/threads")
def new_thread(slug: str, body: ThreadIn) -> dict[str, Any]:
    s = get_session(slug)
    try:
        t = threads.create(
            s,
            body.section,
            body.quote,
            body.prefix,
            body.text,
            body.question,
            body.fact,
            body.element,
        )
        return thread_view(s, t)
    except SessionError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/s/{slug}/threads/{tid}")
def thread_message(slug: str, tid: str, body: MessageIn) -> dict[str, Any]:
    s = get_session(slug)
    try:
        return thread_view(s, threads.send(s, tid, body.text))
    except threads.ThreadBusy as e:
        raise HTTPException(409, str(e)) from e
    except SessionError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/s/{slug}/threads/{tid}/draft")
def thread_draft(slug: str, tid: str) -> dict[str, Any]:
    """« use as answer »: a turn of a thread opened on an agent question that drafts the
    user's answer to it (the reply's `draft`), which the page puts in the question's box."""
    s = get_session(slug)
    try:
        return thread_view(s, threads.send(s, tid, "", draft=True))
    except threads.ThreadBusy as e:
        raise HTTPException(409, str(e)) from e
    except SessionError as e:
        raise HTTPException(400, str(e)) from e


@app.delete("/api/s/{slug}/threads/{tid}")
def thread_delete(slug: str, tid: str) -> dict[str, bool]:
    s = get_session(slug)
    try:
        threads.delete(s, tid)
    except threads.ThreadBusy as e:
        raise HTTPException(409, str(e)) from e
    except SessionError as e:
        raise HTTPException(400, str(e)) from e
    return {"ok": True}


@app.post("/api/s/{slug}/threads/{tid}/stop")
def thread_stop(slug: str, tid: str) -> dict[str, bool]:
    threads.stop(get_session(slug), tid)
    return {"ok": True}


@app.get("/s/{slug}/sections/{sid}/{path:path}")
def section_media(slug: str, sid: str, path: str) -> FileResponse:
    """A file of an HTML section's media folder, sections/<id>/: the media the agent
    produced for it, which the section loads by a relative address."""
    s = get_session(slug)
    folder = s.media_folder(sid).resolve()
    file = (folder / path).resolve()
    if sid not in s.html_sections() or not file.is_relative_to(folder) or not file.is_file():
        raise HTTPException(404, f"no media file {sid}/{path}")
    return FileResponse(file, headers=FRAME_SANDBOX_HEADER)


def _under_git(file: Path, root: Path) -> bool:
    """Whether `file` (resolved, under `root`) is in a .git folder of the repo, whatever
    the case of its spelling."""
    return any(part.lower() == ".git" for part in file.relative_to(root).parts)


@app.get("/s/{slug}/repo/{path:path}")
def repo_file(slug: str, path: str) -> FileResponse:
    """A file of the session's repo: the images and links a doc gives by a relative path,
    which the page resolves against the doc's folder. Nothing outside the repo, nothing of
    its .git folder."""
    s = get_session(slug)
    file = s.doc_file(path)
    repo = s.repo_dir()
    # Tested on the resolved file, not the URL's spelling: on a case-insensitive file
    # system `.GIT/config` is the .git folder's config.
    in_git = repo is not None and file is not None and _under_git(file, repo.resolve())
    if file is None or in_git or not file.is_file():
        raise HTTPException(404, f"no repo file {path}")
    return FileResponse(file, headers=FRAME_SANDBOX_HEADER)


@app.post("/api/s/{slug}/export")
def export(slug: str) -> dict[str, str]:
    path = get_session(slug).export()
    return {"path": str(path), "name": path.name}


# Sync handlers: FastAPI runs them in a threadpool, and publishing runs git and gh.
@app.post("/api/s/{slug}/publish")
def publish_session(slug: str) -> dict[str, str]:
    s = get_session(slug)
    try:
        url = publish.publish(s)
    except SessionError as e:
        raise HTTPException(400, str(e)) from e
    return {"url": url}


@app.post("/api/s/{slug}/unpublish")
def unpublish_session(slug: str) -> dict[str, bool]:
    s = get_session(slug)
    try:
        publish.unpublish(s)
    except SessionError as e:
        raise HTTPException(400, str(e)) from e
    return {"ok": True}


def run(host: str, port: int, remote: int | None = None) -> None:
    """Serve the page on the local port `port` and, behind the tailnet gate, on the remote
    port `remote` (gate.py), both in this one process: a batch sent through either reaches
    the same sessions."""
    import uvicorn

    remote = gate.remote_port() if remote is None else remote
    if remote == port:
        raise SystemExit(f"VIEW_CONCEPT_REMOTE_PORT must differ from the local port ({port})")
    target = gate.TailnetGate(app, remote, gate.owner_login())
    config = uvicorn.Config(target, host=host, port=port, log_level="warning")
    sockets = [
        config.bind_socket(),
        uvicorn.Config(target, host=host, port=remote, log_level="warning").bind_socket(),
    ]
    uvicorn.Server(config).run(sockets=sockets)
