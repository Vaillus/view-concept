/* view-concept — the published page's script: underlines the lexicon terms and shows
   their tip on hover, typesets the maths, draws the Mermaid charts and talks to the
   section frames.

   wrapTerm, annotateLexicon, typesetMath, renderMermaid, the tooltip handler and
   frameChannel mirror their namesakes in app.js (the session page): change them together.
   They differ only where the published page does: the lexicon is the JSON in #lexicon
   (each entry's term, home section and tip_html), every chart is in sight (no hidden tab),
   a chart is redrawn when the page switches between light and dark (the reader's system
   or the theme toggle, which only the published page has), and a
   section's channel requests are answered from the JSON in #params, with no server (a
   request never received before publishing is answered « not received »). */

"use strict";

const LEXICON = JSON.parse(document.getElementById("lexicon").textContent);
// The parameters file's entry of each published section whose script uses the channel.
const PARAMS = JSON.parse((document.getElementById("params") || {}).textContent || "{}");

function el(tag, attrs = {}, ...children) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k === "text") n.textContent = v;
    else if (v !== undefined && v !== null && v !== false) n.setAttribute(k, v);
  }
  for (const c of children) if (c != null) n.append(c);
  return n;
}

function typesetMath(root) {
  if (!window.katex) return;
  root.querySelectorAll(".math").forEach((m) => {
    try {
      katex.render(m.textContent, m, { displayMode: m.classList.contains("block"), throwOnError: false });
    } catch (e) { /* leave the TeX source visible */ }
  });
}

let mermaidLib = null;
async function renderMermaid(root) {
  const blocks = [...root.querySelectorAll("pre > code.language-mermaid")];
  if (!blocks.length) return;
  try {
    mermaidLib = mermaidLib || (await import("https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs")).default;
    const dark = getComputedStyle(document.documentElement).colorScheme.includes("dark");
    mermaidLib.initialize({ startOnLoad: false, theme: dark ? "dark" : "default" });
    const nodes = blocks.map((code) => {
      const div = el("div", { class: "mermaid", "data-src": code.textContent, text: code.textContent });
      code.parentElement.replaceWith(div);
      return div;
    });
    await mermaidLib.run({ nodes });
  } catch (e) { /* offline: the source stays as a code block */ }
}

/* A chart is drawn in the colours of the theme it was drawn under: when the page's theme
   changes (the system's setting, or the theme toggle), put its source back as a code
   block and draw it again. */
let chartTheme = document.documentElement.dataset.theme;
new MutationObserver(() => {
  if (document.documentElement.dataset.theme === chartTheme) return;
  chartTheme = document.documentElement.dataset.theme;
  document.querySelectorAll(".mermaid[data-src]").forEach((div) =>
    div.replaceWith(el("pre", {}, el("code", { class: "language-mermaid", text: div.dataset.src }))));
  renderMermaid(document);
}).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });

/* ---------------- the theme toggle ----------------
   The square in the window's top-right corner switches the page between light (Catppuccin
   Latte) and dark (Tokyo Night): ☾ while light, ☀ while dark. The choice is remembered in
   this browser and wins over the system's setting from then on (the script in
   published.html's head reads it before the stylesheets apply). The section frames follow
   through postTheme. */
const THEME_KEY = "view-concept:published-theme";
const LIGHT = "catppuccin-latte", DARK = "tokyo-night";
const themeToggle = document.getElementById("theme-toggle");
function renderThemeToggle() {
  const dark = document.documentElement.dataset.theme === DARK;
  themeToggle.textContent = dark ? "☀" : "☾";
  themeToggle.title = dark ? "Switch to light" : "Switch to dark";
  themeToggle.setAttribute("aria-label", themeToggle.title);
}
themeToggle.addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === DARK ? "light" : "dark";
  try { localStorage.setItem(THEME_KEY, next); } catch (e) { /* kept for this page only */ }
  document.documentElement.setAttribute("data-theme", next === "dark" ? DARK : LIGHT);
});
new MutationObserver(renderThemeToggle)
  .observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
renderThemeToggle();

