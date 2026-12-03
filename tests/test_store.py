import json
import os
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from view_concept.store import (
    EARNS_MAX,
    LISTENING_FOR,
    EditConflict,
    InlineEditLocked,
    Session,
    SessionError,
    format_batch,
    format_changes,
    format_doc,
    list_sessions,
    pin_anchor,
    pin_elements,
    project_of,
)


def test_create_is_idempotent(session):
    assert session.create("other") is False
    assert session.read_plan()["title"] == "Le KV cache"


def test_invalid_slug():
    with pytest.raises(SessionError):
        Session("../etc")


def test_batch_ids_and_inbox(session):
    b1 = session.add_batch([{"section": "s1", "quote": "q", "text": "a"}, {"text": "  "}])
    b2 = session.add_batch([{"section": "s2", "text": "b"}], note="n")
    assert [c["id"] for c in b1["comments"]] == ["c1"]  # blank comment dropped
    assert b2["id"] == "b2" and b2["comments"][0]["id"] == "c2"
    lines = session.inbox_path.read_text().splitlines()
    assert [json.loads(line)["id"] for line in lines] == ["b1", "b2"]


def test_empty_batch_rejected(session):
    with pytest.raises(SessionError):
        session.add_batch([{"text": ""}], note=" ")


def test_resolve(session):
    session.add_batch([{"text": "a"}, {"text": "b"}])
    session.add_batch([{"text": "c"}])
    assert session.resolve(["b1"], "done") == ["c1", "c2"]
    comments = [c for b in session.read_comments()["batches"] for c in b["comments"]]
    assert [c["status"] for c in comments] == ["resolved", "resolved", "sent"]
    assert comments[0]["reply"] == "done"
    with pytest.raises(SessionError):
        session.resolve(["c9"])


def test_format_batch_numbers_sections(session):
    b = session.add_batch([{"section": "s2", "quote": "le\n cache", "text": "x\ny"}], note="n")
    out = format_batch("kv-cache", b, session.read_plan()["outline"])
    assert "[c1] §2 (s2) « le cache »" in out
    assert "    y" in out and "note: n" in out


def test_export_orders_sections_and_overwrites(session, tmp_path):
    vault = tmp_path / "vault"
    p1 = session.export(vault)
    text = p1.read_text()
    assert text.index("## Attention") < text.index("## Cache")
    assert "view-concept: kv-cache" in text
    assert "clé \\| key" in text  # pipe escaped in the lexicon table
    assert session.export(vault) == p1


def test_export_does_not_clobber_foreign_note(session, tmp_path):
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "Le KV cache.md").write_text("my own note")
    p = session.export(vault)
    assert p.name == "Le KV cache (kv-cache).md"
    assert (vault / "Le KV cache.md").read_text() == "my own note"


def test_export_moves_media_out_of_the_note(session, tmp_path):
    vault = tmp_path / "vault"
    (vault / ".obsidian").mkdir(parents=True)
    gif = "data:image/gif;base64,R0lGODlhAQABAAAAACw="
    widget = '<div onclick="this.x=1"><video src="data:video/mp4;base64,AAAA"></video></div>'
    (session.sections_dir / "s1.md").write_text(f"Avant.\n\n![schéma]({gif})\n\n{widget}\n\nAprès.")
    note = session.export(vault / "explanations").read_text()
    assert "base64" not in note
    media = vault / "explanations" / "kv-cache"
    [img] = list((media / "assets").glob("*.gif"))
    assert f"![schéma](kv-cache/assets/{img.name})" in note
    [html] = list((media / "widgets").glob("*.html"))
    assert 'src="assets/' in html.read_text() and "onclick" in html.read_text()
    assert 'dv.view("explanations/kv-cache/widget", ' in note
    assert f'"file": "explanations/kv-cache/widgets/{html.name}"' in note
    assert (media / "widget.js").exists()


def test_export_links_an_html_section_and_frames_it(session, tmp_path):
    vault = tmp_path / "vault"
    (vault / ".obsidian").mkdir(parents=True)
    document = '<p>Une figure.</p><video src="s2/a.mp4"></video>'
    (session.sections_dir / "s2.html").write_text(document)
    (session.sections_dir / "s2").mkdir()
    (session.sections_dir / "s2" / "a.mp4").write_bytes(b"mp4")
    note = session.export(vault / "explanations").read_text()
    media = vault / "explanations" / "kv-cache"
    # copied with the frame's head, so the link shows the page's default theme
    exported = (media / "s2.html").read_text()
    assert exported.startswith(
        '<link rel="stylesheet" href="frame.css"><script src="frame.js"></script>'
    )
    assert exported.endswith(document)
    assert (media / "s2" / "a.mp4").read_bytes() == b"mp4"
    assert "## Cache\n\n[Open this section in the browser](kv-cache/s2.html)" in note
    assert 'dv.view("explanations/kv-cache/section", ' in note and "Une figure" not in note
    view = (media / "section.js").read_text()
    assert 'sandbox: "allow-scripts ' in view
    # the view drops the file's two links and writes the two files' text in their place
    assert 'html.split("<link rel=\\"stylesheet\\" href=\\"frame.css\\">' in view
    assert (media / "frame.css").exists() and (media / "frame.js").exists()


def test_list_sessions(session, tmp_path):
    session.add_batch([{"text": "a"}])
    rows = list_sessions(tmp_path)
    assert rows[0]["slug"] == "kv-cache" and rows[0]["pending"] == 1


def test_status(session):
    assert session.read_status()["phase"] == "idle"
    st = session.write_status("writing", "s2")
    assert session.read_status() == st
    with pytest.raises(SessionError):
        session.write_status("dreaming")


def test_phase_history(session):
    assert session.read_phase_history() == []
    session.write_status("writing", "s1")
    session.write_status("writing", "s2")  # same phase: no new entry
    session.write_status("awaiting-model")
    history = session.read_phase_history()
    assert [h["phase"] for h in history] == ["writing", "awaiting-model"]
    assert history[0]["at"] <= history[1]["at"] and "." in history[0]["at"]
    with session.phase_history_path.open("a") as f:
        f.write('{"phase": "idl')  # a line cut by a crash
    assert len(session.read_phase_history()) == 2


def test_approve_plan_batch(session):
    b = session.add_batch([], action="approve-plan")  # an approval alone is not empty
    assert b["action"] == "approve-plan"
    out = format_batch("kv-cache", b, session.read_plan()["outline"])
    assert "action: approve-plan" in out
    with pytest.raises(SessionError):
        session.add_batch([], action="delete-everything")


def test_approve_model_batch(session):
    session.write_status("awaiting-model")
    b = session.add_batch([{"text": "rename it"}], action="approve-model")
    assert b["action"] == "approve-model"
    out = format_batch("kv-cache", b, session.read_plan()["outline"])
    assert (
        "action: approve-model (the user approved the model from the page: "
        "start the implementation)"
    ) in out


def test_create_pr_batch(session):
    session.write_status("awaiting-pr")
    b = session.add_batch([{"text": "squash the fixups"}], action="create-pr")
    assert b["action"] == "create-pr"
    out = format_batch("kv-cache", b, session.read_plan()["outline"])
    assert "action: create-pr (the user asked to open the PR from the page)" in out


def test_plan_batch_skips_the_open_questions(session):
    session.write_status("scoping")
    session.add_question("Level?")
    session.add_question("Goal?")
    session.answer_question("q1", [], "heard the words")
    b = session.add_batch([{"text": "keep it short"}], action="plan")
    q1, q2 = session.read_questions()
    assert q1["status"] == "answered" and "skipped" not in q1
    assert q2["status"] == "skipped" and q2["skipped"] == b["sent"]
    # The session already has a plan: the button asked for a rewrite.
    assert b["rewrite"] is True
    assert (
        "action: plan (the user asked to rewrite the plan from the page: open questions "
        "are marked skipped, but a section question whose section is not written yet; "
        "revise the plan with the answers, or the model in a feature)"
    ) in format_batch("kv-cache", b, [])
    assert (
        "action: plan (the user ended scoping from the page: open questions are marked "
        "skipped, but a section question whose section is not written yet; write the "
        "plan, or the model in a feature)"
    ) in format_batch("kv-cache", {**b, "rewrite": False}, [])


def test_plan_batch_keeps_a_section_question_open_until_its_section_is_written(session):
    plan = session.read_plan()
    plan["outline"].append({"id": "s3", "title": "Eviction"})
    session.plan_path.write_text(json.dumps(plan))
    session.write_status("scoping")
    session.add_question("Evict what?", section="s3")
    session.add_question("Cache what?", section="s2")
    session.add_question("Level?")
    session.add_batch([], action="plan")
    q1, q2, q3 = session.read_questions()
    assert q1["status"] == "open"  # s3 is not written yet: asked at its end once it is
    assert q2["status"] == "skipped" and q3["status"] == "skipped"


def test_go_on_batch_leaves_the_questions_open(session):
    session.add_question("Evict what?", section="s2")
    b = session.add_batch([], action="go-on")
    assert session.read_questions()[0]["status"] == "open"
    assert (
        "action: go-on (the user asked to go on past the pause: write the next sections; "
        "the pause's questions stay open)"
    ) in format_batch("kv-cache", b, [])


def test_a_branch_review_rewrites_once_its_sections_exist(tmp_path):
    s = Session("x", tmp_path)
    s.create("X", kind="code", repo=str(tmp_path))
    plan = s.read_plan()
    plan["outline"] = [{"id": "s1", "title": "Today"}]  # the planner's draft
    s.plan_path.write_text(json.dumps(plan))
    assert s.add_batch([], action="plan")["rewrite"] is False
    (s.sections_dir / "s1.md").write_text("Today.")
    assert s.add_batch([], action="plan")["rewrite"] is True


def test_grill_batches(session):
    assert session.is_grilling() is False
    outline = session.read_plan()["outline"]
    b = session.add_batch([], action="grill")
    assert session.is_grilling() is True
    assert (
        "action: grill (the user started a grill: ask every open design decision as a "
        "question with a recommended answer, until none is left)"
    ) in format_batch("kv-cache", b, outline)
    session.add_batch([{"text": "unrelated"}])
    assert session.is_grilling() is True
    b = session.add_batch([], action="stop-grill")
    assert session.is_grilling() is False
    assert "action: stop-grill (the user stopped the grill)" in format_batch("kv-cache", b, outline)


def test_grill_ends(session):
    b = session.add_batch([], action="grill")
    session.resolve([b["id"]], reply="no decision left")
    assert session.is_grilling() is False
    session.add_batch([], action="grill")
    assert session.is_grilling() is True
    session.add_batch([], action="approve-model")
    assert session.is_grilling() is False
    session.add_batch([], action="grill")
    assert session.is_grilling() is True
    session.add_batch([], action="stop-grill")
    assert session.is_grilling() is False
    session.add_batch([], action="grill")
    assert session.is_grilling() is True


def test_code_session_needs_repo(tmp_path):
    with pytest.raises(SessionError):
        Session("x", tmp_path).create("X", kind="code")
    s = Session("y", tmp_path)
    s.create("Y", kind="code", repo=str(tmp_path))
    assert s.read_plan()["repo"] == str(tmp_path.resolve())


def test_change_history(session):
    d = session.add_change("gate split in two", by="writer", cause=["c7", "q3"])
    assert d["id"] == "m1" and d["by"] == "writer" and d["cause"] == ["c7", "q3"]
    assert session.change_history_path.name == "change-history.json"
    # A change no event led to is the agent's own.
    assert session.add_change("section 5 added")["cause"] == ["own judgment"]
    assert format_changes(session.read_changes()) == "- gate split in two\n- section 5 added"
    assert "## Change history" in session.render_markdown()
    with pytest.raises(SessionError):
        session.add_change(" ")


def test_a_session_written_before_the_change_history_keeps_its_changes(session):
    old = [
        {
            "id": "m1",
            "change": "Keep one inbox",
            "why": "Simpler",
            "instead": "a socket",
            "files": ["a.py"],
        }
    ]
    session.legacy_changes_path.write_text(json.dumps(old))
    assert format_changes(session.read_changes()) == (
        "- Keep one inbox, rather than a socket. Simpler (`a.py`)"
    )


def test_terminal_messages(session):
    session.write_status("scoping")
    m = session.add_terminal_message("  keep the CLI as it is  ")
    assert m["id"] == "tm1" and m["phase"] == "scoping" and m["text"] == "keep the CLI as it is"
    assert session.read_terminal_messages() == [m]
    with pytest.raises(SessionError):
        session.add_terminal_message(" ")


def test_the_request_transcript_is_written_and_replaced(session):
    assert session.read_request() == ""
    session.write_request("## User\nfirst\n")
    session.write_request("## User\nfirst\n\n## Agent\nsecond\n")
    assert session.read_request() == "## User\nfirst\n\n## Agent\nsecond"
    assert session.request_path.name == "request.md"
    with pytest.raises(SessionError):
        session.write_request("  \n")


