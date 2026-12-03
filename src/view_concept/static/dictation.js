/* view-concept — dictation, on the home page and every session page.

   A microphone button beside a text box: a click records, a second click stops and sends
   the recording to the server, which has it transcribed (dictation.py); the text lands
   at the cursor. One recording at a time. The buttons show only when the server has a
   transcription server and the browser can record (body.dictation). The page's scripts
   get `micButton`, `cancelDictation` and `cancelDictationIn`. */
const MIC_ICON = '<svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><rect x="5.5" y="1.5" width="5" height="8"/><path d="M3 7.5V9a5 5 0 0 0 10 0V7.5M8 14v2"/></svg>';
let recording = null; // the dictation being recorded: { ta, button, recorder, keep }

if (navigator.mediaDevices && window.MediaRecorder) {
  fetch("/api/dictation").then((r) => r.json())
    .then((d) => document.body.classList.toggle("dictation", !!d.enabled))
    .catch(() => {});
}

// The session page has a toast; the home page has none.
function dictationError(msg) {
  if (typeof toast === "function") toast(msg, 5000);
  else alert(msg);
}

/* The microphone button of text box `ta`; `place` is "corner" for a box with no row of
   buttons to sit in. */
function micButton(ta, place = "") {
  const b = document.createElement("button");
  b.type = "button";
  b.className = `btn mic ${place}`.trim();
  b.title = "Dictate";
  b.setAttribute("aria-label", "Dictate");
  b.innerHTML = MIC_ICON;
  b.addEventListener("click", () => toggleDictation(b, ta));
  return b;
}

/* Drop the dictation of this text box: a recording in progress is thrown away, and a
   transcription on its way is not inserted. */
function cancelDictation(ta) {
  const d = ta._dictation;
  if (!d) return;
  d.keep = false;
  if (d.recorder.state !== "inactive") d.recorder.stop();
}

// Drop the recording in progress when its text box is inside `root`, which is closing.
function cancelDictationIn(root) {
  if (recording && root.contains(recording.ta)) cancelDictation(recording.ta);
}

async function toggleDictation(b, ta) {
  if (recording && recording.button === b) { recording.recorder.stop(); return; }
  if (recording) cancelDictation(recording.ta); // another box was recording
  b.disabled = true;
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (e) {
    dictationError(`No microphone: ${e.message}`);
    return;
  } finally {
    b.disabled = false;
  }
  const recorder = new MediaRecorder(stream);
  const chunks = [];
  const d = { ta, button: b, recorder, keep: true };
  recording = ta._dictation = d;
  recorder.addEventListener("dataavailable", (e) => chunks.push(e.data));
  recorder.addEventListener("stop", async () => {
    stream.getTracks().forEach((t) => t.stop());
    if (recording === d) recording = null;
    b.classList.remove("recording");
    b.title = "Dictate";
    if (!d.keep || !ta.isConnected) return;
    b.disabled = true;
    try {
      const type = recorder.mimeType || "audio/webm";
      const r = await fetch("/api/dictation", { method: "POST", headers: { "content-type": type }, body: new Blob(chunks, { type }) });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail);
      if (d.keep && ta.isConnected) insertDictated(ta, data.text);
    } catch (e) {
      dictationError(`Dictation failed: ${e.message}`);
    } finally {
      b.disabled = false;
      if (ta._dictation === d) ta._dictation = null;
    }
  });
  recorder.start();
  b.classList.add("recording");
  b.title = "Stop and transcribe";
}

/* The dictated text replaces the selection, a space apart from the text around it; the
   box's own listeners hear it as typing. */
function insertDictated(ta, text) {
  if (!text) return;
  const before = ta.value.slice(0, ta.selectionStart);
  const after = ta.value.slice(ta.selectionEnd);
  const head = before + (before && !/\s$/.test(before) ? " " : "") + text;
  ta.value = head + (after && !/^\s/.test(after) ? " " : "") + after;
  ta.setSelectionRange(head.length, head.length);
  ta.dispatchEvent(new Event("input", { bubbles: true }));
  ta.focus();
}