const SKIP = "code, pre, .katex, .mermaid, .term, h2";

function escapeRe(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }

/* Wrap occurrences of `term` in text nodes under `root`. Word boundaries are
   letter-aware (é, ß count as letters) so "état" does not match inside "étatique". */
function wrapTerm(root, term, make, { first = false } = {}) {
  if (!term.trim()) return;
  const re = new RegExp(`(?<![\\p{L}\\p{N}])${escapeRe(term)}(?![\\p{L}\\p{N}])`, "iu");
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode: (n) => (n.parentElement.closest(SKIP) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
  });
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  for (let node of nodes) {
    let m;
    while (node && (m = re.exec(node.data))) {
      const match = node.splitText(m.index);
      node = match.splitText(m[0].length);
      const span = make();
      match.replaceWith(span);
      span.append(match);
      if (first) return;
    }
  }
}

/* Terms carry the index of their lexicon entry; the tooltip renders the entry's
   tip_html (the developed `tip`, else the one-line definition). In its home section
   the first occurrence of a term is marked as its definition. */
function annotateLexicon(doc) {
  LEXICON.forEach((t, i) => {
    const home = doc.querySelector(`#sec-${CSS.escape(t.section || "")} .body`);
    if (home) wrapTerm(home, t.term, () => el("span", { class: "term def", "data-term": i }), { first: true });
    doc.querySelectorAll(".sec .body").forEach((body) =>
      wrapTerm(body, t.term, () => el("span", { class: "term", "data-term": i })));
  });
}

/* The tip of lexicon entry `i` under the rectangle `r` (in the viewport). */
function showTip(i, r) {
  const entry = LEXICON[i];
  const tip = document.getElementById("tip");
  tip.replaceChildren(el("div", { class: "tip-term", text: entry.term }));
  const body = el("div", { class: "tip-body" });
  body.innerHTML = entry.tip_html;
  tip.append(body);
  typesetMath(tip);
  tip.hidden = false;
  tip.style.top = `${window.scrollY + r.bottom + 4}px`;
  tip.style.left = `${window.scrollX + Math.max(8, Math.min(r.left, innerWidth - tip.offsetWidth - 8))}px`;
}

/* With a mouse, the tip shows while the pointer rests on the term. Under touch controls
   (the device's main pointer cannot hover, as app.js reads it) a tap on the term shows
   it, and a tap elsewhere or a scroll hides it. */
const TOUCH = matchMedia("(hover: none)");
const isTouch = () => TOUCH.matches;
function tipAt(e) {
  const t = e.target.closest && e.target.closest("[data-term]");
  if (!t) { document.getElementById("tip").hidden = true; return; }
  showTip(Number(t.dataset.term), t.getBoundingClientRect());
}
document.addEventListener("mouseover", (e) => { if (!isTouch()) tipAt(e); });
// A tap inside the tip leaves it, as in app.js.
document.addEventListener("click", (e) => { if (isTouch() && !e.target.closest("#tip")) tipAt(e); });
addEventListener("scroll", () => { if (isTouch()) document.getElementById("tip").hidden = true; }, { passive: true });

/* Section frames (an HTML section, see frame.py): each takes the height its content posts,
   and is told the page's theme at load and whenever it changes. The terms message gives
   it the lexicon terms to underline (the term its section is the home of, then every
   term), each keyed by its lexicon index; the term hover message it posts back shows that
   term's tip under the word. Mirrors the section frames of app.js, without the audit
   entries, the anchors and the changes. */