def test_a_branch_review_records_its_base(tmp_path):
    s = Session("x", tmp_path)
    s.create("X", "rework the gate", kind="code", repo=str(tmp_path), base="main")
    plan = s.read_plan()
    assert plan["base"] == "main" and plan["initial_request"] == "rework the gate"
    assert s.coordinated and s.fork_parent() == ""


def test_workflow_is_stored_and_defaults_by_kind(tmp_path):
    s = Session("x", tmp_path)
    s.create("X")
    assert s.read_plan()["workflow"] == "view-concept"
    s = Session("y", tmp_path)
    s.create("Y", kind="code", repo=str(tmp_path))
    assert s.read_plan()["workflow"] == "build-feature"
    s = Session("z", tmp_path)
    s.create("Z", kind="code", repo=str(tmp_path), workflow="triage-code")
    assert s.read_plan()["workflow"] == "triage-code"


@pytest.mark.parametrize(
    "old, new",
    [
        ("view-branch", "build-feature"),
        ("view-refactor", "triage-code"),
        ("view-docs", "review-docs"),
    ],
)
def test_a_session_under_a_former_workflow_name_reads_the_new_one(tmp_path, old, new):
    s = Session("x", tmp_path)
    s.create("X", kind="code", repo=str(tmp_path))
    plan = json.loads(s.plan_path.read_text())
    s.plan_path.write_text(json.dumps({**plan, "workflow": old}))
    assert s.read_plan()["workflow"] == new


def test_workflow_is_validated(tmp_path):
    with pytest.raises(SessionError, match="unknown workflow"):
        Session("x", tmp_path).create("X", kind="code", repo=str(tmp_path), workflow="view-pr")
    with pytest.raises(SessionError, match="code session"):
        Session("y", tmp_path).create("Y", workflow="triage-code")
    assert not Session("x", tmp_path).exists()


def test_listening_follows_the_heartbeat(session):
    assert session.is_listening() is False  # no watch has run
    before = session.signature()
    session.write_heartbeat()
    assert session.is_listening()
    assert session.signature() == before  # a heartbeat does not re-render the page
    at = datetime.fromisoformat(json.loads(session.watch_path.read_text())["at"])
    assert session.is_listening(at + timedelta(seconds=LISTENING_FOR - 1))
    assert not session.is_listening(at + timedelta(seconds=LISTENING_FOR + 1))
    session.watch_path.write_text("{}")
    assert session.is_listening() is False


def test_claude_question(session):
    before = session.signature()
    q1 = session.add_question(" Which one? ", ["a PR", " ", "a merge"])
    assert q1["id"] == "q1" and q1["text"] == "Which one?" and q1["status"] == "open"
    assert q1["options"] == ["a PR", "a merge"] and q1["multi"] is False
    assert session.read_status()["phase"] == "awaiting-answer"
    assert session.signature() != before  # the page shows the card
    q2 = session.add_question("Anything else?", multi=True)
    assert q2["id"] == "q2" and q2["options"] == []
    assert [q["id"] for q in session.read_questions()] == ["q1", "q2"]
    with pytest.raises(SessionError):
        session.add_question(" ")


def test_answer_is_sent_as_a_batch(session):
    session.add_question("PR or merge?", ["a PR", "a merge"])
    with pytest.raises(SessionError, match="empty answer"):
        session.answer_question("q1", [], " ")
    with pytest.raises(SessionError, match="not an option"):
        session.answer_question("q1", ["a rebase"])
    with pytest.raises(SessionError, match="one choice"):
        session.answer_question("q1", ["a PR", "a merge"])
    b = session.answer_question("q1", ["a PR"], " squash it ")
    assert b["action"] == "answer" and b["comments"] == []
    assert b["answers"] == [{"question": "q1", "choices": ["a PR"], "text": "squash it"}]
    assert json.loads(session.inbox_path.read_text().splitlines()[-1])["id"] == b["id"]
    assert session.read_comments()["batches"][-1]["answers"] == b["answers"]
    (q,) = session.read_questions()
    assert q["status"] == "answered"
    assert q["answer"] == {"choices": ["a PR"], "text": "squash it", "at": b["sent"]}
    with pytest.raises(SessionError, match="already answered"):
        session.answer_question("q1", [], "again")
    with pytest.raises(SessionError, match="no question"):
        session.answer_question("q9", [], "hm")


def test_answered_in_terminal_sends_no_batch(session):
    session.add_question("PR or merge?", ["a PR", "a merge"])
    session.add_question("Why?")
    assert session.read_status()["phase"] == "awaiting-answer"
    q = session.answered_in_terminal("q1", " a PR, squashed ")
    assert q["status"] == "answered"
    assert q["answer"]["choices"] == [] and q["answer"]["text"] == "a PR, squashed"
    assert q["answer"]["from"] == "terminal" and q["answer"]["at"]
    assert session.read_questions()[0] == q
    assert not session.inbox_path.exists() and session.read_comments().get("batches", []) == []
    assert session.answered_in_terminal("q2")["answer"]["text"] == ""
    assert session.read_status()["phase"] == "awaiting-answer"  # the agent sets the next one
    with pytest.raises(SessionError, match="already answered"):
        session.answered_in_terminal("q1", "again")
    with pytest.raises(SessionError, match="no question"):
        session.answered_in_terminal("q9")


def test_a_question_keeps_the_scoping_phase(session):
    session.write_status("scoping")
    session.add_question("How familiar are you with KKT?")
    session.add_question("What is it for?")
    assert session.read_status()["phase"] == "scoping"


def test_question_with_a_recommended_answer(session):
    assert "recommended" not in session.add_question("PR or merge?", ["a PR", "a merge"])
    q = session.add_question("Which?", ["a PR", "a merge"], recommended=" a PR ")
    assert q["recommended"] == "a PR"
    assert session.read_questions()[1]["recommended"] == "a PR"


def test_unclear_defers_a_question_until_it_is_asked_again(session):
    session.add_question(
        "PR or merge?", ["a PR", "a merge"], recommended="a PR", background="Today: …"
    )
    b = session.unclear_question("q1", " what is a merge here? ")
    assert b["action"] == "answer"
    assert b["answers"] == [{"question": "q1", "unclear": True, "note": "what is a merge here?"}]
    (q,) = session.read_questions()
    assert q["status"] == "deferred" and q["unclear"] == [
        {"note": "what is a merge here?", "at": b["sent"]}
    ]
    with pytest.raises(SessionError, match="already deferred"):
        session.answer_question("q1", ["a PR"])
    session.add_batch([], action="plan")  # « Write model » leaves a deferred question alone
    assert session.read_questions()[0]["status"] == "deferred"
    session.anchor_question("q1", "s2")
    with pytest.raises(SessionError, match="no section"):
        session.anchor_question("q1", "s9")
    session.write_status("writing", "s2")
    q = session.reask_question("q1")
    assert q["status"] == "open" and q["section"] == "s2" and "background" not in q
    assert q["text"] == "PR or merge?" and session.read_status()["phase"] == "awaiting-answer"
    with pytest.raises(SessionError, match="not deferred"):
        session.reask_question("q1")
    session.answer_question("q1", ["a merge"])
    assert session.read_questions()[0]["status"] == "answered"


def test_a_question_may_carry_a_background_and_an_anchor_section(session):
    q = session.add_question("Which?", background=" today: … ", section="s1")
    assert q["background"] == "today: …" and q["section"] == "s1"
    with pytest.raises(SessionError, match="no section"):
        session.add_question("Which?", section="s9")


def _with_scoping(session, workflow="build-feature"):
    plan = session.read_plan()
    plan["outline"].insert(0, {"id": "scoping", "title": "Scoping", "part": "scoping"})
    plan["workflow"] = workflow
    session.plan_path.write_text(json.dumps(plan))
    (session.sections_dir / "scoping.html").write_text('<p id="e1">a point</p>')
    return session


def test_a_pin_is_a_record_of_the_pin_file(session):
    _with_scoping(session)
    session.write_status("scoping")
    h = session.add_pin("What  the unit is.", "hole", [" e1 "])
    assert h == {
        "id": "p1",
        "kind": "hole",
        "text": "What the unit is.",
        "element": "e1",
        "status": "open",
        "asked": h["asked"],
    }
    s = session.add_pin("The cache is per layer.", "supposition")
    assert s["id"] == "p2" and s["kind"] == "supposition" and "element" not in s
    assert json.loads(session.pins_path.read_text()) == [h, s]
    assert session.read_status()["phase"] == "scoping"
    assert session.read_questions() == []
    assert [h["id"] for h in session.open_pins()] == ["p1", "p2"]
    with pytest.raises(SessionError, match="empty pin"):
        session.add_pin("  ", "hole")


def test_each_skill_places_its_own_kinds_of_pin(session):
    _with_scoping(session, "view-concept")
    assert session.pin_kinds() == ("probe", "correction", "tension", "choice", "lead")
    with pytest.raises(SessionError, match="places no 'hole' pin"):
        session.add_pin("What the unit is.", "hole")
    probe = session.add_pin("What do the weights add up to?", "probe", ["e1"])
    assert probe["kind"] == "probe" and probe["element"] == "e1"
    plan = session.read_plan()
    plan["workflow"] = "build-feature"
    session.plan_path.write_text(json.dumps(plan))
    assert session.pin_kinds() == ("hole", "supposition")
    with pytest.raises(SessionError, match="places no 'probe' pin"):
        session.add_pin("What do you believe?", "probe")


def test_a_tension_sits_on_two_elements_and_a_lead_keeps_its_sources(session):
    _with_scoping(session, "view-concept")
    tension = session.add_pin("They do not hold together.", "tension", ["e1", " e2 ", "e1"])
    assert tension["elements"] == ["e1", "e2"] and "element" not in tension
    lead = session.add_pin(
        "Multi-head attention exists.", "lead", ["e3"], sources=["Vaswani 2017", " "]
    )
    assert lead["sources"] == ["Vaswani 2017"] and lead["element"] == "e3"
    assert pin_elements(tension) == ["e1", "e2"] and pin_elements(lead) == ["e3"]
    b = session.add_batch([{"section": "scoping", "quote": "x", "text": "hm", "element": "e2"}])
    assert session.waiting_pins() == {"p1"}
    text = format_batch("kv-cache", b, session.read_plan()["outline"], pins=session.read_pins())
    assert "· element e2 (open pins p1)" in text
    moved = session.set_pin_element("p1", ["e4"])
    assert moved["element"] == "e4" and "elements" not in moved


def test_an_element_s_mark_takes_the_colour_of_its_first_kind(session):
    _with_scoping(session, "view-concept")
    session.add_pin("A lead.", "lead", ["e1"])
    session.add_pin("A probe.", "probe", ["e1", "e2"])
    session.add_pin("A correction.", "correction", ["e2"])
    assert session.pin_tones() == {
        "pins": {"p1": "lead", "p2": "probe", "p3": "correction"},
        "elements": {"e1": "probe", "e2": "correction"},
    }


def test_a_pin_needs_a_drawing(session):
    with pytest.raises(SessionError, match="no scoping section"):
        session.add_pin("What do you believe?", "probe")


def test_a_question_is_not_asked_on_the_drawing(session):
    _with_scoping(session)
    with pytest.raises(SessionError, match="view-concept pin"):
        session.add_question("Which unit?", section="scoping")
    session.add_question("Elsewhere?", section="s1")
    assert session.open_pins() == []


def test_the_scoper_closes_a_pin_with_a_note(session):
    _with_scoping(session)
    session.add_pin("What the unit is.", "hole", ["e1"])
    session.add_pin("Per layer.", "supposition")
    (closed,) = session.close_pins(["p2"], note="approved")
    assert closed["status"] == "closed" and closed["note"] == "approved" and closed["closed"]
    assert [h["id"] for h in session.open_pins()] == ["p1"]
    with pytest.raises(SessionError, match="already closed: p2"):
        session.close_pins(["p2"])
    with pytest.raises(SessionError, match="no pin p9"):
        session.close_pins(["p9"])


def test_the_scoper_gives_a_pin_its_element_on_the_same_record(session):
    _with_scoping(session)
    session.add_pin("What the unit is.", "hole")
    h = session.set_pin_element("p1", [" e1 "])
    assert h["id"] == "p1" and h["element"] == "e1"
    assert [(h["id"], h["element"]) for h in session.open_pins()] == [("p1", "e1")]
    with pytest.raises(SessionError, match="empty element"):
        session.set_pin_element("p1", [" "])
    with pytest.raises(SessionError, match="no pin p9"):
        session.set_pin_element("p9", ["e1"])
    session.close_pins(["p1"])
    with pytest.raises(SessionError, match="already closed: p1"):
        session.set_pin_element("p1", ["e2"])


def test_a_pin_opened_after_scoping_sends_the_session_back_to_scoping(session):
    _with_scoping(session)
    session.write_status("writing", "s1")
    session.add_pin("What the unit is.", "hole", ["e1"])
    assert session.read_status()["phase"] == "scoping"
    session.write_status("writing", "s1")
    session.add_question("PR or merge?", section="s1")
    assert session.read_status()["phase"] == "awaiting-answer"


def test_end_scoping_waits_until_no_pin_is_open(session):
    _with_scoping(session)
    session.add_pin("What the unit is.", "hole")
    session.add_pin("Per layer.", "supposition")
    with pytest.raises(SessionError, match="pins still open in the scoping: p1, p2"):
        session.add_batch([], action="end-scoping")
    session.close_pins(["p1"], note="per recording")
    with pytest.raises(SessionError, match="pins still open in the scoping: p2"):
        session.add_batch([], action="end-scoping")
    session.close_pins(["p2"])
    b = session.add_batch([], action="end-scoping")
    text = format_batch("kv-cache", b, session.read_plan()["outline"])
    assert "action: end-scoping (the user ended the scoping, no correction, tension" in text
    missing = session.add_batch([], action="missing")
    text = format_batch("kv-cache", missing, session.read_plan()["outline"])
    assert (
        "action: missing (the user asked for the next most important open question: open it "
        "as a pin (`view-concept pin`), a question between elements before one inside an "
        "element, or say nothing is left)"
    ) in text


def test_end_scoping_waits_on_corrections_and_tensions_only(session):
    _with_scoping(session, "view-concept")
    session.add_pin("What do the weights add up to?", "probe", ["e1"])
    session.add_pin("Which framing?", "choice")
    session.add_pin("Multi-head attention exists.", "lead", ["e1"])
    session.add_pin("Itself included.", "correction", ["e1"])
    session.add_pin("They do not hold together.", "tension", ["e1", "e2"])
    assert [p["id"] for p in session.blocking_pins()] == ["p4", "p5"]
    with pytest.raises(SessionError, match="pins still open in the scoping: p4, p5"):
        session.add_batch([], action="end-scoping")
    session.close_pins(["p4", "p5"])
    b = session.add_batch([], action="end-scoping")
    assert b["action"] == "end-scoping" and len(session.open_pins()) == 3


def test_a_pin_waits_while_a_comment_attached_to_it_is_not_resolved(session):
    _with_scoping(session)
    session.add_pin("What the unit is.", "hole", ["e1"])
    session.add_pin("Per layer.", "supposition")
    session.add_pin("Where it goes.", "hole", ["e2"])
    assert session.waiting_pins() == set()
    b = session.add_batch(
        [
            {"section": "pin:p2", "quote": "", "text": "yes"},
            {"section": "scoping", "quote": "a point", "text": "per token", "element": "e1"},
        ]
    )
    assert b["comments"][0]["section"] == "pin:p2" and "element" not in b["comments"][0]
    assert b["comments"][1]["element"] == "e1"
    assert session.waiting_pins() == {"p1", "p2"}
    session.resolve([b["comments"][1]["id"]])
    assert session.waiting_pins() == {"p2"}
    session.close_pins(["p2"])
    assert session.waiting_pins() == set()


def test_pin_tones_colour_each_open_pin_and_each_marked_element(session):
    _with_scoping(session)
    session.add_pin("What the unit is.", "hole", ["e1"])
    session.add_pin("Per layer.", "supposition", ["e1"])
    session.add_pin("Kept beside.", "supposition", ["e2"])
    assert session.pin_tones() == {
        "pins": {"p1": "hole", "p2": "supposition", "p3": "supposition"},
        "elements": {"e1": "hole", "e2": "supposition"},
    }
    b = session.add_batch(
        [
            {"section": "pin:p1", "quote": "", "text": "per token"},
            {"section": "pin:p3", "quote": "", "text": "yes"},
        ]
    )
    assert session.pin_tones() == {
        "pins": {"p1": "waiting", "p2": "supposition", "p3": "waiting"},
        "elements": {"e1": "supposition", "e2": "waiting"},
    }
    session.resolve([c["id"] for c in b["comments"]])  # handled, neither pin closed
    assert session.pin_tones()["pins"] == {"p1": "hole", "p2": "supposition", "p3": "supposition"}
    assert session.pin_tones()["elements"] == {"e1": "hole", "e2": "supposition"}
    session.close_pins(["p1", "p3"])
    assert session.pin_tones() == {
        "pins": {"p2": "supposition"},
        "elements": {"e1": "supposition"},
    }


def test_a_pin_box_anchor_names_a_pin(session):
    _with_scoping(session)
    with pytest.raises(SessionError, match="pin:<id>"):
        session.add_batch([{"section": "pin:x", "text": "hm"}])
    with pytest.raises(SessionError, match="pin:<id>"):
        session.add_batch([{"section": "hole:x", "text": "hm"}])
    t = session.new_thread("pin:p1", "", "")
    assert t["section"] == "pin:p1"


def test_a_hole_anchor_written_before_the_rename_reads_as_a_pin_s(session):
    _with_scoping(session)
    session.add_pin("What the unit is.", "hole", ["e1"])
    b = session.add_batch([{"section": "hole:p1", "quote": "", "text": "per token"}])
    assert pin_anchor("hole:p1") == pin_anchor("pin:p1") == "p1" and pin_anchor("s1") == ""
    assert session.waiting_pins() == {"p1"}
    text = format_batch("kv-cache", b, session.read_plan()["outline"], pins=session.read_pins())
    assert "[c1] (pin p1 « What the unit is. »)" in text


def test_an_old_session_s_holes_json_is_read_as_its_pin_file(session):
    _with_scoping(session)
    old = [{"id": "h1", "kind": "hole", "text": "Which unit?", "status": "open", "asked": "x"}]
    session.legacy_holes_path.write_text(json.dumps(old))
    assert session.read_pins() == old
    assert not session.legacy_holes_path.exists()
    assert json.loads(session.pins_path.read_text()) == old
    # Its h… ids stay; a new pin takes the next p… id.
    assert session.add_pin("Per layer.", "supposition")["id"] == "p1"
    assert [p["id"] for p in session.open_pins()] == ["h1", "p1"]
    session.close_pins(["h1"])


def test_a_comment_attached_to_a_pin_names_it_in_the_batch(session):
    _with_scoping(session)
    session.add_pin("What the unit is.", "hole", ["e1"])
    session.add_pin("Per layer.", "supposition", ["e1"])
    b = session.add_batch(
        [
            {"section": "pin:p1", "quote": "the unit", "text": "per token"},
            {"section": "scoping", "quote": "a point", "text": "yes", "element": "e1"},
        ]
    )
    text = format_batch("kv-cache", b, session.read_plan()["outline"], pins=session.read_pins())
    assert "[c1] (pin p1 « What the unit is. ») « the unit »\n    per token" in text
    assert "[c2] §1 (scoping) · element e1 (open pins p1, p2) « a point »" in text


def test_no_outline_id_starts_with_a_pin_box_anchor(session):
    with pytest.raises(SessionError, match="may not start with"):
        session.write_plan(outline=[{"id": "pin:p1", "title": "x"}])
    with pytest.raises(SessionError, match="may not start with"):
        session.write_plan(outline=[{"id": "hole:h1", "title": "x"}])


def test_an_old_session_s_scoping_questions_move_to_the_pin_file(session):
    _with_scoping(session)
    old = [
        {
            "id": "q1",
            "text": "Which  unit?",
            "options": [],
            "multi": False,
            "status": "answered",
            "asked": "2026-10-29T10:00:00+00:00",
            "section": "scoping",
            "element": "e1",
            "answer": {"choices": [], "text": "per token", "at": "2026-10-29T10:05:00+00:00"},
        },
        {
            "id": "q2",
            "text": "PR or merge?",
            "options": ["PR"],
            "multi": False,
            "status": "open",
            "asked": "2026-10-29T10:01:00+00:00",
            "section": "s1",
        },
        {
            "id": "q3",
            "text": "Per layer.",
            "options": ["approve"],
            "multi": False,
            "status": "open",
            "asked": "2026-10-29T10:02:00+00:00",
            "section": "scoping",
            "kind": "supposition",
            "recommended": "approve",
        },
    ]
    session.questions_path.write_text(json.dumps(old))
    assert [q["id"] for q in session.read_questions()] == ["q2"]
    assert session.read_pins() == [
        {
            "id": "h1",
            "kind": "hole",
            "text": "Which unit?",
            "element": "e1",
            "status": "closed",
            "asked": "2026-10-29T10:00:00+00:00",
            "closed": "2026-10-29T10:05:00+00:00",
            "note": "per token",
            "question": "q1",
        },
        {
            "id": "h2",
            "kind": "supposition",
            "text": "Per layer.",
            "status": "open",
            "asked": "2026-10-29T10:02:00+00:00",
            "question": "q3",
        },
    ]
    # A new question never takes the id of a question that became a pin.
    assert session.add_question("Squash?")["id"] == "q4"


def test_format_batch_says_an_unclear_answer(session):
    session.add_question("PR or merge?")
    b = session.unclear_question("q1", "what is a merge?")
    text = format_batch("kv-cache", b, session.read_plan()["outline"], session.read_questions())
    assert "action: answer (the user did not understand agent question q1 from the page)" in text
    assert (
        "q1 unclear « PR or merge? » (the user doesn't understand it yet: explain what it "
        "needs, then ask it again): what is a merge?"
    ) in text


def test_skip_is_sent_as_a_batch(session):
    session.add_question("PR or merge?", ["a PR", "a merge"])
    b = session.skip_question("q1")
    assert b["action"] == "answer" and b["comments"] == []
    assert b["answers"] == [{"question": "q1", "skipped": True}]
    assert json.loads(session.inbox_path.read_text().splitlines()[-1])["id"] == b["id"]
    (q,) = session.read_questions()
    assert q["status"] == "skipped" and q["skipped"] == b["sent"] and "answer" not in q
    with pytest.raises(SessionError, match="already skipped"):
        session.skip_question("q1")
    with pytest.raises(SessionError, match="already skipped"):
        session.answer_question("q1", [], "after all")
    with pytest.raises(SessionError, match="no question"):
        session.skip_question("q9")
    session.add_question("Why?")
    session.answer_question("q2", [], "because")
    with pytest.raises(SessionError, match="already answered"):
        session.skip_question("q2")


def test_format_skip_batch(session):
    session.add_question("Which  files?", ["a.py", "b.py"])
    b = session.skip_question("q1")
    out = format_batch("kv-cache", b, session.read_plan()["outline"], session.read_questions())
    assert "action: answer (the user skipped agent question q1 from the page)" in out
    assert "q1 skipped « Which files? » (no answer: use your default)" in out


def test_answer_batch_needs_answers(session):
    with pytest.raises(SessionError):
        session.add_batch([], action="answer")
    with pytest.raises(SessionError):
        session.add_batch([{"text": "a"}], answers=[{"question": "q1", "choices": [], "text": "x"}])


def test_format_answer_batch(session):
    session.add_question("Which  files?", ["a.py", "b.py"], multi=True)
    session.add_question("Why?")
    b1 = session.answer_question("q1", ["a.py", "b.py"], "and the tests")
    b2 = session.answer_question("q2", [], "because")
    outline, questions = session.read_plan()["outline"], session.read_questions()
    out = format_batch("kv-cache", b1, outline, questions)
    assert "action: answer (the user answered agent question q1 from the page)" in out
    assert "answer to q1 « Which files? »: a.py, b.py — and the tests" in out
    assert "answer to q2 « Why? »: because" in format_batch("kv-cache", b2, outline, questions)


def test_a_batch_resets_the_highlight_baseline(session):
    session.read_seen(session.read_sections())  # the page loads the first texts
    (session.sections_dir / "s1.md").write_text("L'attention, réécrite.")
    (session.sections_dir / "s2.md").write_text("Le cache, réécrit.")
    session.mark_seen({"s2": "Le cache, réécrit."})  # « mark read » on one section
    seen = session.read_seen(session.read_sections())
    assert seen["s1"] == "L'attention." and seen["s2"] == "Le cache, réécrit."
    session.add_question("Why?")
    session.answer_question("q1", [], "because")  # an answer is a batch too
    assert session.read_seen(session.read_sections()) == session.read_sections()


@pytest.fixture
def ordered(tmp_path):
    """A session whose lexicon breaks the precedence rule in every way the check finds."""
    s = Session("kkt", tmp_path)
    s.create("KKT")
    plan = s.read_plan()
    plan["outline"] = [{"id": "a", "title": "Rules"}, {"id": "b", "title": "KKT"},
                       {"id": "c", "title": "Convexity"}]  # fmt: skip
    plan["lexicon"] = [
        {"term": "rule", "section": "a", "definition": "a constraint on a convex problem"},
        {"term": "KKT conditions", "section": "b", "definition": "optimality test",
         "tip": "Holds at the optimum of a Convex Problem."},
        {"term": "convex problem", "section": "c", "definition": "bowl-shaped"},
        {"term": "ghost", "section": "zz", "definition": "uses convex problem"},
    ]  # fmt: skip
    s.plan_path.write_text(json.dumps(plan))
    (s.sections_dir / "a.md").write_text(
        "Rules and a ruler. The kkt conditions come later. `convex problem` in code.\n"
    )
    (s.sections_dir / "b.md").write_text("A rule; the KKT conditions.")
    (s.sections_dir / "c.md").write_text("A convex problem.")
    return s