function postTheme(f) {
  if (f.contentWindow) f.contentWindow.postMessage({ viewConcept: "theme", theme: document.documentElement.dataset.theme }, "*");
}
function postTerms(f) {
  if (!f.contentWindow) return;
  const terms = [];
  LEXICON.forEach((t, i) => {
    if (t.section && t.section === f.dataset.section) terms.push({ term: t.term, kind: "def", key: { term: i } });
    terms.push({ term: t.term, kind: "term", key: { term: i } });
  });
  f.contentWindow.postMessage({ viewConcept: "terms", terms }, "*");
}
function frameTermHover(f, d) {
  const i = d.key && d.key.term;
  if (!d.rect || !Number.isInteger(i) || !LEXICON[i]) { document.getElementById("tip").hidden = true; return; }
  const b = f.getBoundingClientRect();
  const x = b.left + f.clientLeft, y = b.top + f.clientTop;
  showTip(i, { left: x + d.rect.left, bottom: y + d.rect.bottom });
}
window.addEventListener("message", (e) => {
  const d = e.data;
  if (!d) return;
  const f = [...document.querySelectorAll("iframe.frame")].find((n) => n.contentWindow === e.source);
  if (!f) return;
  if (d.viewConcept === "height") f.style.height = `${d.height}px`;
  else if (d.viewConcept === "term-hover") frameTermHover(f, d);
  else if (d.viewConcept === "channel") frameChannel(f.dataset.section, f, d);
});

/* The channel message (frame.js's `viewConcept`), as app.js answers it but with no server
   behind the page: « load » gives the section's entry of the parameters file as it was
   published, « save » keeps what the script saved in this page only (a reload starts
   again from the published entry), « ask » answers with the answer received for that key
   before publishing, and for a request never received answers « not received »
   (`reason: "not-received"`), which the frame tells apart from a failure: the section
   draws nothing for it. No request leaves the page. */
function frameChannel(id, f, d) {
  const entry = PARAMS[id] || (PARAMS[id] = { saved: {}, received: {} });
  entry.saved = entry.saved || {};
  entry.received = entry.received || {};
  const answer = (reply) => { if (f.contentWindow) f.contentWindow.postMessage({ viewConcept: "channel-answer", id: d.id, ...reply }, "*"); };
  if (d.op === "load") answer({ ok: true, data: { saved: entry.saved, received: entry.received } });
  else if (d.op === "save") { entry.saved = d.saved || {}; answer({ ok: true, data: null }); }
  else if (d.op === "ask") {
    if (Object.prototype.hasOwnProperty.call(entry.received, d.key)) answer({ ok: true, data: entry.received[d.key] });
    else answer({ ok: false, reason: "not-received", error: `not received before publishing: ${d.key}` });
  } else answer({ ok: false, error: `unknown request ${d.op}` });
}
document.querySelectorAll("iframe.frame").forEach((f) => {
  f.addEventListener("load", () => { postTheme(f); postTerms(f); });
  postTheme(f);
  postTerms(f);
});
new MutationObserver(() => document.querySelectorAll("iframe.frame").forEach(postTheme))
  .observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });

/* ---------------- the section index ----------------
   The page's table of contents, as app.js's section index: shown while the pointer rests
   near the « index » hint at the window's left edge and slid in from that edge. One line
   per section (number, title), the section being read in the accent colour with the
   sub-headings of its body under it (an HTML section's are inside its frame, out of
   reach). A click scrolls to the section or the sub-heading. « pin » keeps it open,
   remembered in this browser. It sits in the left margin, or over the text when the
   margin is narrower than INDEX_MIN_MARGIN. Only where a pointer hovers, and on a window
   wider than INDEX_MIN_WIDTH. */
const INDEX_PINNED_KEY = "view-concept:published-index-pinned";
const INDEX_MIN_MARGIN = 220, INDEX_MIN_WIDTH = 700; // px
const INDEX_OPEN_DELAY = 150, INDEX_CLOSE_DELAY = 200; // ms: the pointer crossing the margin opens nothing
const indexLayer = document.getElementById("index-layer");
const indexZone = indexLayer.querySelector(".index-zone");
const indexPanel = document.getElementById("section-index");
const hover = window.matchMedia("(hover: hover) and (pointer: fine)");
const sectionIndex = { open: false, pinned: false, timer: 0, frame: 0 };
try { sectionIndex.pinned = localStorage.getItem(INDEX_PINNED_KEY) === "1"; } catch (e) { /* no storage: not pinned */ }