def test_check_finds_forward_references_and_early_uses(ordered):
    problems = ordered.check_precedence(write=False)
    found = {(p["issue"], p["term"], p["section"], p["field"], p["other"]) for p in problems}
    assert found == {
        ("forward", "rule", "a", "definition", "convex problem"),
        ("forward", "KKT conditions", "b", "tip", "convex problem"),
        ("early", "KKT conditions", "a", "", ""),
    }
    assert not ordered.audit_path.exists()


def test_check_matches_whole_words_only(ordered):
    # With « rule » introduced in section 3, section 2's « A rule; » is an early use,
    # section 1's « Rules » and « ruler » are not, nor is a term inside inline code.
    plan = ordered.read_plan()
    plan["lexicon"][0]["section"] = "c"
    ordered.plan_path.write_text(json.dumps(plan))
    early = {(p["term"], p["section"]) for p in ordered.check_precedence(write=False)
             if p["issue"] == "early"}  # fmt: skip
    assert early == {("rule", "b"), ("KKT conditions", "a")}


def test_check_reports_no_early_use_in_an_overview_section(ordered):
    # Section 1 names « KKT conditions », whose home is section 2: an overview may.
    plan = ordered.read_plan()
    plan["outline"][0]["overview"] = True
    ordered.plan_path.write_text(json.dumps(plan))
    issues = {(p["issue"], p["term"]) for p in ordered.check_precedence(write=False)}
    assert ("early", "KKT conditions") not in issues
    assert ("forward", "rule") in issues


def test_check_reports_no_early_use_in_a_scoping_section(ordered):
    # The drawing names « KKT conditions », whose entry's home section the planner set
    # from the scoping section to section 2: the drawing may, section 1 may not.
    plan = ordered.read_plan()
    plan["outline"].insert(0, {"id": "scoping", "title": "Scoping", "part": "scoping"})
    ordered.plan_path.write_text(json.dumps(plan))
    (ordered.sections_dir / "scoping.html").write_text(
        '<p id="e1">The KKT conditions test a convex problem.</p>'
    )
    early = {(p["term"], p["section"]) for p in ordered.check_precedence(write=False)
             if p["issue"] == "early"}  # fmt: skip
    assert early == {("KKT conditions", "a")}


def test_plan_refuses_an_overview_that_is_not_a_boolean(session):
    with pytest.raises(SessionError, match="overview"):
        session.write_plan(outline=[{"id": "a", "title": "A", "overview": "yes"}])


def test_check_reports_a_waiting_question_whose_anchor_left_the_outline(session):
    session.add_question("Evict what?", section="s2")
    session.add_question("Cache what?", section="s2")
    session.add_question("Level?", section="s2")
    session.unclear_question("q2")
    session.answer_question("q3", [], "low")
    plan = session.read_plan()
    plan["outline"] = [s for s in plan["outline"] if s["id"] != "s2"]
    session.plan_path.write_text(json.dumps(plan))
    problems = [p for p in session.check_sections() if p["issue"] == "stale-anchor"]
    gone = "a section the outline no longer has: re-anchor it with view-concept anchor"
    assert [(p["section"], p["at"], p["note"]) for p in problems] == [
        ("s2", "·", f"q1 (open) waits on it, {gone}"),
        ("s2", "·", f"q2 (deferred) waits on it, {gone}"),
    ]


def test_check_skips_entries_outside_the_outline(ordered):
    assert all(p["term"] != "ghost" for p in ordered.check_precedence(write=False))


def test_check_writes_audit_and_reruns_idempotently(ordered):
    mine = {"term": "bowl-shaped", "section": "c", "issue": "metaphor", "note": "n"}
    stale = {"term": "old", "section": "a", "issue": "early", "note": "introduced in section 9"}
    ordered.audit_path.write_text(json.dumps([mine, stale]))
    ordered.check_precedence()
    first = ordered.read_audit()
    ordered.check_precedence()
    assert ordered.read_audit() == first
    assert first[0] == mine and stale not in first
    assert {"term": "KKT conditions", "section": "b", "issue": "forward",
            "note": "tip uses «convex problem» (section 3)"} in first  # fmt: skip
    assert {"term": "KKT conditions", "section": "a", "issue": "early",
            "note": "introduced in section 2"} in first  # fmt: skip
    assert len(first) == 4


def test_fingerprint_follows_what_a_published_page_shows(session):
    before = session.fingerprint()
    assert session.fingerprint() == before  # stable
    session.add_batch([{"section": "s1", "text": "a comment"}])
    session.mark_seen({"s1": "older text"})
    assert session.fingerprint() == before  # comments and highlights do not count
    (session.sections_dir / "s2.md").write_text("Le cache, réécrit.")
    assert session.fingerprint() != before


def test_fingerprint_leaves_out_refactor_sections(session):
    before = session.fingerprint()
    plan = session.read_plan()
    plan["outline"].append({"id": "r1", "title": "Refactor", "part": 2})
    session.plan_path.write_text(json.dumps(plan))
    (session.sections_dir / "r1.md").write_text("Part 2.")
    assert session.fingerprint() == before


def test_fingerprint_follows_the_lexicon(session):
    before = session.fingerprint()
    plan = session.read_plan()
    plan["lexicon"][0]["tip"] = "un vecteur, développé"
    session.plan_path.write_text(json.dumps(plan))
    assert session.fingerprint() != before


def test_published_sections_in_outline_order(session):
    plan = session.read_plan()
    plan["outline"].insert(0, {"id": "s0", "title": "Unwritten"})
    session.plan_path.write_text(json.dumps(plan))
    rows = session.published_sections()
    assert [(r["id"], r["number"], r["title"]) for r in rows] == [
        ("s1", 2, "Attention"),
        ("s2", 3, "Cache"),
    ]


def test_out_of_date(session):
    assert session.read_published() == {} and not session.is_out_of_date()
    before = session.signature()
    record = session.write_published("https://x.github.io/e/kv-cache/", session.fingerprint())
    assert session.read_published() == record and set(record) == {"url", "at", "fingerprint"}
    assert session.signature() != before  # the page re-renders its buttons
    assert not session.is_out_of_date()
    (session.sections_dir / "s1.md").write_text("L'attention, réécrite.")
    assert session.is_out_of_date()
    session.delete_published()
    assert session.read_published() == {} and not session.is_out_of_date()


def test_write_plan_keeps_the_other_fields(tmp_path):
    s = Session("x", tmp_path)
    s.create("X", "rework the gate", kind="code", repo=str(tmp_path), base="main")
    s.write_plan(outline=[{"id": "s1", "title": "Today", "earns": "e"}])
    s.write_plan(lexicon=[{"term": "gate", "section": "s1", "definition": "d"}])
    plan = s.read_plan()
    assert plan["initial_request"] == "rework the gate" and plan["base"] == "main"
    assert plan["outline"][0]["id"] == "s1" and plan["lexicon"][0]["term"] == "gate"
    with pytest.raises(SessionError, match="no section: s9"):
        s.write_plan(lexicon=[{"term": "x", "section": "s9"}])
    with pytest.raises(SessionError, match="unique"):
        s.write_plan(outline=[{"id": "s1", "title": "A"}, {"id": "s1", "title": "B"}])
    with pytest.raises(SessionError, match="earns over"):
        s.write_plan(outline=[{"id": "s1", "title": "A", "earns": "x" * (EARNS_MAX + 1)}])
    with pytest.raises(SessionError, match="nothing to write"):
        s.write_plan()
    with pytest.raises(SessionError, match="unknown term kind for x"):
        s.write_plan(lexicon=[{"term": "x", "section": "s1", "kind": "borrowed"}])
    # a refused write changes nothing
    assert s.read_plan()["lexicon"] == [{"term": "gate", "section": "s1", "definition": "d"}]
    s.write_plan(lexicon=[{"term": "gate", "section": "s1", "kind": "peripheral"}])
    assert s.read_plan()["lexicon"][0]["kind"] == "peripheral"


def test_unimplemented_changes_follow_the_last_implementer_run(tmp_path):
    s = Session("gate", tmp_path)
    s.create("The gate", kind="code", repo=str(tmp_path), workflow="build-feature")
    s.add_change("gate split")
    s.add_change("threshold renamed")
    assert s.unimplemented_changes() == []  # the model is not approved yet
    s.add_batch([], action="approve-model")
    assert [d["id"] for d in s.unimplemented_changes()] == ["m1", "m2"]
    s.mark_implemented("m1")
    assert s.implemented_through() == "m1"
    assert [d["id"] for d in s.unimplemented_changes()] == ["m2"]
    s.mark_implemented("m2")
    assert s.unimplemented_changes() == []
    with pytest.raises(SessionError, match="comes before m2"):
        s.mark_implemented("m1")
    with pytest.raises(SessionError, match="no change 'm3'"):
        s.mark_implemented("m3")


def test_an_explanation_has_no_unimplemented_changes(session):
    session.add_change("renamed")
    session.add_batch([], action="approve-model")
    assert session.unimplemented_changes() == []


def test_an_html_section_is_read_from_its_html_file(session):
    (session.sections_dir / "s3.html").write_text("<p>Une figure.</p>")
    assert session.read_sections()["s3"] == "<p>Une figure.</p>"
    assert session.html_sections() == {"s3"}
    assert session.two_file_sections() == []


def test_the_html_file_wins_over_the_md_file(session):
    (session.sections_dir / "s1.html").write_text("<p>Réécrite en HTML.</p>")
    assert session.read_sections()["s1"] == "<p>Réécrite en HTML.</p>"
    assert session.two_file_sections() == ["s1"]


def test_an_html_section_changes_the_signature(session):
    before = session.signature()
    (session.sections_dir / "s3.html").write_text("<p>x</p>")
    assert session.signature() != before


def test_the_visible_text_of_an_html_section_counts_for_the_precedence_check(ordered):
    (ordered.sections_dir / "a.md").unlink()
    (ordered.sections_dir / "a.html").write_text(
        "<style>.convex-problem{}</style><svg><text>a convex problem</text></svg>"
        "<script>label('rule')</script>"
    )
    early = {(p["term"], p["section"]) for p in ordered.check_precedence(write=False)
             if p["issue"] == "early"}  # fmt: skip
    assert ("convex problem", "a") in early
    assert ordered.read_prose()["a"] == "a convex problem"


def test_project_of_groups_worktrees_under_their_main_checkout(tmp_path):
    import subprocess

    main = tmp_path / "repo"
    main.mkdir()
    git = ["git", "-C", str(main), "-c", "user.email=a@b", "-c", "user.name=a"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "init"], check=True)
    tree = main / ".claude" / "worktrees" / "feat"
    subprocess.run([*git, "worktree", "add", "-q", str(tree)], check=True)
    assert project_of(str(main.resolve())) == str(main.resolve())
    assert project_of(str(tree.resolve())) == str(main.resolve())
    # a removed worktree is cut at its worktrees folder
    assert project_of("/gone/repo/.claude/worktrees/x") == "/gone/repo"
    assert project_of("") == ""


# ---- the banner computed from the files ----


def _touch(path, t):
    """Set a file's modification time."""
    os.utime(path, (t, t))


def _bare(session):
    """The fixture session with no section file yet."""
    for p in session.sections_dir.glob("*.md"):
        p.unlink()
    return session


def test_writing_run_keeps_its_start_and_grows_its_set(session):
    first = session.write_status("writing", ["s1"])
    again = session.write_status("writing", ["s2"])
    assert again["run"]["start"] == first["run"]["start"]
    assert again["run"]["set"] == ["s1", "s2"]
    session.write_status("audit")
    assert "run" not in session.read_status()
    assert session.write_status("writing")["run"]["start"] > first["run"]["start"]


def test_a_run_that_names_no_section_takes_those_with_no_file(session):
    (session.sections_dir / "s1.md").unlink()
    assert session.write_status("writing")["run"]["set"] == ["s1"]
    session.write_status("idle")
    (session.sections_dir / "s1.md").write_text("x")
    assert session.write_status("writing")["run"]["set"] == ["s1", "s2"]  # all have a file


def test_run_progress_counts_files_changed_since_its_start(session):
    st = session.write_status("writing", ["s2", "s1"])
    shown = session.shown_status()
    assert shown["shown"] == "writing" and not shown["derived"]
    assert shown["run"]["set"] == ["s1", "s2"] and shown["run"]["written"] == []
    _touch(session.sections_dir / "s2.md", st["at"] + 5)
    assert session.shown_status()["run"]["written"] == ["s2"]


def test_a_new_section_file_is_a_trace_of_writing(session):
    _bare(session)
    st = session.write_status("awaiting-answer")
    (session.sections_dir / "s2.md").write_text("x")
    _touch(session.sections_dir / "s2.md", st["at"] + 5)
    shown = session.shown_status()
    assert shown["phase"] == "awaiting-answer" and shown["shown"] == "writing"
    assert shown["derived"] and shown["run"]["set"] == ["s1", "s2"]
    assert shown["run"]["written"] == ["s2"]  # the file that revealed the run counts


def test_a_rewritten_section_is_no_trace(session):
    st = session.write_status("awaiting-answer")
    _touch(session.sections_dir / "s1.md", st["at"] + 5)
    assert session.shown_status()["shown"] == "awaiting-answer"


def test_a_plan_change_is_a_trace_of_planning_only_with_no_section(session):
    _bare(session)
    st = session.write_status("awaiting-approval")
    _touch(session.plan_path, st["at"] + 5)
    assert session.shown_status()["shown"] == "planning"
    session.write_status("scoping")  # scoping drafts the outline: no trace there
    _touch(session.plan_path, session.read_status()["at"] + 5)
    assert session.shown_status()["shown"] == "scoping"
    (session.sections_dir / "s1.md").write_text("x")
    st = session.write_status("awaiting-model")
    _touch(session.plan_path, st["at"] + 5)
    assert session.shown_status()["shown"] == "awaiting-model"


def test_an_audit_change_is_a_trace_of_the_audit_unless_sections_are_left(session):
    st = session.write_status("writing", ["s1", "s2"])
    session.audit_path.write_text("[]")
    _touch(session.audit_path, st["at"] + 5)
    assert session.shown_status()["shown"] == "writing"  # the writer's check, mid-run
    for sid in ("s1", "s2"):
        _touch(session.sections_dir / f"{sid}.md", st["at"] + 3)
    assert session.shown_status()["shown"] == "audit"


def test_a_status_without_files_derives_nothing(session):
    old = {"phase": "idle", "since": "2020-01-01T00:00:00+00:00"}
    session.status_path.write_text(json.dumps(old))
    assert session.shown_status()["shown"] == "idle"


def test_scoping_done_is_cleared_by_a_question_or_a_batch(session):
    with pytest.raises(SessionError):
        session.write_status("writing", done=True)
    session.write_status("scoping", done=True)
    assert session.read_status()["done"] and session.shown_status()["scoping_done"]
    st = session.read_status()
    st["since"] = "2020-01-01T00:00:00+00:00"
    session.status_path.write_text(json.dumps(st))
    session.add_question("Which one?")
    assert not session.shown_status()["scoping_done"]
    session.write_status("scoping", done=True)
    assert session.shown_status()["scoping_done"]
    st = session.read_status()
    st["since"] = "2020-01-01T00:00:00+00:00"
    session.status_path.write_text(json.dumps(st))
    session.questions_path.unlink()
    session.add_batch([{"text": "hi"}])
    assert not session.shown_status()["scoping_done"]


def test_last_activity_counts_only_what_the_agent_writes(session):
    for p in [*session.sections_dir.glob("*.md"), session.plan_path]:
        _touch(p, 1_000_000)
    assert session.last_activity() == "1970-01-12T13:46:40+00:00"
    session.add_batch([{"text": "hi"}])  # the page's write
    session.mark_seen({"s1": "x"})
    assert session.last_activity() == "1970-01-12T13:46:40+00:00"
    session.resolve(["c1"])
    assert session.last_activity() > "2000"


def test_batch_progress_turns_done_from_the_end_of_run_record(session):
    assert session.batch_progress() is None
    b1 = session.add_batch([{"text": "hi"}])
    progress = session.batch_progress()
    assert progress and progress["id"] == b1["id"] and progress["state"] == "processing"
    # The watch delivering it, or the agent writing a file, does not end it.
    session.cursor_path.write_text(str(session.inbox_path.stat().st_size))
    (session.sections_dir / "s1.md").write_text("new")
    assert session.batch_progress()["state"] == "processing"
    session.record_batch_done(b1["id"])
    assert session.batch_progress()["state"] == "done"
    # A new batch is processing again, the record naming an earlier one.
    b2 = session.add_batch([{"text": "again"}])
    progress = session.batch_progress()
    assert progress and progress["id"] == b2["id"] and progress["state"] == "processing"
    session.record_batch_done(b2["id"])
    assert session.batch_progress()["state"] == "done"


def test_record_batch_done_refuses_an_unknown_batch(session):
    with pytest.raises(SessionError):
        session.record_batch_done("b9")


# ---- the Doc tab ----


@pytest.fixture
def docs_review(tmp_path):
    """A feature on a repo (tmp_path/repo) with two docs."""
    repo = tmp_path / "repo"
    (repo / "docs").mkdir(parents=True)
    (repo / "README.md").write_text("# Tool\n\nThe keys 1 to 4.\n")
    (repo / "docs" / "reference.md").write_text("# Reference\n\nTabs and keys.\n")
    s = Session("doc-tab", tmp_path / "sessions")
    s.create("Doc tab", kind="code", repo=str(repo), base="main")
    return s


def test_the_doc_set_keeps_a_reason_per_doc(docs_review):
    s = docs_review
    assert s.read_doc_set() == {"docs": [], "removed": []}
    s.add_doc("./docs/reference.md", "describes  the tabs")
    s.add_doc("README.md", "the install")
    s.add_doc("docs/reference.md", "describes the tabs and keys")
    assert s.read_doc_set()["docs"] == [
        {"path": "docs/reference.md", "reason": "describes the tabs and keys"},
        {"path": "README.md", "reason": "the install"},
    ]


def test_a_minor_doc_keeps_its_reason_and_diff_size_until_made_major(docs_review):
    s = docs_review
    s.add_doc("docs/reference.md", "the tabs")
    s.set_minor("docs/reference.md", "adds  a name to a list", 1, 1)
    entry = {"path": "docs/reference.md", "reason": "the tabs", "minor": "adds a name to a list",
             "diff": {"added": 1, "removed": 1}}  # fmt: skip
    assert s.read_doc_set()["docs"] == [entry]
    # A refresh of the reason keeps the class.
    s.add_doc("docs/reference.md", "the tabs and keys")
    assert s.read_doc_set()["docs"] == [{**entry, "reason": "the tabs and keys"}]
    s.set_major("docs/reference.md")
    assert s.read_doc_set()["docs"] == [{"path": "docs/reference.md",
                                         "reason": "the tabs and keys"}]  # fmt: skip
    with pytest.raises(SessionError, match="not in the doc set"):
        s.set_minor("README.md", "why", 0, 0)
    with pytest.raises(SessionError, match="needs its reason"):
        s.set_minor("docs/reference.md", " ", 0, 0)
    with pytest.raises(SessionError, match="0 or more"):
        s.set_minor("docs/reference.md", "why", -1, 0)


def test_a_readme_carries_its_failure_indicator(docs_review):
    s = docs_review
    s.add_doc("README.md", "the install")
    s.add_doc("docs/reference.md", "the tabs")
    s.set_failing("README.md", 3, 6, structure=True)
    s.add_doc("README.md", "the install, again")
    assert s.read_doc_set()["docs"][0]["failing"] == {"fail": 3, "total": 6, "structure": True}
    with pytest.raises(SessionError, match="not a README.md"):
        s.set_failing("docs/reference.md", 1, 2)
    with pytest.raises(SessionError, match="fail <= total"):
        s.set_failing("README.md", 7, 6)
    s.set_failing("README.md", None)
    assert "failing" not in s.read_doc_set()["docs"][0]


def _commit(repo, path, when, committed=None):
    """Commit file `path` of `repo`, its author date `when` (an ISO time) and its
    committer date `committed`, `when` by default."""
    import subprocess

    git = ["git", "-C", str(repo), "-c", "user.email=a@b", "-c", "user.name=a"]
    env = {**os.environ, "GIT_COMMITTER_DATE": committed or when, "GIT_AUTHOR_DATE": when}
    subprocess.run([*git, "add", path], check=True)
    subprocess.run([*git, "commit", "-q", "-m", path], check=True, env=env)


@pytest.fixture
def branch_docs(tmp_path):
    """A feature on a git repo: README.md on main, src/README.md added on the
    branch by a code commit, before any doc pass. That commit's committer date is
    late, as a rebase after the doc pass would leave it: only its author date tells
    when the doc was added."""
    import subprocess

    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    (repo / "README.md").write_text("# Tool\n")
    _commit(repo, "README.md", "2001-01-01T00:00:00+00:00")
    subprocess.run(["git", "-C", str(repo), "checkout", "-q", "-b", "feat"], check=True)
    (repo / "src" / "README.md").write_text("# src\n")
    _commit(repo, "src/README.md", "2001-01-02T00:00:00+00:00", "2099-01-02T00:00:00+00:00")
    s = Session("doc-pass", tmp_path / "sessions")
    s.create("Doc pass", kind="code", repo=str(repo), base="main")
    for p in ("README.md", "src/README.md", "lib/README.md", "new/README.md"):
        s.add_doc(p, "why")
    return s


def test_a_doc_the_doc_pass_creates_is_never_minor_and_has_no_indicator(branch_docs):
    s = branch_docs
    repo = s.repo_dir()
    # Before « Write docs », a doc new on the branch came with the code: it may be minor.
    s.set_minor("src/README.md", "a name", 1, 0)
    s.set_failing("src/README.md", 1, 4)
    s.add_batch([], action="write-docs")
    (repo / "lib").mkdir()
    (repo / "lib" / "README.md").write_text("# lib\n")
    _commit(repo, "lib/README.md", "2099-01-01T00:00:00+00:00")  # the doc pass commit
    assert not s.created_by_doc_pass("README.md")
    assert not s.created_by_doc_pass("src/README.md")  # added before the doc pass
    assert s.created_by_doc_pass("lib/README.md")
    assert s.created_by_doc_pass("new/README.md")  # not written yet
    s.set_minor("README.md", "a name", 1, 1)
    s.set_minor("src/README.md", "a name", 1, 1)
    with pytest.raises(SessionError, match="lib/README.md is new: a doc the doc pass creates"):
        s.set_minor("lib/README.md", "a name", 1, 0)
    with pytest.raises(SessionError, match="new/README.md is new"):
        s.set_minor("new/README.md", "a name", 1, 0)
    with pytest.raises(SessionError, match="has no indicator"):
        s.set_failing("lib/README.md", 1, 4)
    s.set_failing("lib/README.md", None)  # --clear stays allowed
    # Written and not committed yet, once the doc pass started: created by it.
    (repo / "new").mkdir()
    (repo / "new" / "README.md").write_text("# new\n")
    assert s.created_by_doc_pass("new/README.md")


def test_in_a_docs_review_every_doc_new_on_the_branch_is_created(branch_docs, tmp_path):
    s = Session("docs-review", tmp_path / "sessions")
    s.create("Docs", kind="code", repo=str(branch_docs.repo_dir()), workflow="review-docs",
             base="main")  # fmt: skip
    s.add_doc("src/README.md", "why")
    assert s.created_by_doc_pass("src/README.md")
    with pytest.raises(SessionError, match="is new"):
        s.set_minor("src/README.md", "a name", 1, 0)


def test_the_doc_set_takes_the_write_order(docs_review):
    s = docs_review
    for p in ("README.md", "docs/reference.md", "CLAUDE.md"):
        s.add_doc(p, "why")
    s.set_minor("docs/reference.md", "a name", 1, 1)
    s.order_docs(["docs/reference.md", "./CLAUDE.md", "README.md"])
    docs = s.read_doc_set()["docs"]
    assert [d["path"] for d in docs] == ["docs/reference.md", "CLAUDE.md", "README.md"]
    assert docs[0]["minor"] == "a name"
    with pytest.raises(SessionError, match="missing: README.md"):
        s.order_docs(["docs/reference.md", "CLAUDE.md"])
    with pytest.raises(SessionError, match="not in the doc set: x.md"):
        s.order_docs(["docs/reference.md", "CLAUDE.md", "README.md", "x.md"])
    with pytest.raises(SessionError, match="each doc once"):
        s.order_docs(["README.md", "README.md", "CLAUDE.md", "docs/reference.md"])


def test_a_readme_rewritten_in_full_keeps_its_missing_facts(docs_review):
    s = docs_review
    s.add_doc("README.md", "the install")
    s.add_doc("docs/reference.md", "the tabs")
    assert s.read_missing_facts() == {}
    f1 = s.add_missing_fact("README.md", "Run  serve --port 8000.", "leave", "the code says open",
                            passage=4)  # fmt: skip
    f2 = s.add_missing_fact("./README.md", "Offline, maths shows as TeX.", "keep", "a link")
    assert f1 == {"id": "f1", "fact": "Run serve --port 8000.", "passage": 4, "proposal": "leave",
                  "reason": "the code says open", "state": "pending", "part": "readme"}  # fmt: skip
    assert f2["id"] == "f2" and f2["passage"] is None
    assert s.mark_missing_fact("f2", "kept")["state"] == "kept"
    assert [f["state"] for f in s.read_missing_facts()["README.md"]] == ["pending", "kept"]
    with pytest.raises(SessionError, match="not a README.md"):
        s.add_missing_fact("docs/reference.md", "x", "keep", "y")
    with pytest.raises(SessionError, match="not in the doc set"):
        s.add_missing_fact("src/README.md", "x", "keep", "y")
    with pytest.raises(SessionError, match="proposal is one of"):
        s.add_missing_fact("README.md", "x", "maybe", "y")
    with pytest.raises(SessionError, match="state is one of"):
        s.mark_missing_fact("f1", "done")
    with pytest.raises(SessionError, match="no missing fact"):
        s.mark_missing_fact("f9", "left")
    with pytest.raises(SessionError, match="part is one of"):
        s.add_missing_fact("README.md", "x", "keep", "y", part="usage")
    # A new full rewrite replaces the list.
    assert s.clear_missing_facts("README.md", "readme") == 2
    assert s.read_missing_facts() == {}