// The rank of the last of `nodes` whose top is above the line 60px under the window's top; -1 if none.
const readRank = (nodes) => nodes.reduce((k, n, i) => (n.getBoundingClientRect().top <= 60 ? i : k), -1);

function renderIndex() {
  indexLayer.hidden = !hover.matches || window.innerWidth < INDEX_MIN_WIDTH;
  if (indexLayer.hidden) return;
  const secs = [...document.querySelectorAll(".doc > .sec")];
  // The margin ends at the widest section's left edge: an HTML section is wider than the text column.
  const margin = secs.length ? Math.min(...secs.map((s) => s.getBoundingClientRect().left)) - 24 : 0;
  const left = 8;
  const width = margin < INDEX_MIN_MARGIN ? 300 : Math.min(margin - left - 8, 340);
  const shown = sectionIndex.open || sectionIndex.pinned;
  indexLayer.classList.toggle("shown", shown);
  indexPanel.classList.toggle("open", shown);
  indexPanel.style.width = `${width}px`;
  indexPanel.style.setProperty("--off", `${left + width + 12}px`);
  if (!shown) return;
  const cur = Math.max(readRank(secs), 0);
  const subs = secs[cur] ? [...secs[cur].querySelectorAll(":scope > .body h3")] : [];
  const sub = readRank(subs);
  const go = (node) => node.scrollIntoView({ block: "start", behavior: "smooth" });
  const pin = el("button", { class: `index-pin${sectionIndex.pinned ? " on" : ""}`, title: "Keep the index open",
                             text: sectionIndex.pinned ? "◉ pinned" : "○ pin" });
  pin.addEventListener("click", () => setIndexPinned(!sectionIndex.pinned));
  const scroll = indexPanel.scrollTop;
  indexPanel.replaceChildren(el("div", { class: "index-head" }, "index", pin), ...secs.flatMap((node, k) => {
    const h = node.querySelector(":scope > h2");
    const num = h.querySelector(".num");
    const title = h.textContent.slice(num ? num.textContent.length : 0).trim();
    const row = el("div", { class: `index-row${k === cur ? " current" : ""}`, title },
      el("span", { class: "num", text: num ? num.textContent : "" }), el("span", { text: title }));
    row.addEventListener("click", () => go(node));
    return [row, ...(k === cur ? subs.map((s, j) => {
      const r = el("div", { class: `index-sub${j === sub ? " current" : ""}`, text: s.textContent });
      r.addEventListener("click", () => go(s));
      return r;
    }) : [])];
  }));
  indexPanel.scrollTop = scroll;
}
function setIndexPinned(on) {
  sectionIndex.pinned = on;
  try { localStorage.setItem(INDEX_PINNED_KEY, on ? "1" : "0"); } catch (e) { /* kept for this page only */ }
  renderIndex();
}
function setIndexOpen(on, delay) {
  clearTimeout(sectionIndex.timer);
  sectionIndex.timer = setTimeout(() => { sectionIndex.open = on; renderIndex(); }, delay);
}
const laterIndex = () => { cancelAnimationFrame(sectionIndex.frame); sectionIndex.frame = requestAnimationFrame(renderIndex); };
indexZone.addEventListener("mouseenter", () => setIndexOpen(true, INDEX_OPEN_DELAY));
indexZone.addEventListener("mouseleave", (e) => { if (!indexPanel.contains(e.relatedTarget)) setIndexOpen(false, INDEX_CLOSE_DELAY); });
indexPanel.addEventListener("mouseenter", () => clearTimeout(sectionIndex.timer));
indexPanel.addEventListener("mouseleave", (e) => { if (!indexZone.contains(e.relatedTarget)) setIndexOpen(false, INDEX_CLOSE_DELAY); });
window.addEventListener("scroll", laterIndex, { passive: true });
window.addEventListener("resize", laterIndex);
hover.addEventListener("change", laterIndex);
renderIndex();

// KaTeX loads deferred: it is there once the document is parsed.
document.addEventListener("DOMContentLoaded", () => {
  const doc = document.querySelector(".doc");
  typesetMath(doc);
  renderMermaid(doc);
  annotateLexicon(doc);
});