def test_each_skill_clears_only_the_missing_facts_of_its_own_part(docs_review):
    s = docs_review
    s.add_doc("README.md", "the install")
    s.add_missing_fact("README.md", "Results before September differ.", "keep", "a", part="model")
    s.add_missing_fact("README.md", "The map cited legacy_eval.py.", "leave", "gone")
    # A fact recorded without a part, as before parts existed, is write-readme's.
    data = s.read_missing_facts()
    del data["README.md"][1]["part"]
    s.missing_facts_path.write_text(json.dumps(data))
    # document-feature rewrites the folder model again: write-readme's fact stays.
    assert s.clear_missing_facts("README.md", "model") == 1
    s.add_missing_fact("README.md", "Old results counted all clips.", "keep", "b", part="model")
    assert [f["id"] for f in s.read_missing_facts()["README.md"]] == ["f2", "f3"]
    # A rewrite request: write-readme's facts go, document-feature's stay.
    assert s.clear_missing_facts("README.md", "readme") == 1
    assert [f["id"] for f in s.read_missing_facts()["README.md"]] == ["f3"]
    assert s.clear_missing_facts("README.md", "readme") == 0
    with pytest.raises(SessionError, match="part is one of"):
        s.clear_missing_facts("README.md", "all")


def test_a_readme_out_of_the_doc_set_loses_its_missing_facts(docs_review):
    s = docs_review
    s.add_doc("README.md", "the install")
    s.add_doc("docs/README.md", "the docs")
    s.add_missing_fact("README.md", "Run serve.", "leave", "the code says open")
    s.add_missing_fact("docs/README.md", "Tabs.", "keep", "a link")
    s.remove_doc("README.md")
    assert list(s.read_missing_facts()) == ["docs/README.md"]
    s.add_doc("README.md", "the install")
    assert "README.md" not in s.read_missing_facts()


def test_a_comment_on_a_missing_fact_names_the_fact(docs_review):
    s = docs_review
    s.add_doc("README.md", "the install")
    s.add_missing_fact("README.md", "Run serve.", "leave", "the code says open")
    b = s.add_batch([{"section": "doc:README.md", "quote": "Run serve.", "text": "keep it",
                      "fact": "f1"}])  # fmt: skip
    assert b["comments"][0]["fact"] == "f1"
    assert "[c1] (doc README.md · fact f1) « Run serve. »" in format_batch("doc-tab", b, [])
    with pytest.raises(SessionError, match="anchored to its README"):
        s.add_batch([{"section": "doc:", "text": "x", "fact": "f1"}])
    with pytest.raises(SessionError, match="anchored to its README"):
        s.add_batch([{"section": "doc:README.md", "text": "x", "fact": "c1"}])
    # A comment with no fact keeps no field for it.
    assert "fact" not in s.add_batch([{"section": "doc:README.md", "text": "x"}])["comments"][0]
    # Ids go on past a cleared list: the sent comment still names f1.
    s.clear_missing_facts("README.md", "readme")
    assert s.add_missing_fact("README.md", "x", "keep", "y")["id"] == "f2"


def test_a_draft_on_a_missing_fact_keeps_the_fact(docs_review):
    s = docs_review
    s.save_draft({"id": "d1", "section": "doc:README.md", "quote": "Run serve.", "text": "a",
                  "fact": "f1"})  # fmt: skip
    s.save_draft({"id": "d2", "section": "doc:README.md", "text": "b"})
    drafts = s.read_drafts()["drafts"]
    assert drafts[0]["fact"] == "f1" and "fact" not in drafts[1]


def test_a_fact_id_named_by_a_draft_never_serves_again(docs_review):
    s = docs_review
    s.add_doc("README.md", "the install")
    s.add_missing_fact("README.md", "Run serve.", "leave", "the code says open")
    s.add_missing_fact("README.md", "Offline.", "keep", "a link")
    s.save_draft({"id": "d1", "section": "doc:README.md", "quote": "Offline.", "text": "a",
                  "fact": "f2"})  # fmt: skip
    s.clear_missing_facts("README.md", "readme")
    assert s.add_missing_fact("README.md", "x", "keep", "y")["id"] == "f3"
    # A side thread on a fact counts the same.
    s.new_thread("doc:README.md", "x", fact="f7")
    assert s.add_missing_fact("README.md", "z", "keep", "y")["id"] == "f8"


@pytest.mark.parametrize("path", ["/etc/passwd", "../other/README.md", "docs/../../x.md", " "])
def test_a_doc_of_the_doc_set_stays_inside_the_repo(docs_review, path):
    with pytest.raises(SessionError):
        docs_review.add_doc(path, "why")


def test_a_doc_the_user_removed_comes_back_only_when_the_user_asks(docs_review):
    s = docs_review
    s.add_doc("README.md", "the install")
    s.remove_doc("README.md", user=True)
    assert s.read_doc_set() == {"docs": [], "removed": ["README.md"]}
    with pytest.raises(SessionError, match="removed by the user"):
        s.add_doc("README.md", "the install")
    s.add_doc("README.md", "the install", user=True)
    assert s.read_doc_set() == {"docs": [{"path": "README.md", "reason": "the install"}],
                                "removed": []}  # fmt: skip


def test_a_doc_back_in_the_doc_set_starts_with_no_highlight(docs_review):
    s = docs_review
    s.add_doc("README.md", "the install")
    s.read_seen(s.doc_texts())
    s.remove_doc("README.md", user=True)
    assert "doc:README.md" not in json.loads(s.seen_path.read_text())
    (s.repo_dir() / "README.md").write_text("rewritten while out")
    s.add_doc("README.md", "the install", user=True)
    assert s.read_seen(s.doc_texts())["doc:README.md"] == "rewritten while out"


def test_the_doc_set_anchor_names_no_section(docs_review):
    s = docs_review
    with pytest.raises(SessionError, match="may not start with 'doc:'"):
        s.write_plan(outline=[{"id": "doc:x", "title": "X"}])
    s.write_plan(outline=[{"id": "doc-set", "title": "Who keeps the doc list"}])
    b = s.add_batch([
        {"section": "doc-set", "quote": "", "text": "on the section"},
        {"section": "doc:", "quote": "", "text": "on the list"},
    ])  # fmt: skip
    text = format_batch("doc-tab", b, s.read_plan()["outline"])
    assert "[c1] §1 (doc-set)" in text and "[c2] (doc set)" in text


def test_an_agent_removes_a_doc_without_recording_it(docs_review):
    s = docs_review
    s.add_doc("README.md", "the install")
    s.remove_doc("README.md")
    assert s.read_doc_set() == {"docs": [], "removed": []}
    with pytest.raises(SessionError, match="not in the doc set"):
        s.remove_doc("README.md")


def test_a_doc_is_read_from_the_worktree_and_missing_reads_as_none(docs_review):
    s = docs_review
    s.add_doc("README.md", "the install")
    s.add_doc("docs/new.md", "created by the branch")
    assert s.read_docs() == {"README.md": "# Tool\n\nThe keys 1 to 4.\n", "docs/new.md": None}
    (s.repo_dir() / "README.md").write_text("edited in an editor")
    assert s.read_docs()["README.md"] == "edited in an editor"
    assert s.doc_texts() == {"doc:README.md": "edited in an editor"}


def test_a_doc_without_a_repo_reads_as_missing(session):
    session.add_doc("README.md", "the install")
    assert session.read_docs() == {"README.md": None}


def test_editing_a_doc_changes_the_signature(docs_review):
    s = docs_review
    before = s.signature()
    s.add_doc("README.md", "the install")
    listed = s.signature()
    assert listed != before
    readme = s.repo_dir() / "README.md"
    readme.write_text("a longer text than before")
    assert s.signature() != listed


def test_a_batch_moves_the_docs_baselines_keyed_by_path(docs_review):
    s = docs_review
    s.add_doc("README.md", "the install")
    assert s.read_seen(s.doc_texts()) == {"doc:README.md": "# Tool\n\nThe keys 1 to 4.\n"}
    (s.repo_dir() / "README.md").write_text("rewritten")
    s.add_batch([{"section": "doc:README.md", "quote": "keys", "text": "1 to 5"}])
    assert json.loads(s.seen_path.read_text())["doc:README.md"] == "rewritten"


def test_a_comment_on_a_doc_is_printed_with_its_path(docs_review):
    s = docs_review
    b = s.add_batch([
        {"section": "doc:docs/reference.md", "quote": "the keys 1, 2,\n3 and 4", "text": "5 keys"},
        {"section": "doc:", "quote": "README.md", "text": "remove it"},
    ])  # fmt: skip
    text = format_batch("doc-tab", b, [])
    assert "[c1] (doc docs/reference.md) « the keys 1, 2, 3 and 4 »\n    5 keys" in text
    assert "[c2] (doc set) « README.md »\n    remove it" in text


def test_a_stale_passage_shows_while_its_quote_is_in_the_doc(docs_review):
    s = docs_review
    with pytest.raises(SessionError, match="not in the doc set"):
        s.add_stale("README.md", "The keys", "five now")
    s.add_doc("README.md", "the install")
    with pytest.raises(SessionError, match="quote is not in"):
        s.add_stale("README.md", "The tabs", "five now")
    flag = s.add_stale("README.md", "The keys\n1 to 4", "five keys now", section="sheet")
    assert flag["id"] == "s1" and flag["section"] == "sheet"
    assert [f["id"] for f in s.shown_stale()] == ["s1"]
    (s.repo_dir() / "README.md").write_text("The keys 1 to 5.")
    assert s.shown_stale() == [] and len(s.read_stale()) == 1
    assert s.add_stale("README.md", "1 to 5", "fine")["id"] == "s2"
    s.drop_stale(["s1"])
    assert [f["id"] for f in s.read_stale()] == ["s2"]
    assert s.add_stale("README.md", "keys", "again")["id"] == "s3"
    with pytest.raises(SessionError, match="no stale passage s9"):
        s.drop_stale(["s9"])


def test_write_docs_carries_then_pr_only_when_true(session):
    b = session.add_batch([], action="write-docs")
    assert "then_pr" not in b
    assert (
        format_batch("kv-cache", b, [])
        .splitlines()[1]
        .startswith("action: write-docs (the user asked for the doc pass: the documenter refreshes")
    )
    b = session.add_batch([], action="write-docs", then_pr=True)
    assert b["then_pr"] is True
    assert json.loads(session.inbox_path.read_text().splitlines()[-1])["then_pr"] is True
    assert (
        format_batch("kv-cache", b, [])
        .splitlines()[1]
        .startswith("action: write-docs then create-pr (the user asked for the doc pass and the PR")
    )
    with pytest.raises(SessionError, match="then_pr"):
        session.add_batch([], action="create-pr", then_pr=True)


def test_a_rewrite_request_keeps_its_readme_and_prints_it(docs_review):
    s = docs_review
    s.add_doc("README.md", "the install")
    s.add_doc("tools/README.md", "created by the branch")
    b = s.add_batch([], action="rewrite-readme", path="./README.md")
    assert b["path"] == "README.md"
    assert json.loads(s.inbox_path.read_text().splitlines()[-1])["path"] == "README.md"
    assert format_batch("doc-tab", b, []).splitlines()[1] == (
        "action: rewrite-readme README.md (the user asked to write this README again "
        "with write-readme)"
    )
    # A README of the doc set not in the worktree yet: the run drafts it.
    assert s.add_batch([], action="rewrite-readme", path="tools/README.md")["path"] == (
        "tools/README.md"
    )


def test_a_rewrite_request_names_a_readme_of_the_doc_set(docs_review):
    s = docs_review
    s.add_doc("README.md", "the install")
    s.add_doc("docs/reference.md", "the tabs")
    with pytest.raises(SessionError, match="names the README"):
        s.add_batch([], action="rewrite-readme")
    with pytest.raises(SessionError, match="not in the doc set"):
        s.add_batch([], action="rewrite-readme", path="other/README.md")
    with pytest.raises(SessionError, match="not a README.md"):
        s.add_batch([], action="rewrite-readme", path="docs/reference.md")
    with pytest.raises(SessionError, match="rewrite-readme only"):
        s.add_batch([], action="write-docs", path="README.md")
    with pytest.raises(SessionError, match="rewrite-readme only"):
        s.add_batch([{"text": "shorter"}], path="README.md")
    assert s.read_comments()["batches"] == []


def test_write_lexicon_until_the_repo_lexicon_exists(docs_review):
    s = docs_review
    b = s.add_batch([], action="write-lexicon")
    assert (
        format_batch("doc-tab", b, [])
        .splitlines()[1]
        .startswith(
            "action: write-lexicon (the user asked to write the repo lexicon, .agents/lexicon.md"
        )
    )
    lexicon = Path(s.read_plan()["repo"]) / ".agents" / "lexicon.md"
    lexicon.parent.mkdir()
    lexicon.write_text("# Lexicon\n")
    with pytest.raises(SessionError, match="lexicon.md exists"):
        s.add_batch([], action="write-lexicon")


def test_awaiting_docs_is_a_phase(session):
    assert session.write_status("awaiting-docs")["phase"] == "awaiting-docs"


def test_a_docs_review_is_a_code_session_not_coordinated(tmp_path):
    with pytest.raises(SessionError, match="code session"):
        Session("d", tmp_path).create("D", workflow="review-docs")
    s = Session("d", tmp_path)
    s.create("D", kind="code", repo=str(tmp_path), workflow="review-docs")
    assert s.read_plan()["workflow"] == "review-docs" and not s.coordinated


def test_the_reference_model_is_a_branch_review_of_the_same_repo(docs_review, tmp_path):
    root = docs_review.dir.parent
    repo = docs_review.read_plan()["repo"]
    docs = Session("install-docs", root)
    docs.create("Install", kind="code", repo=repo, workflow="review-docs")
    other = Session("elsewhere", root)
    other.create("Elsewhere", kind="code", repo=str(tmp_path), workflow="build-feature")
    triage = Session("triage", root)
    triage.create("Triage", kind="code", repo=repo, workflow="triage-code")
    with pytest.raises(SessionError, match="no other session"):
        docs.set_reference("missing", "why")
    with pytest.raises(SessionError, match="no other session"):
        docs.set_reference("install-docs", "why")
    with pytest.raises(SessionError, match="not a session of this repo"):
        docs.set_reference("elsewhere", "why")
    with pytest.raises(SessionError, match="not a feature"):
        docs.set_reference("triage", "why")
    with pytest.raises(SessionError, match="needs its reason"):
        docs.set_reference("doc-tab", "  ")
    ref = {"slug": "doc-tab", "reason": "adds review-docs"}
    assert docs.set_reference("doc-tab", " adds\n review-docs ") == ref
    assert docs.read_plan()["reference"] == ref
    assert docs.reference_model() == {
        "slug": "doc-tab",
        "title": "Doc tab",
        "reason": "adds review-docs",
        "lexicon": [],
    }
    docs.set_reference("")
    assert "reference" not in docs.read_plan() and docs.reference_model() is None


def test_a_bare_slug_reference_has_no_reason(docs_review):
    docs = Session("install-docs", docs_review.dir.parent)
    docs.create(
        "Install", kind="code", repo=docs_review.read_plan()["repo"], workflow="review-docs"
    )
    plan = docs.read_plan()
    plan["reference"] = "doc-tab"
    docs.plan_path.write_text(json.dumps(plan))
    model = docs.reference_model()
    assert model is not None and model["reason"] == ""


def test_the_reference_candidates_are_the_repos_branch_reviews(docs_review, tmp_path):
    root = docs_review.dir.parent
    repo = docs_review.read_plan()["repo"]
    plan = docs_review.read_plan()
    plan["outline"] = [
        {"id": "sheet", "title": "Sheet"},
        {"id": "i1", "title": "store", "part": "refactoring"},
    ]
    plan["lexicon"] = [{"term": "doc set", "section": "sheet", "definition": "the list"}]
    docs_review.plan_path.write_text(json.dumps(plan))
    docs = Session("install-docs", root)
    docs.create("Install", kind="code", repo=repo, workflow="review-docs")
    Session("triage", root).create("Triage", kind="code", repo=repo, workflow="triage-code")
    Session("far", root).create("Far", kind="code", repo=str(tmp_path), workflow="build-feature")
    rows = docs.reference_candidates()
    assert [(r["slug"], r["sections"], r["terms"]) for r in rows] == [
        ("doc-tab", ["Sheet"], ["doc set"])
    ]


def test_docs_stay_out_of_the_publish_fingerprint_and_the_check(docs_review):
    s = docs_review
    before = s.fingerprint()
    s.add_doc("README.md", "the install")
    (s.repo_dir() / "README.md").write_text("Rewritten <div>\n\nblock</div>\n")
    assert s.fingerprint() == before
    assert s.published_sections() == [] and s.check_sections() == []


def test_the_concept_triage_keeps_one_row_per_concept(docs_review):
    s = docs_review
    assert s.read_triage() == [] and s.triage_text() == {}
    k1 = s.set_triage("the  pooled WER", True, "compares it to another WER")
    s.set_triage("offline mode", False, "no study imports it")
    assert k1 == {"id": "k1", "concept": "the pooled WER", "enters": True,
                  "reason": "compares it to another WER"}  # fmt: skip
    # The same concept changes its row, and keeps its id and place.
    assert s.set_triage("the pooled WER", False, "nobody reads it")["id"] == "k1"
    assert [(r["id"], r["enters"]) for r in s.read_triage()] == [("k1", False), ("k2", False)]
    assert s.triage_text() == {
        "triage:": "k1 [stays out] the pooled WER — nobody reads it\n"
        "k2 [stays out] offline mode — no study imports it"
    }
    with pytest.raises(SessionError, match="concept and its reason"):
        s.set_triage("x", True, " ")
    s.remove_triage("k2")
    with pytest.raises(SessionError, match="no triage row"):
        s.remove_triage("k2")
    # An id a sent comment names never serves again.
    b = s.add_batch([{"section": "triage:k1", "quote": "the pooled WER", "text": "it enters"}])
    assert "[c1] (triage k1) « the pooled WER »" in format_batch("doc-tab", b, [])
    s.remove_triage("k1")
    assert s.set_triage("clips A to D", False, "in no output")["id"] == "k2"
    with pytest.raises(SessionError, match="triage:<id>"):
        s.add_batch([{"section": "triage:x", "text": "x"}])
    with pytest.raises(SessionError, match="may not start with"):
        s.write_plan(outline=[{"id": "triage:k1", "title": "X"}])


def test_a_batch_moves_the_concept_triage_baseline(docs_review):
    s = docs_review
    s.set_triage("the pooled WER", True, "compares it to another WER")
    s.read_seen(s.baseline_texts())
    s.set_triage("offline mode", False, "no study imports it")
    assert json.loads(s.seen_path.read_text())["triage:"].count("\n") == 0
    s.add_batch([], note="read")
    assert json.loads(s.seen_path.read_text())["triage:"] == s.triage_text()["triage:"]


def test_a_restructured_readme_keeps_its_move_plan(docs_review):
    s = docs_review
    s.add_doc("README.md", "the install")
    s.add_doc("docs/reference.md", "the tabs")
    assert s.read_moves() == {} and s.move_texts() == {}
    p1 = s.add_move("README.md", "the  WER rules", "rewritten", to="core/README.md",
                    note="as a link")  # fmt: skip
    s.add_move("./README.md", "the old results", "nowhere")
    assert p1 == {"id": "p1", "passage": "the WER rules",
                  "to": "core/README.md", "becomes": "rewritten", "note": "as a link"}  # fmt: skip
    assert s.move_texts() == {
        "moves:README.md": "p1 the WER rules → core/README.md, rewritten · as a link\n"
        "p2 the old results → nowhere"
    }
    assert s.move_readmes() == {"p1": "README.md", "p2": "README.md"}
    with pytest.raises(SessionError, match="not a README.md"):
        s.add_move("docs/reference.md", "x", "as-is", to="README.md")
    with pytest.raises(SessionError, match="not in the doc set"):
        s.add_move("src/README.md", "x", "as-is", to="README.md")
    with pytest.raises(SessionError, match="becomes is one of"):
        s.add_move("README.md", "x", "moved", to="README.md")
    with pytest.raises(SessionError, match="goes nowhere"):
        s.add_move("README.md", "x", "as-is")
    with pytest.raises(SessionError, match="goes nowhere"):
        s.add_move("README.md", "x", "nowhere", to="README.md")
    with pytest.raises(SessionError, match="goes to a README"):
        s.add_move("README.md", "x", "as-is", to="docs/reference.md")
    # A comment on a row names its README in the batch; ids go on past a cleared plan.
    b = s.add_batch([{"section": "moves:p2", "quote": "the old results", "text": "keep it"}])
    text = format_batch("doc-tab", b, [], moves=s.move_readmes())
    assert "[c1] (moves README.md · passage p2) « the old results »" in text
    assert s.clear_moves("README.md") == 2
    assert s.add_move("README.md", "x", "as-is", to="README.md")["id"] == "p3"
    with pytest.raises(SessionError, match="moves:<id>"):
        s.add_batch([{"section": "moves:README.md", "text": "x"}])
    with pytest.raises(SessionError, match="may not start with"):
        s.write_plan(outline=[{"id": "moves:p1", "title": "X"}])
    # The plan goes with its README out of the doc set.
    s.remove_doc("README.md")
    assert s.read_moves() == {}


def test_a_legacy_move_row_with_a_part_still_reads(docs_review):
    s = docs_review
    s.add_doc("README.md", "the install")
    row = {"id": "p1", "passage": "the WER rules", "part": "model", "to": "core/README.md",
           "becomes": "rewritten", "note": ""}  # fmt: skip
    s.moves_path.write_text(json.dumps({"README.md": [row]}))
    assert s.read_moves() == {"README.md": [row]}
    assert s.move_texts() == {"moves:README.md": "p1 the WER rules → core/README.md, rewritten"}
    assert s.add_move("README.md", "x", "nowhere")["id"] == "p2"


def test_write_readmes_ends_the_stop_on_the_move_plans(docs_review):
    s = docs_review
    assert s.write_status("awaiting-moves")["phase"] == "awaiting-moves"
    b = s.add_batch([], action="write-readmes")
    assert "action: write-readmes (the user read the move plans" in format_batch("doc-tab", b, [])


def test_a_moved_readme_is_compared_at_its_old_path(branch_docs):
    s = branch_docs
    repo = s.repo_dir()
    # The code moved README.md to lib/README.md; nothing stays at the old path.
    (repo / "README.md").rename(repo / "lib.md")
    (repo / "lib").mkdir()
    (repo / "lib.md").rename(repo / "lib" / "README.md")
    s.add_batch([], action="write-docs")
    assert s.base_path("lib/README.md") == "lib/README.md"
    assert s.created_by_doc_pass("lib/README.md")
    entry = s.set_moved("./lib/README.md", "README.md")
    assert entry["from"] == "README.md"
    assert s.base_path("lib/README.md") == "README.md"
    assert not s.created_by_doc_pass("lib/README.md")  # the old README was there
    assert s.base_text(s.base_path("lib/README.md"), s.merge_base()) == "# Tool\n"
    s.add_doc("lib/README.md", "the folder model")  # a refresh keeps it
    assert s.read_doc_set()["docs"][2]["from"] == "README.md"
    assert format_doc(s.read_doc_set()["docs"][2]) == (
        "lib/README.md — the folder model · moved from README.md"
    )
    with pytest.raises(SessionError, match="its old path is its path"):
        s.set_moved("lib/README.md", "lib/README.md")
    with pytest.raises(SessionError, match="not in the doc set"):
        s.set_moved("docs/README.md", "README.md")
    assert "from" not in s.set_moved("lib/README.md", None)


def test_an_explanation_s_report_leaves_the_drawing_out(session, tmp_path):
    _with_scoping(session, "view-concept")
    (session.sections_dir / "scoping.html").write_text('<p id="e1">the drawing</p>')
    assert [s["id"] for s in session.published_sections()] == ["s1", "s2"]
    note = session.export(tmp_path / "vault").read_text()
    assert "## Scoping" not in note and "## Attention" in note
    assert not (tmp_path / "vault" / "kv-cache" / "scoping.html").exists()
    # A feature keeps its drawing in its export, as before.
    plan = session.read_plan()
    plan["workflow"] = "build-feature"
    session.plan_path.write_text(json.dumps(plan))
    assert [s["id"] for s in session.published_sections()] == ["scoping", "s1", "s2"]
    assert "## Scoping" in session.export(tmp_path / "vault").read_text()


# ---- inline edits ----

GATE_MD = "\n".join(
    [
        "## The gate",
        "",
        "A gate removes segments",
        "that are mostly silence.",
        "",
        "| a | b |",
        "|---|---|",
        "| x | y |",
        "",
    ]
)
GATE_HTML = (
    "<h2>The gate</h2>\n<p>A gate removes segments that are mostly <strong>silence</strong>.</p>\n"
)


@pytest.fixture
def gate(session):
    """s1, a Markdown section, and s2, an HTML section, of the gate."""
    (session.sections_dir / "s1.md").write_text(GATE_MD)
    (session.sections_dir / "s2.md").unlink()
    (session.sections_dir / "s2.html").write_text(GATE_HTML)
    session.read_seen(session.read_sections())  # the page loaded them: their baselines
    return session


def test_a_markdown_inline_edit_writes_its_span_and_moves_the_baseline(gate):
    edit = gate.save_inline_edit("s1", GATE_MD, span="L2-4", text="A gate drops a segment.")
    after = GATE_MD.replace(
        "A gate removes segments\nthat are mostly silence.", "A gate drops a segment."
    )
    assert (gate.sections_dir / "s1.md").read_text() == after
    assert edit == {
        "id": "ie1",
        "section": "s1",
        "before": "A gate removes segments\nthat are mostly silence.",
        "after": "A gate drops a segment.",
        "at": edit["at"],
        "batch": "",
        "offset": len("## The gate\n\n"),
    }
    assert gate.read_inline_edits() == [edit] and gate.pending_edits() == [edit]
    assert gate.read_seen({})["s1"] == after  # no green on the user's words


def test_a_save_tells_the_page_the_file_and_the_spans_its_text_covers(gate):
    out: dict = {}
    gate.save_inline_edit("s1", GATE_MD, span="L2-4", text="One.\n\nTwo.", out=out)
    assert out["md"] == (gate.sections_dir / "s1.md").read_text()
    assert out["spans"] == ["L2-3", "L4-5"]  # the text split the block in two
    again: dict = {}
    gate.save_inline_edit("s1", out["md"], span="L2-3", text="One.", out=again)
    assert again == {"md": out["md"], "spans": ["L2-3"]}  # nothing changed


def test_a_merge_joins_a_block_to_the_one_before_it(gate):
    out: dict = {}
    edit = gate.save_inline_edit("s1", GATE_MD, span="L2-4", text="A gate.", merge=True, out=out)
    after = GATE_MD.replace("\n\nA gate removes segments\nthat are mostly silence.", "A gate.")
    assert (gate.sections_dir / "s1.md").read_text() == after
    assert out["spans"] == ["L0-1"]
    assert edit is not None and edit["offset"] == 0
    assert edit["before"].startswith("## The gate") and edit["after"] == "## The gateA gate."


def test_a_merge_is_refused_at_the_first_block_and_beside_a_cell(gate):
    with pytest.raises(SessionError):
        gate.save_inline_edit("s1", GATE_MD, span="L0-1", text="The gate", merge=True)
    with pytest.raises(SessionError):
        gate.save_inline_edit("s1", GATE_MD, span="C5:2-3", text="a", merge=True)
    assert (gate.sections_dir / "s1.md").read_text() == GATE_MD


def test_a_cell_edit_escapes_a_typed_pipe(gate):
    edit = gate.save_inline_edit("s1", GATE_MD, span="C7:2-3", text="x | z")
    assert edit is not None and (edit["before"], edit["after"]) == ("x", "x \\| z")
    assert "| x \\| z | y |" in (gate.sections_dir / "s1.md").read_text()


def test_an_html_inline_edit_replaces_the_runs_of_its_block(gate):
    before = ["A gate removes segments that are mostly ", "silence", "."]
    after = ["A gate drops a segment when its ", "silence", " ratio > 0.8 & more."]
    edit = gate.save_inline_edit("s2", GATE_HTML, block=2, before=before, after=after)
    text = (gate.sections_dir / "s2.html").read_text()
    written = "A gate drops a segment when its <strong>silence</strong> ratio > 0.8 &amp; more."
    assert text == GATE_HTML.replace(
        "A gate removes segments that are mostly <strong>silence</strong>.", written
    )
    assert edit is not None and edit["after"] == written


def test_an_html_edit_that_changes_a_tag_is_refused(gate):
    before = ["A gate removes segments that are mostly ", "silence", "."]
    with pytest.raises(SessionError, match="not its tags") as e:
        gate.save_inline_edit("s2", GATE_HTML, block=2, before=before, after=["A gate."])
    assert not isinstance(e.value, EditConflict)
    assert (gate.sections_dir / "s2.html").read_text() == GATE_HTML


def test_an_inline_edit_of_a_changed_file_is_refused(gate):
    (gate.sections_dir / "s1.md").write_text(GATE_MD + "\nA run added this.\n")
    with pytest.raises(EditConflict):
        gate.save_inline_edit("s1", GATE_MD, span="L2-4", text="Mine.")
    runs = ["A script rewrote this."]
    with pytest.raises(EditConflict):  # the frame's runs are not the file's
        gate.save_inline_edit("s2", GATE_HTML, block=2, before=runs, after=["Mine."])
    assert gate.read_inline_edits() == []


def test_no_inline_edit_while_a_batch_processes(gate):
    b = gate.add_batch([{"section": "s1", "text": "shorter"}])
    with pytest.raises(InlineEditLocked):
        gate.save_inline_edit("s1", GATE_MD, span="L2-4", text="Mine.")
    gate.record_batch_done(b["id"])
    assert gate.save_inline_edit("s1", GATE_MD, span="L2-4", text="Mine.") is not None


def test_only_an_explanation_sections_block_opens(gate):
    plan = gate.read_plan()
    plan["outline"][0]["part"] = "refactoring"
    gate.plan_path.write_text(json.dumps(plan))
    with pytest.raises(SessionError, match="no written explanation section"):
        gate.save_inline_edit("s1", GATE_MD, span="L2-4", text="Mine.")
    with pytest.raises(SessionError, match="HTML section"):
        gate.save_inline_edit("s2", GATE_HTML, span="L0-1", text="Mine.")


def test_two_saves_of_one_block_merge_and_a_return_drops_the_edit(gate):
    first = gate.save_inline_edit("s1", GATE_MD, span="L2-4", text="One.")
    assert first is not None
    base = (gate.sections_dir / "s1.md").read_text()
    second = gate.save_inline_edit("s1", base, span="L2-3", text="Two.")
    assert second is not None
    assert (second["id"], second["before"], second["after"]) == ("ie1", first["before"], "Two.")
    assert gate.save_inline_edit("s1", base.replace("One.", "Two."), span="L0-1", text="Gate")
    assert [e["id"] for e in gate.read_inline_edits()] == ["ie1", "ie2"]
    base = (gate.sections_dir / "s1.md").read_text()
    back = "A gate removes segments\nthat are mostly silence."
    assert gate.save_inline_edit("s1", base, span="L2-3", text=back) is None
    assert [e["id"] for e in gate.read_inline_edits()] == ["ie2"]
    assert (gate.sections_dir / "s1.md").read_text() == GATE_MD.replace("The gate", "Gate")


def test_two_cells_with_the_same_text_are_two_edits(gate):
    text = "| yes | no |\n|---|---|\n| a | b |\n"
    (gate.sections_dir / "s1.md").write_text(text)
    first = gate.save_inline_edit("s1", text, span="C0:2-5", text="no")
    base = (gate.sections_dir / "s1.md").read_text()
    assert base.startswith("| no | no |")
    second = gate.save_inline_edit("s1", base, span="C0:7-9", text="never")
    assert first is not None and second is not None
    assert (gate.sections_dir / "s1.md").read_text().startswith("| no | never |")
    assert [(e["id"], e["before"], e["after"]) for e in gate.read_inline_edits()] == [
        ("ie1", "yes", "no"),
        ("ie2", "no", "never"),
    ]
    # A save of the first cell again merges into its own edit, the second's offset moved.
    base = (gate.sections_dir / "s1.md").read_text()
    third = gate.save_inline_edit("s1", base, span="C0:2-4", text="maybe")
    assert third is not None and (third["id"], third["before"]) == ("ie1", "yes")
    base = (gate.sections_dir / "s1.md").read_text()
    assert base.startswith("| maybe | never |")
    fourth = gate.save_inline_edit("s1", base, span="C0:10-15", text="ever")
    assert fourth is not None and (fourth["id"], fourth["before"]) == ("ie2", "no")


def test_an_unchanged_block_writes_nothing(gate):
    assert gate.save_inline_edit("s1", GATE_MD, span="L0-1", text="The gate") is None
    assert not gate.inline_edits_path.exists()


def test_a_batch_of_inline_edits_alone_carries_them_and_reads_them(gate):
    with pytest.raises(SessionError, match="empty batch"):
        gate.add_batch([])
    edit = gate.save_inline_edit(
        "s1", GATE_MD, span="L2-4", text="A gate drops a segment\nwhen its **ratio** is high."
    )
    assert edit is not None
    b = gate.add_batch([])
    assert b["edits"] == [{k: edit[k] for k in ("id", "section", "before", "after")}]
    assert gate.pending_edits() == [] and gate.read_inline_edits()[0]["batch"] == b["id"]
    assert format_batch("kv-cache", b, gate.read_plan()["outline"]) == "\n".join(
        [
            "view-concept · kv-cache · batch b1 · 0 comments · 1 inline edit",
            "inline edit ie1 · section 1 « Attention » (the user's text: keep it word for word)",
            "  before: A gate removes segments",
            "          that are mostly silence.",
            "  after:  A gate drops a segment",
            "          when its **ratio** is high.",
        ]
    )
    gate.record_batch_done(b["id"])
    # Once a batch carried it, a new save of the block is a new edit.
    base = (gate.sections_dir / "s1.md").read_text()
    again = gate.save_inline_edit("s1", base, span="L2-4", text="Mine.")
    assert again is not None and again["id"] == "ie2"
    b2 = gate.add_batch([{"section": "s2", "text": "shorter"}])
    assert [e["id"] for e in b2["edits"]] == ["ie2"]
    head = format_batch("kv-cache", b2, gate.read_plan()["outline"]).splitlines()[0]
    assert head == "view-concept · kv-cache · batch b2 · 1 comment · 1 inline edit"


def test_a_batch_reads_its_note_before_its_inline_edits(gate):
    gate.save_inline_edit("s1", GATE_MD, span="L2-4", text="Mine.")
    b = gate.add_batch([{"section": "s1", "text": "shorter"}], note="n")
    lines = format_batch("kv-cache", b, gate.read_plan()["outline"]).splitlines()
    assert [line.split(" ")[0] for line in lines[1:4]] == ["note:", "inline", ""]
    assert lines[-2].startswith("[c1]")


def test_a_batch_with_no_edit_reads_as_before(gate):
    b = gate.add_batch([{"section": "s1", "text": "shorter"}])
    assert "edits" not in b
    assert "inline edit" not in format_batch("kv-cache", b, gate.read_plan()["outline"])


def test_a_rewrite_of_an_edit_is_recorded_with_the_last_batch(gate):
    gate.save_inline_edit("s1", GATE_MD, span="L2-4", text="A gate drops a segment.")
    b = gate.add_batch([])
    gate.record_batch_done(b["id"])
    file = gate.sections_dir / "s1.md"
    file.write_text(file.read_text().replace("a segment.", "a segment, on 20 ms frames."))
    entry = gate.record_rewrite(
        "ie1", "A gate drops a segment, on 20 ms frames.", "  the ratio is on 20 ms frames "
    )
    rewrite = {
        "text": "A gate drops a segment, on 20 ms frames.",
        "reason": "the ratio is on 20 ms frames",
        "batch": "b1",
    }
    assert {k: entry["rewrites"][0][k] for k in rewrite} == rewrite
    assert gate.read_inline_edits() == [entry]
    second = gate.record_rewrite("ie1", "on 20 ms frames.", "shorter", batch="")
    assert [r["batch"] for r in second["rewrites"]] == ["b1", ""]


def test_a_rewrite_is_refused_when_it_records_nothing_true(gate):
    with pytest.raises(SessionError, match="no inline edit"):
        gate.record_rewrite("ie1", "A gate", "why")
    before = ["A gate removes segments that are mostly ", "silence", "."]
    gate.save_inline_edit(
        "s2", GATE_HTML, block=2, before=before, after=["A gate drops ", "silence", "."]
    )
    after = gate.read_inline_edits()[0]["after"]
    with pytest.raises(SessionError, match="not in section s2"):
        gate.record_rewrite("ie1", "A gate keeps segments.", "why")
    with pytest.raises(SessionError, match="its after"):
        gate.record_rewrite("ie1", after, "why")
    with pytest.raises(SessionError, match="one line"):
        gate.record_rewrite("ie1", "A gate", "why\nand more")
    with pytest.raises(SessionError, match="one line"):
        gate.record_rewrite("ie1", "A gate", "  ")
    with pytest.raises(SessionError, match="new text"):
        gate.record_rewrite("ie1", "", "why")
    with pytest.raises(SessionError, match="no batch"):
        gate.record_rewrite("ie1", "A gate", "why", batch="b7")
    # An HTML section's text is checked against its source, tags included.
    entry = gate.record_rewrite("ie1", "<strong>silence</strong>", "why")
    assert entry["rewrites"][0]["batch"] == ""
