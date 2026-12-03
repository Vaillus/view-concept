/* view-concept — the frame script: the page's own script, written at the start of every
   HTML section the page, the published page or the vault note draws (frame.py), after the
   theme tokens. The page cannot read the frame, nor the frame the page: the frame has an
   origin of its own, so they talk by frame messages, each an object whose `viewConcept`
   names it. The frame script is the frame's end of every one; the section's own scripts
   take part only through the channel (below).

   - The theme (page -> frame): the tokens define every theme, keyed by data-theme on
     <html>. The page posts its theme at load and at every change; until then (and where
     no page posts one, as in a vault note) the frame keeps the theme already set, or
     takes the page's default: Catppuccin Latte in light mode, Tokyo Night in dark mode.
   - The height (frame -> page): posted whenever the content's height changes, so the
     frame takes that height.
   - The selection (frame -> page): each time the reader's selection in the section
     changes (a finger's handles, as a mouse's drag), the quoted text and the few
     characters before it (the anchor a passage of a Markdown section gets), with where
     the selection sits in the frame, and the id of the element of the drawing holding the
     whole selection, if any (`element`): the nearest marked element (see the pins), else
     the nearest element whose id is a drawing's element id (e1, e2…); an empty quote when
     the selection is gone. The page opens the same box to comment or to ask on it.
   - The anchors (page -> frame), answered by "placed" (frame -> page): the passages the
     page's drafts, sent comments and side threads quote in this section. Each is
     highlighted, and highlighted again when a script of the section redraws its text.
     The frame answers with the side threads whose passage it found, and posts that list
     again when a redraw changes it, so the page shows a chip in the section's heading
     only for the others, as in a Markdown section.
   - The reveal (page -> frame), answered by "revealed" (frame -> page): a passage to
     show. The frame highlights it for a moment and answers with where it sits, so the
     page scrolls to it; the frame takes the height of its content, so the scrolling is
     the page's.
   - The thread click (frame -> page): a click, with nothing selected, on a passage
     highlighted for a side thread gives the thread's id and where the passage sits, so
     the page opens that thread on it. Under touch controls (the device's main pointer
     cannot hover) a tap on an underlined term in that passage shows the term's tip
     instead (the term hover), and a tap on the rest of it opens the thread.
   - The changes (page -> frame): the passages an agent added since the last batch or
     « mark read ». The page finds them by comparing the section's visible text now and
     then; the frame highlights a passage only while the pointer is over a block holding
     it (the block of its start or of its end, so a passage over two blocks shows whole
     when either is hovered), or, under touch controls, from a tap on that block until a
     tap elsewhere; the page's bar marks the whole frame. With them, `rewrites`: the
     writer's rewrites of an inline edit this section shows, each {marks (the block
     marks of the blocks holding it), after (your text as the file held it: the block's
     content with its inline tags), tip (the hover text)}. The frame gives each block a
     bar in the info colour (`data-vc-rewrite`, a shadow left of its box: no layout
     change) and paints the words of its runs of text that are not in your after
     ("ev-rewrite"), always, not only under the pointer; the green leaves those blocks.
   - The terms (page -> frame): the lexicon terms, the one this section is the home of,
     and the words the vocabulary audit flags in it. The frame underlines each
     occurrence by painting a style over the word, as it paints the anchors: no element
     of the section is changed, so its scripts find their text as they wrote it.
   - The term hover (frame -> page): the underlined word the pointer rests on and where
     it sits, or nothing once the pointer leaves it, so the page shows that term's tip.
     Off a term, the pointer on a rewrite's coloured words or bar, or anywhere over a
     block whose rewrite only removed words, posts the rewrite's hover text the same way,
     as the key {tip}.
     Under touch controls, the word tapped, or nothing on a tap elsewhere or a scroll;
     a term tapped again is posted again, since the page may have hidden its tip.
   - The pins (page -> frame): one entry per element of the drawing bearing open pin
     records, {element (an id in the section), pins (their ids), tone (a kind of pin, or
     "waiting")}. The frame sets `data-vc-pin` (the pin ids, space-separated) and
     `data-vc-tone` (the tone) on each element, which frame.css draws as the mark (the
     kind's colour, or grey), and sets them again when a script of the section
     redraws its text. Unlike the paint of passages, this changes attributes of the
     section's elements; its scripts never read them.
   - The pin click (frame -> page): a click, with nothing selected and off a side
     thread's passage: the innermost marked element it falls in (`element`, its id), its
     pin ids and where it sits, so the page opens their pin window on that element (a
     marked element inside another opens only its own pins); no pin when it falls in
     none, even in a frame with no mark, so the page closes the window.
   - The escape (frame -> page): Escape pressed in the frame, which holds the focus after
     a click in it, so the page closes its pin window as on its own Escape.
   - The element reveal (page -> frame), answered by "revealed" (frame -> page): the
     element of a pin to show. The frame opens its holders (and selects it when it is a
     tab of the kit), then answers with where it sits, as for a passage.
   - The tap (frame -> page) and the tap elsewhere (page -> frame), under touch controls
     only: the frame says it was tapped, so the page clears the paint of a changed passage
     in its own text and has every other frame clear its paint; a tap on the page's own
     text has every frame clear it.
   - The channel (frame -> page), answered by "channel-answer" (page -> frame): a request
     of the section's own script, {id (a prefix of the frame's load, and its count), op
     ("load", "save" or "ask"), saved (save), key, instruction and schema (ask)}. The page
     runs it against its server (app.js) and answers {id, ok, data} or {id, ok: false,
     error}. The published page answers from the published files instead (reader.js),
     with no server behind it, and adds `reason: "not-received"` to the answer to a
     request never received before publishing.
   - The edit lock (page -> frame), {locked}: whether the blocks of this section open for
     an inline edit. The page posts it at load and whenever the batch state changes:
     locked while the last batch is processing, and always for a section whose blocks
     never open (the drawing, a refactor section). A frame no page unlocks (the published
     page, a vault note, a frame opened alone) opens nothing. A block open when the lock
     arrives stays open, under a notice that its save is refused until the batch is done.
   - The edit open (frame -> page), {block}: the reader opened block n (see "inline
     edit" below), by a click or by moving the caret to it from another block of the
     frame. The page marks the section read and keeps one block open in the page: it
     saves the block open elsewhere first, and answers with the edit close when that
     block keeps its words (its save refused).
   - The edit dirty (frame -> page), {dirty}: whether the open block now holds unsaved
     words, posted each time that flips as the reader types.
   - The edit close (page -> frame), {save}: close the open block, saved first with
     `save` (the reader opened a block elsewhere), else dropped. A save refused keeps
     it open, and the frame answers with the edit kept (frame -> page).
   - The edit save (frame -> page), {block, before, after, splits}, {block, before,
     content} or {block, before, delete: true}, with `close` and `reopen`: the open
     block's runs of text at open and now and its line breaks, sent only once the tag
     lock holds, or its deletion when it was emptied. A save of its words alone, as you
     type, keeps the block open (`close` false); a line break, a deletion or changed
     tags close it, and `reopen` ({block, caret}) names the block the caret went to. The
     page posts it to its server and answers with the edit saved, {ok: true} or {ok:
     false, status, error}: on ok the frame keeps the block open on the runs it saved,
     or closes it, else it shows the error under it and keeps your words.
   - The edit open at (page -> frame), {block, caret}: open block n, the caret placed
     by `caret`: the block a save that closed the open one sent the caret to, once the
     frame reloaded on the new file.
   - The edit closed (frame -> page): the open block closed, by Esc, ⌘↵, a click
     outside it, the edit close or a save.

   The channel is the section's script's way to ask an agent for data and draw the answer
   itself, without its section being redrawn: the frame script gives every section a
   global `viewConcept` object, whose three calls each return a Promise.
   - `viewConcept.load()` -> {saved, received}: the section's entry of the parameters file,
     what its script saved last and the answers it received (each {} when none).
   - `viewConcept.save(saved)`: replace what the section's script saved (an object), kept
     by the server across every redraw of the section.
   - `viewConcept.ask(key, instruction, schema)` -> the answer: a small agent answers the
     instruction with data held to the JSON schema, kept as `received[key]`. It takes the
     seconds of a model call; it rejects with an Error when the agent fails, times out or
     breaks the schema, or when no page answers (a frame opened alone, a vault note). On
     a published page, a request never received before publishing rejects with an Error
     named "NotReceivedError": no failure, only nothing to draw.

   The frame script also runs the component kit's tabs (`.tabs`, see frame.css): a click
   on a `.tab` selects it and shows its panel, the n-th `.tab-panel` child of its `.tabs`,
   hiding the others; at load each `.tabs` is made consistent (no tab selected: the
   first). The section writes no script for them. A passage can sit in a holder that hides
   it, a closed <details> or a hidden `.tab-panel`: it is found but has no box on screen.
   So before measuring a passage to reveal, the frame opens each holder around it (sets
   `open` on the <details>, selects the panel's tab); and the first time it finds a
   passage of a comment, a side thread or a change, it opens its holders once, and
   remembers the passage, so a tab the reader closes afterwards is not reopened by a later
   message. A term opens nothing.

   Every highlight and underline is painted again when a script of the section redraws
   its text, from the anchors, changes and terms the frame already holds. Text a script
   paints into a <canvas> is pixels, not text: it cannot be selected, highlighted nor
   underlined.

   Inline edit: the server writes a block mark, `data-block="<n>"`, on each paragraph,
   list item, heading and table cell of the section's file that holds written text as it
   serves it (text a script draws, or fills into an element the file holds empty, has
   none). While the page leaves editing unlocked, pointing at a marked element (or
   tapping it, under touch controls) shows « edit » beside it; a click opens it in place
   as editable text, its inline tags locked: only its runs of text change (the text
   nodes of the element up to its first nested block, which stays closed, leaving out
   those inside a script or a style; the element's text after a nested block is in no
   run and must stay as it is). In a paragraph or a list item, Enter with the caret in
   text that is the block's own (not inside a link or a styled word) breaks the line
   there, a `<br data-vc-split>` on screen: saved, the block becomes two paragraphs, or
   two items (the splits, each a run and an offset into its text after; a break with no
   text on one side is dropped). Elsewhere Enter adds nothing; a pasted line break
   becomes a space. ⌘↵ on a block emptied of its text (and holding no nested block)
   deletes it: the edit save carries `delete`. Otherwise ⌘↵ checks the tag lock (the
   same elements in the same places, and the same number of runs as at open, the line
   breaks left out): held, the runs before and after, and the splits, go to the page (the
   edit save), so the file keeps its tags byte for byte; broken (a paste over a styled
   word drops it), the block's whole content goes as the screen shows it, one HTML
   string per block its line breaks make (`content`), unless the block holds a nested
   one: then the save is refused under the block and the block stays open. A space the
   browser wrote as a non-breaking one (U+00A0, as it does for a space typed at the end
   of a text node) is saved as a space; a U+00A0 the run held at open is kept. Esc puts
   the block's text back as it was and closes it. One block opens at a time in a frame:
   while one is open no other shows its mark. The mark and the notice
   live in a shadow root on <html>, out of the section's text and styles. */
(function () {
  var root = document.documentElement;
  if (!root.hasAttribute("data-theme")) {
    var dark = window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches;
    root.setAttribute("data-theme", dark ? "tokyo-night" : "catppuccin-latte");
  }
  var framed = parent !== window;
  // Touch controls: the device's main pointer cannot hover (a finger), as the page reads it.
  var touch = window.matchMedia ? matchMedia("(hover: none)").matches : false;
  function post(message) { if (framed) parent.postMessage(message, "*"); }

  /* ---- the channel ---- */
  var LOAD_WAIT = 15000, ASK_WAIT = 200000; // ms before a request with no answer rejects
  // A call's id: this load's own prefix and its count. The page may reload the frame
  // while an ask runs; the answer to a call of the previous load then finds no call here
  // and is dropped, instead of resolving the call of this load that has its count.
  var calls = {}, callCount = 0, loadId = Math.random().toString(36).slice(2, 10);
  function request(op, fields, wait) {
    return new Promise(function (resolve, reject) {
      if (!framed) { reject(new Error("viewConcept: no page to ask")); return; }
      var id = loadId + ":" + ++callCount;
      var timer = setTimeout(function () {
        delete calls[id];
        reject(new Error("viewConcept: no answer from the page"));
      }, wait);
      calls[id] = { resolve: resolve, reject: reject, timer: timer };
      var message = { viewConcept: "channel", id: id, op: op };
      for (var k in fields) message[k] = fields[k];
      post(message);
    });
  }
  function answered(d) {
    var c = calls[d.id];
    if (!c) return;
    delete calls[d.id];
    clearTimeout(c.timer);
    if (d.ok) { c.resolve(d.data); return; }
    var error = new Error(String(d.error || "viewConcept: the request failed"));
    if (d.reason === "not-received") error.name = "NotReceivedError";
    c.reject(error);
  }
  window.viewConcept = {
    load: function () { return request("load", {}, LOAD_WAIT); },
    save: function (saved) {
      if (!saved || typeof saved !== "object" || Array.isArray(saved)) return Promise.reject(new Error("viewConcept.save takes an object"));
      return request("save", { saved: saved }, LOAD_WAIT);
    },
    ask: function (key, instruction, schema) {
      if (!key || !instruction || !schema || typeof schema !== "object") {
        return Promise.reject(new Error("viewConcept.ask takes a key, an instruction and a JSON schema"));
      }
      return request("ask", { key: String(key), instruction: String(instruction), schema: schema }, ASK_WAIT);
    },
  };

  /* ---- the height ---- */
  var last = -1;
  function postHeight() {
    var height = Math.ceil(root.getBoundingClientRect().height);
    if (height === last) return;
    last = height;
    post({ viewConcept: "height", height: height });
  }
  if (window.ResizeObserver) new ResizeObserver(postHeight).observe(root);
  addEventListener("load", postHeight);

  /* ---- quotes <-> ranges, as the page finds them in a Markdown section ---- */
  var HIDDEN = { SCRIPT: 1, STYLE: 1, NOSCRIPT: 1, TEMPLATE: 1 };
  // The elements whose text is not run on with the text around them (as app.js): a space
  // stands between two of them, so two paragraphs do not make one word.
  var BLOCKS = "address, article, aside, blockquote, dd, details, div, dl, dt, figcaption, figure, footer, " +
    "form, h1, h2, h3, h4, h5, h6, header, hr, li, main, nav, ol, p, pre, section, summary, table, td, th, tr, ul, " +
    "button, caption, label, option, text, tspan, br";
  function collapse(s) { return s.replace(/\s+/g, " ").trim(); }

  // The section's text, whitespace collapsed and its scripts and styles left out, with
  // the DOM position of every character (the space between two blocks takes the
  // position of the character after it).
  function textIndex() {
    var text = "", pos = [], space = true, block = null;
    if (!document.body) return { text: text, pos: pos };
    var walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) {
        for (var p = n.parentElement; p; p = p.parentElement) {
          if (HIDDEN[p.tagName] || p.classList.contains("vc-math")) return NodeFilter.FILTER_REJECT;
        }
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    while (walker.nextNode()) {
      var n = walker.currentNode, b = n.parentElement.closest(BLOCKS);
      if (b !== block && !space && n.data.length) { text += " "; pos.push([n, 0]); space = true; }
      block = b;
      for (var i = 0; i < n.data.length; i++) {
        var ws = /\s/.test(n.data[i]);
        if (ws && space) continue;
        text += ws ? " " : n.data[i];
        pos.push([n, i]);
        space = ws;
      }
    }
    return { text: text, pos: pos };
  }

  function findQuote(index, quote, prefix) {
    var q = collapse(quote || "");
    if (!q) return null;
    // The prefix is collapsed, so a space between it and the quote is trimmed off it.
    var p = collapse(prefix || ""), at = -1;
    if (p) {
      at = index.text.indexOf(p + q);
      if (at >= 0) at += p.length;
      else if ((at = index.text.indexOf(p + " " + q)) >= 0) at += p.length + 1;
    }
    if (at < 0) at = index.text.indexOf(q);
    if (at < 0) return null;
    var s = index.pos[at], e = index.pos[at + q.length - 1];
    var r = document.createRange();
    r.setStart(s[0], s[1]);
    r.setEnd(e[0], e[1] + 1);
    return r;
  }

  /* ---- the kit's tabs and the holders of a passage ---- */
  function tabsOf(tabs) {
    var row = null, panels = [];
    for (var i = 0; i < tabs.children.length; i++) {
      var c = tabs.children[i];
      if (!row && c.classList.contains("tab-row")) row = c;
      else if (c.classList.contains("tab-panel")) panels.push(c);
    }
    var buttons = row ? Array.prototype.filter.call(row.children, function (c) { return c.classList.contains("tab"); }) : [];
    return { buttons: buttons, panels: panels };
  }
  // Select the k-th tab of a `.tabs` and show its panel; the others are hidden.
  function selectTab(tabs, k) {
    var t = tabsOf(tabs);
    t.buttons.forEach(function (b, i) { b.setAttribute("aria-selected", i === k ? "true" : "false"); });
    t.panels.forEach(function (p, i) { if (i === k) p.removeAttribute("hidden"); else p.setAttribute("hidden", ""); });
  }
  function initTabs() {
    Array.prototype.forEach.call(document.querySelectorAll(".tabs"), function (tabs) {
      var t = tabsOf(tabs), k = 0;
      t.buttons.forEach(function (b, i) { if (!k && b.getAttribute("aria-selected") === "true") k = i; });
      selectTab(tabs, k);
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", initTabs);
  else initTabs();

  /* ---- maths ----
     `$…$` (inline) and `$$…$$` (display) written in a text node of the section are
     typeset with KaTeX, loaded from jsDelivr the first time a section holds one (no
     connection: the TeX stays as written). Each formula becomes a <span class="vc-math">
     holding its source in `data-tex`; a `$` followed by a space or preceded by one, or
     followed by a digit, opens or closes nothing, so « $5 and $10 » stays text. Code,
     scripts and styles are left as they are. A block opened for an inline edit gets its
     sources back as text, its text nodes merged as the file holds them, and its maths are
     typeset again when it closes. The text index (quotes, terms, changes) skips a
     typeset formula. */
  var KATEX = "https://cdn.jsdelivr.net/npm/katex@0.16.22/dist/";
  var MATH_SKIP = { SCRIPT: 1, STYLE: 1, NOSCRIPT: 1, TEMPLATE: 1, CODE: 1, PRE: 1, TEXTAREA: 1 };
  var MATH_RE = /\$\$([^$]+?)\$\$|\$(?![\s$])((?:[^$\\\n]|\\.)+?)(?<![\s\\])\$(?!\d)/g;
  var katexLoad = null;
  function loadKatex() {
    if (window.katex) return Promise.resolve(window.katex);
    if (!katexLoad) katexLoad = new Promise(function (ok, ko) {
      var css = document.createElement("link");
      css.rel = "stylesheet";
      css.href = KATEX + "katex.min.css";
      document.head.appendChild(css);
      var s = document.createElement("script");
      s.src = KATEX + "katex.min.js";
      s.onload = function () { window.katex ? ok(window.katex) : ko(); };
      s.onerror = ko;
      document.head.appendChild(s);
    });
    return katexLoad;
  }
  function mathNodes(scope) {
    var out = [];
    if (!scope) return out;
    var walker = document.createTreeWalker(scope, NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) {
        for (var p = n.parentElement; p; p = p.parentElement) {
          if (MATH_SKIP[p.tagName] || p.classList.contains("vc-math") || p.hasAttribute("data-vc-editing")) return NodeFilter.FILTER_REJECT;
        }
        MATH_RE.lastIndex = 0;
        return MATH_RE.test(n.data) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP;
      },
    });
    while (walker.nextNode()) out.push(walker.currentNode);
    return out;
  }
  function typesetMath(scope) {
    var found = mathNodes(scope || document.body);
    if (!found.length) return;
    loadKatex().then(function (k) {
      found.forEach(function (n) {
        if (!n.parentNode || n.parentElement.closest("[data-vc-editing]")) return;
        var frag = document.createDocumentFragment(), t = n.data, last = 0, m;
        MATH_RE.lastIndex = 0;
        while ((m = MATH_RE.exec(t))) {
          if (m.index > last) frag.appendChild(document.createTextNode(t.slice(last, m.index)));
          var span = document.createElement("span");
          span.className = "vc-math";
          span.setAttribute("data-tex", m[0]);
          var display = m[1] !== undefined;
          // renderToString, not render: render refuses a document in quirks mode (a
          // section file with no doctype).
          try { span.innerHTML = k.renderToString(display ? m[1] : m[2], { displayMode: display, throwOnError: false }); }
          catch (e) { span.textContent = m[0]; }
          frag.appendChild(span);
          last = m.index + m[0].length;
        }
        if (last < t.length) frag.appendChild(document.createTextNode(t.slice(last)));
        n.parentNode.replaceChild(frag, n);
      });
    }, function () { /* no connection: the TeX stays as written */ });
  }
  // The block's formulas back to their source, its text nodes merged as the file holds them.
  function untypesetMath(el) {
    var maths = el.querySelectorAll(".vc-math");
    if (!maths.length) return;
    Array.prototype.forEach.call(maths, function (m) {
      m.parentNode.replaceChild(document.createTextNode(m.getAttribute("data-tex")), m);
    });
    el.normalize();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", function () { typesetMath(); });
  else typesetMath();
  addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest(".tab");
    var row = b && b.parentElement, tabs = row && row.parentElement;
    if (!tabs || !row.classList.contains("tab-row") || !tabs.classList.contains("tabs")) return;
    selectTab(tabs, tabsOf(tabs).buttons.indexOf(b));
  });

  // Open every holder around a node: each closed <details> it is in (not its summary,
  // which shows while closed) and each hidden `.tab-panel` (by selecting its tab).
  function openFrom(node) {
    var child = null;
    for (var p = node && (node.nodeType === 1 ? node : node.parentElement); p; child = p, p = p.parentElement) {
      if (p.tagName === "DETAILS" && !p.open && !(child && child.tagName === "SUMMARY" && child.parentElement === p)) p.open = true;
      else if (p.classList.contains("tab-panel") && p.hasAttribute("hidden") && p.parentElement && p.parentElement.classList.contains("tabs")) {
        var k = tabsOf(p.parentElement).panels.indexOf(p);
        if (k >= 0) selectTab(p.parentElement, k);
      }
    }
  }
  function openHolders(range) {
    openFrom(range.startContainer);
    if (range.endContainer !== range.startContainer) openFrom(range.endContainer);
  }
  // The passages (comment, side thread, change) whose holders were opened once already.
  var opened = {};
  function openOnce(passage, range) {
    var key = collapse(passage.prefix || "") + "\n" + collapse(passage.quote || "");
    if (opened[key]) return;
    opened[key] = true;
    openHolders(range);
  }

  /* ---- the selection ---- */
  var selected = false;
  function selection() {
    var sel = getSelection();
    if (!sel.rangeCount || sel.isCollapsed) return null;
    var range = sel.getRangeAt(0);
    if (editing && editing.el.contains(range.commonAncestorContainer)) return null; // the words being edited
    var quote = collapse(sel.toString());
    if (!quote) return null;
    var index = textIndex(), k = 0;
    while (k < index.pos.length && range.comparePoint(index.pos[k][0], index.pos[k][1]) < 0) k++;
    var r = range.getBoundingClientRect();
    var common = range.commonAncestorContainer;
    if (common.nodeType !== 1) common = common.parentElement;
    var marked = common && common.closest ? common.closest("[data-vc-pin]") : null;
    return { quote: quote, prefix: collapse(index.text.slice(0, k)).slice(-32),
             rect: { left: r.left, top: r.top, right: r.right, bottom: r.bottom },
             element: marked ? marked.id : drawnElement(common) };
  }
  // The nearest element holding `node` whose id is a drawing's element id (e1, e2…), "".
  var ELEMENT_ID = /^e[0-9]+$/;
  function drawnElement(node) {
    for (var n = node; n && n.nodeType === 1; n = n.parentElement) if (ELEMENT_ID.test(n.id || "")) return n.id;
    return "";
  }
  // Posted on every change of the selection: a finger releases no mouse button.
  var lastQuote = null;
  function postSelection() {
    var s = selection();
    if (!s && !selected) return null;
    var key = s ? s.prefix + "\n" + s.quote + "\n" + s.rect.top + "," + s.rect.left + "\n" + s.element : "";
    if (key === lastQuote) return s;
    lastQuote = key;
    selected = !!s;
    post(s ? { viewConcept: "selection", quote: s.quote, prefix: s.prefix, rect: s.rect, element: s.element }
           : { viewConcept: "selection", quote: "" });
    return s;
  }
  var selectionTimer = null;
  document.addEventListener("selectionchange", function () {
    clearTimeout(selectionTimer);
    selectionTimer = setTimeout(postSelection, 0);
  });
  addEventListener("mouseup", function (e) {
    setTimeout(function () {
      var s = postSelection();
      if (clickOpens(e, s)) return;
      if (!s && !touch && !inEditing(e.target)) clickAt(e.target, e.clientX, e.clientY);
    }, 0);
  });

  /* ---- the anchors, the changes, the terms and the reveal ---- */
  var anchors = []; // { kind: draft | sent | thread, quote, prefix, thread? }
  var changes = []; // { quote, prefix }
  var rewrites = []; // { marks, after, tip }: the rewrites of your inline edits shown
  var rewriteHits = []; // { item: { key: { tip } }, blocks, ranges, removal } as last painted
  var terms = [];   // { term, kind: term | def | audit, key }
  var focus = null; // { quote, prefix } of the passage being revealed
  var pins = [];    // { element, pins: [pin ids], tone }: the marked elements of the drawing
  var threadRanges = [], termRanges = []; // [anchor, range], [term, range] as last painted
  var changeRanges = []; // [blocks holding the change's start and end, range] as last found
  var pointer = null;    // { x, y } of the pointer over the frame, null once it left
  var shownChanges = null; // the indexes in changeRanges painted now, joined
  var placed = null; // the side threads' ids last posted as "placed", joined
  var KINDS = ["draft", "sent", "thread", "focus", "updated", "rewrite", "term", "def", "audit"];
  var marks = document.createElement("style");
  marks.textContent =
    "::highlight(ev-draft) { background-color: var(--flagbg); }\n" +
    "::highlight(ev-sent) { background-color: var(--accentbg); }\n" +
    "::highlight(ev-thread) { background-color: var(--altbg); }\n" +
    "::highlight(ev-focus) { background-color: var(--accent); color: var(--on-accent); }\n" +
    "::highlight(ev-updated) { background-color: var(--okbg); text-decoration: underline 2px var(--ok); text-underline-offset: 3px; }\n" +
    "::highlight(ev-rewrite) { background-color: var(--infobg); text-decoration: underline 2px var(--info); text-underline-offset: 3px; }\n" +
    "[data-vc-rewrite] { box-shadow: -3px 0 var(--bg), -6px 0 var(--info); }\n" +
    "::highlight(ev-term) { text-decoration: underline dotted var(--line-strong); text-underline-offset: 3px; }\n" +
    "::highlight(ev-def) { text-decoration: underline solid var(--accent); text-underline-offset: 3px; }\n" +
    "::highlight(ev-audit) { text-decoration: underline wavy var(--warn); text-underline-offset: 3px; }\n" +
    "[data-vc-editing] { outline: 1px solid var(--accent); outline-offset: 2px; background-color: var(--raised); }\n";
  (document.head || root).appendChild(marks);

  // Letter-aware word boundaries, as the page uses: "état" does not match in "étatique".
  function escapeRe(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }
  function termRe(term) {
    try { return new RegExp("(?<![\\p{L}\\p{N}])" + escapeRe(term) + "(?![\\p{L}\\p{N}])", "giu"); }
    catch (err) { return null; }
  }
  function rangeAt(index, start, end) {
    var s = index.pos[start], e = index.pos[end - 1];
    var r = document.createRange();
    r.setStart(s[0], s[1]);
    r.setEnd(e[0], e[1] + 1);
    return r;
  }

  // The underlines, in the page's order: the audit's first, then the home section's
  // first occurrence of its term, then every other occurrence; a word already
  // underlined is not underlined again.
  function underline(index) {
    var taken = [], out = [];
    var free = function (a, b) { return taken.every(function (t) { return b <= t[0] || a >= t[1]; }); };
    ["audit", "def", "term"].forEach(function (kind) {
      terms.forEach(function (t) {
        if (t.kind !== kind || !String(t.term || "").trim()) return;
        var re = termRe(String(t.term)), m;
        if (!re) return;
        while ((m = re.exec(index.text))) {
          var a = m.index, b = a + m[0].length;
          if (!m[0].length) { re.lastIndex++; continue; }
          if (!free(a, b)) continue;
          taken.push([a, b]);
          out.push([t, rangeAt(index, a, b)]);
          if (kind === "def") break;
        }
      });
    });
    return out;
  }

  // The answer to the anchors: posted after each anchors message (answer set), and
  // after a redraw only when the list of side threads found changed.
  function postPlaced(answer) {
    var ids = threadRanges.map(function (tr) { return String(tr[0].thread); });
    var key = ids.join("\n");
    if (!answer && key === placed) return;
    placed = key;
    post({ viewConcept: "placed", threads: ids });
  }

  function highlight(answer) {
    if (!window.CSS || !CSS.highlights) { if (answer) post({ viewConcept: "placed", threads: [] }); return; }
    var index = textIndex(), ranges = {};
    KINDS.forEach(function (k) { ranges[k] = []; });
    threadRanges = [];
    anchors.forEach(function (a) {
      var r = ranges[a.kind] && findQuote(index, a.quote, a.prefix);
      if (!r) return;
      openOnce(a, r);
      ranges[a.kind].push(r);
      if (a.kind === "thread" && a.thread) threadRanges.push([a, r]);
    });
    ranges.rewrite = markRewrites();
    changeRanges = [];
    changes.forEach(function (c) {
      var r = findQuote(index, c.quote, c.prefix);
      if (!r) return;
      openOnce(c, r);
      // A rewritten block shows the rewrite's colour, not the green: the passage stops at it.
      var from = rewrittenBlock(r.startContainer), to = rewrittenBlock(r.endContainer);
      if (from) r.setStartAfter(from);
      if (to) r.setEndBefore(to);
      if (r.collapsed || !r.toString().trim()) return;
      changeRanges.push([[blockOf(r.startContainer), blockOf(r.endContainer)], r]);
    });
    var under = pointer && document.elementFromPoint(pointer.x, pointer.y);
    shownChanges = hoveredChanges(under).join(",");
    ranges.updated = hoveredChanges(under).map(function (k) { return changeRanges[k][1]; });
    var f = focus && findQuote(index, focus.quote, focus.prefix);
    if (f) ranges.focus.push(f);
    termRanges = underline(index);
    termRanges.forEach(function (tr) { ranges[tr[0].kind].push(tr[1]); });
    KINDS.forEach(function (k) {
      CSS.highlights.set("ev-" + k, new (Function.prototype.bind.apply(Highlight, [null].concat(ranges[k])))());
    });
    postPlaced(answer);
  }

  /* The rewrite highlight: each rewrite's blocks get the bar, and the words of their runs
     of text (a nested block's left out, as an inline edit opens them) that your after
     does not hold are painted. Returns the ranges painted, one per run of such words. */
  function markRewrites() {
    var marked = document.querySelectorAll("[data-vc-rewrite]");
    for (var i = 0; i < marked.length; i++) marked[i].removeAttribute("data-vc-rewrite");
    rewriteHits = [];
    var painted = [];
    rewrites.forEach(function (rw) {
      var els = (rw.marks || []).map(function (n) {
        return document.querySelector('[data-block="' + Number(n) + '"]');
      }).filter(Boolean);
      if (!els.length) return;
      var own = [];
      els.forEach(function (el) { own = own.concat(runWords(el)); });
      var inserted = insertedWords(afterWords(String(rw.after || "")), own.map(function (w) { return w.text; }));
      var h = { item: { key: { tip: String(rw.tip || "") } }, blocks: els, ranges: [], removal: true };
      var run = null;
      own.forEach(function (w, k) {
        if (!inserted[k]) { run = null; return; }
        h.removal = false;
        if (run && run.el === w.el) run.range.setEnd(w.range.endContainer, w.range.endOffset);
        else { run = { el: w.el, range: w.range.cloneRange() }; h.ranges.push(run.range); }
      });
      els.forEach(function (el) { el.setAttribute("data-vc-rewrite", ""); });
      painted = painted.concat(h.ranges);
      rewriteHits.push(h);
    });
    return painted;
  }
  // The block holding the rewrite highlight whose own text holds `node`, or null.
  function rewrittenBlock(node) {
    var e = node && (node.nodeType === 1 ? node : node.parentElement);
    var b = e && e.closest("[data-block]");
    return b && b.hasAttribute("data-vc-rewrite") ? b : null;
  }
  // The words of a block's runs of text, each with its range: the runs are joined, so a
  // word over two text nodes (`gate<em>s</em>`) is one, as in your after.
  function runWords(el) {
    var text = "", pos = [], out = [], re = /\S+/g, m;
    runNodes(el).forEach(function (n) {
      for (var i = 0; i < n.data.length; i++) { text += n.data[i]; pos.push([n, i]); }
    });
    while ((m = re.exec(text))) {
      var s = pos[m.index], e = pos[m.index + m[0].length - 1], r = document.createRange();
      r.setStart(s[0], s[1]);
      r.setEnd(e[0], e[1] + 1);
      out.push({ text: m[0], range: r, el: el });
    }
    return out;
  }
  // The words of your after, a block's content as the file held it: parsed inert (a
  // template), its text nodes joined outside scripts and styles.
  function afterWords(html) {
    var t = document.createElement("template");
    t.innerHTML = html;
    var text = "", walker = document.createTreeWalker(t.content, NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) {
        for (var p = n.parentElement; p; p = p.parentElement) if (RUN_SKIP[p.tagName]) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    while (walker.nextNode()) text += walker.currentNode.data;
    return text.split(/\s+/).filter(Boolean);
  }
  // Which words of `b` are not in `a`, as {index: true}: longest common subsequence; a
  // pair too large to compare counts as rewritten whole.
  function insertedWords(a, b) {
    var n = a.length, m = b.length, out = {}, i, j;
    if (n * m > 4e6) { for (j = 0; j < m; j++) out[j] = true; return out; }
    var L = new Int32Array((n + 1) * (m + 1)); // L[i*(m+1)+j]: LCS of a[i..] and b[j..]
    for (i = n - 1; i >= 0; i--) {
      for (j = m - 1; j >= 0; j--) {
        L[i * (m + 1) + j] = a[i] === b[j] ? L[(i + 1) * (m + 1) + j + 1] + 1
          : Math.max(L[(i + 1) * (m + 1) + j], L[i * (m + 1) + j + 1]);
      }
    }
    i = 0; j = 0;
    while (j < m) {
      if (i < n && a[i] === b[j]) { i++; j++; }
      else if (i === n || L[i * (m + 1) + j + 1] >= L[(i + 1) * (m + 1) + j]) out[j++] = true;
      else i++;
    }
    return out;
  }
  // The rewrite whose hover text shows at (x, y), with its box: its coloured words, its
  // bar (left of a block's box), or anywhere over a block whose rewrite only removed words.
  function rewriteAt(x, y) {
    var i, j, k;
    for (i = 0; i < rewriteHits.length; i++) {
      var h = rewriteHits[i];
      for (j = 0; j < h.ranges.length; j++) {
        var rects = h.ranges[j].getClientRects();
        for (k = 0; k < rects.length; k++) {
          var r = rects[k];
          if (x >= r.left && x <= r.right && y >= r.top && y <= r.bottom) return [h.item, r];
        }
      }
    }
    for (i = 0; i < rewriteHits.length; i++) {
      for (j = 0; j < rewriteHits[i].blocks.length; j++) {
        var b = rewriteHits[i].blocks[j].getBoundingClientRect();
        if (y < b.top || y > b.bottom) continue;
        if (x >= b.left - 8 && (x < b.left || (rewriteHits[i].removal && x <= b.right))) return [rewriteHits[i].item, b];
      }
    }
    return null;
  }

  // The block a change passage's start or end sits in.
  function blockOf(node) {
    var e = node.nodeType === 1 ? node : node.parentElement;
    return e && e.closest(BLOCKS);
  }
  // The indexes of the changes with a block holding `target`.
  function hoveredChanges(target) {
    var out = [];
    if (target) changeRanges.forEach(function (cr, k) {
      if (cr[0].some(function (b) { return b && b.contains(target); })) out.push(k);
    });
    return out;
  }
  // Paint the changes of the blocks under the pointer, when they are not painted already.
  function paintChanges(target) {
    if (!window.CSS || !CSS.highlights) return;
    var shown = hoveredChanges(target);
    if (shown.join(",") === shownChanges) return;
    shownChanges = shown.join(",");
    CSS.highlights.set("ev-updated", new (Function.prototype.bind.apply(Highlight,
      [null].concat(shown.map(function (k) { return changeRanges[k][1]; }))))());
  }

  // A script that redraws the section's text drops the ranges with the old nodes: find
  // the passages and the terms again once the change is done.
  var pending = false;
  function rehighlight() {
    if (pending || (!anchors.length && !changes.length && !rewrites.length && !terms.length && !focus && !pins.length)) return;
    pending = true;
    requestAnimationFrame(function () { pending = false; highlight(); markPins(); });
  }
  new MutationObserver(rehighlight).observe(root, { childList: true, characterData: true, subtree: true });

  function reveal(quote, prefix) {
    var r = findQuote(textIndex(), quote, prefix);
    if (!r) { post({ viewConcept: "revealed", found: false }); return; }
    openHolders(r);
    var b = r.getBoundingClientRect();
    post({ viewConcept: "revealed", found: true, top: b.top + scrollY, bottom: b.bottom + scrollY });
    focus = { quote: quote, prefix: prefix };
    highlight();
    setTimeout(function () { focus = null; highlight(); }, 1500);
  }

  /* ---- the pins ---- */
  function markPins() {
    var marked = document.querySelectorAll("[data-vc-pin]");
    for (var i = 0; i < marked.length; i++) { marked[i].removeAttribute("data-vc-pin"); marked[i].removeAttribute("data-vc-tone"); }
    pins.forEach(function (h) {
      var n = h.element && document.getElementById(h.element);
      if (!n || !Array.isArray(h.pins) || !h.pins.length) return;
      n.setAttribute("data-vc-pin", h.pins.join(" "));
      n.setAttribute("data-vc-tone", h.tone || "waiting");
    });
  }
  function revealElement(id) {
    var n = id && document.getElementById(id);
    if (!n) { post({ viewConcept: "revealed", found: false }); return; }
    openFrom(n);
    // A tab of the kit is shown by selecting it.
    var row = n.classList.contains("tab") && n.parentElement, tabs = row && row.parentElement;
    if (tabs && row.classList.contains("tab-row") && tabs.classList.contains("tabs")) {
      var k = tabsOf(tabs).buttons.indexOf(n);
      if (k >= 0) selectTab(tabs, k);
    }
    var b = n.getBoundingClientRect();
    post({ viewConcept: "revealed", found: true, top: b.top + scrollY, bottom: b.bottom + scrollY,
           left: b.left, right: b.right });
  }

  function rectOf(r) { return { left: r.left, top: r.top, right: r.right, bottom: r.bottom }; }
  function hit(list, x, y) {
    for (var i = 0; i < list.length; i++) {
      var rects = list[i][1].getClientRects();
      for (var j = 0; j < rects.length; j++) {
        var b = rects[j];
        if (x >= b.left && x <= b.right && y >= b.top && y <= b.bottom) return [list[i][0], b];
      }
    }
    return null;
  }

  /* ---- the thread click and the pin click ----
     A click outside every marked element posts an empty pin click even when the frame
     bears no mark: the page closes a pin window opened from its index line. */
  function clickAt(target, x, y) {
    var h = hit(threadRanges, x, y);
    if (h) { post({ viewConcept: "thread-click", thread: h[0].thread, rect: rectOf(h[1]) }); return; }
    var n = target && target.closest ? target.closest("[data-vc-pin]") : null;
    post(n ? { viewConcept: "pin-click", pins: n.getAttribute("data-vc-pin").split(" "),
               element: n.id, rect: rectOf(n.getBoundingClientRect()) }
           : { viewConcept: "pin-click", pins: [] });
  }

  /* ---- inline edit ----
     A block of the section (a paragraph, an item, a heading, a cell: `data-block`)
     edits in place, as a Markdown section's does in the page: a click opens it with the
     caret where you clicked (under touch controls, a tap shows « edit » beside it), it
     saves AUTOSAVE_DELAY after you stop typing and stays open, the arrows at its edge
     move the caret to the block before or after it in the frame, Enter starts a new
     paragraph, and Esc or ⌘↵ close it. Only its words change: its inline tags are
     locked. */
  var editLocked = true; // until the page unlocks it: a frame no page talks to opens nothing
  var editing = null;    // the open block: { el, n, before (its runs at open), rest, shape, original, off, had, saving, dirty, lockNote }
  var RUN_SKIP = { SCRIPT: 1, STYLE: 1, TEMPLATE: 1 };
  // The block tags, as frame.py counts them: a nested one is a block of its own.
  var BLOCK_SEL = "p, li, h1, h2, h3, h4, h5, h6, td, th";

  // The text nodes of a block outside scripts and styles, as [before its first nested
  // block, from that block on] (the nested blocks' own text left out of the second).
  function splitNodes(el) {
    var first = el.querySelector(BLOCK_SEL), runs = [], rest = [];
    var walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) {
        for (var p = n.parentElement; p && p !== el; p = p.parentElement) {
          if (RUN_SKIP[p.tagName]) return NodeFilter.FILTER_REJECT;
        }
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    while (walker.nextNode()) {
      var n = walker.currentNode;
      if (!first || first.compareDocumentPosition(n) & Node.DOCUMENT_POSITION_PRECEDING) runs.push(n);
      else if (n.parentElement.closest(BLOCK_SEL) === el) rest.push(n);
    }
    return [runs, rest];
  }
  // The runs of text of a block: its text nodes up to its first nested block, outside
  // scripts and styles, as frame.py's block_runs counts them.
  function runNodes(el) { return splitNodes(el)[0]; }
  // The block's own text after its first nested block: in no run, so it must not change.
  function restOf(el) { return textsOf(splitNodes(el)[1]).join(""); }
  function textsOf(nodes) { return nodes.map(function (n) { return n.data; }); }
  // The open block as a save reads it: its shape, its text after its nested block, its
  // runs (typed, see typed()) and its splits, from a copy whose line breaks are a
  // private character, its adjacent text nodes merged.
  var SPLIT = "\ue000";
  function editState(e) {
    var c = e.el.cloneNode(true);
    Array.prototype.forEach.call(c.querySelectorAll("br[data-vc-split]"), function (b) {
      b.parentNode.replaceChild(document.createTextNode(SPLIT), b);
    });
    c.normalize();
    var after = [], splits = [];
    textsOf(runNodes(c)).forEach(function (t, i) {
      var clean = "";
      for (var k = 0; k < t.length; k++) {
        if (t[k] === SPLIT) splits.push([i, clean.length]);
        else clean += t[k];
      }
      after.push(i < e.before.length ? typed(e.before[i], clean) : clean);
    });
    return { shape: shapeOf(c), rest: restOf(c), after: after, splits: keptSplits(after, splits) };
  }
  // The splits that leave text on both sides: a break at the start or the end of the
  // block, or two in a row, is dropped.
  function keptSplits(after, splits) {
    splits = splits.slice();
    for (;;) {
      var parts = [""];
      after.forEach(function (t, i) {
        var from = 0;
        splits.forEach(function (s) {
          if (s[0] !== i) return;
          parts[parts.length - 1] += t.slice(from, s[1]);
          parts.push("");
          from = s[1];
        });
        parts[parts.length - 1] += t.slice(from);
      });
      var blank = parts.findIndex(function (p) { return !p.trim(); });
      if (blank < 0 || !splits.length) return splits;
      splits.splice(blank < splits.length ? blank : blank - 1, 1);
    }
  }
  // The open block's content as HTML, one string per block it becomes (cut at its line
  // breaks), for a save whose tags changed: text escaped with its U+00A0 as spaces, the
  // elements as they stand with the frame's own attributes left out, a part with no text
  // dropped, a <br> the browser left at a part's end dropped.
  var OWN_ATTRS = ["contenteditable", "data-vc-editing", "data-block"];
  function contentParts(el) {
    var parts = [{ html: "", text: "" }];
    var esc = function (t) { return t.replace(/\u00a0/g, " ").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); };
    for (var c = el.firstChild; c; c = c.nextSibling) {
      var part = parts[parts.length - 1];
      if (c.nodeType === 3) { part.html += esc(c.data); part.text += c.data; }
      else if (c.nodeType === 8) part.html += "<!--" + c.data + "-->";
      else if (c.nodeType === 1 && c.matches("br[data-vc-split]")) parts.push({ html: "", text: "" });
      else if (c.nodeType === 1) {
        var k = c.cloneNode(true);
        [k].concat(Array.prototype.slice.call(k.querySelectorAll("*"))).forEach(function (n) {
          OWN_ATTRS.forEach(function (a) { n.removeAttribute(a); });
        });
        part.html += k.outerHTML;
        part.text += c.textContent;
      }
    }
    return parts.filter(function (p) { return p.text.trim(); })
      .map(function (p) { return p.html.replace(/(\s*<br>)+\s*$/, ""); });
  }
  // Whether the open block is emptied of its text and holds no nested block: saved, it is deleted.
  function emptied(e) { return !e.el.querySelector(BLOCK_SEL) && !e.el.textContent.trim(); }
  // The elements of a block, their text left out: the tag lock compares it at open and at save.
  function shapeOf(el) {
    var s = "";
    for (var c = el.firstChild; c; c = c.nextSibling) {
      if (c.nodeType !== 1) continue;
      s += "<" + c.tagName + (c.hasAttribute("data-block") ? " " + c.getAttribute("data-block") + "/>" : ">" + shapeOf(c) + "</>");
    }
    return s;
  }

  // The mark and the notice, in a shadow root: no text of the section, no style of it.
  var ui = null, markedEl = null, markTimer = null;
  function editUi() {
    if (ui) return ui;
    var host = document.createElement("vc-inline-edit");
    host.style.cssText = "position: absolute; top: 0; left: 0; width: 0; height: 0; z-index: 2147483647;";
    var shadow = host.attachShadow({ mode: "closed" });
    shadow.innerHTML =
      "<style>" +
      ".mark { position: absolute; font: 11px/18px var(--mono, monospace); padding: 0 6px; color: var(--muted);" +
      " background: var(--bg); border: 1px solid var(--line); cursor: pointer; }" +
      ".mark:hover { color: var(--accent); border-color: var(--accent); }" +
      ".notice { position: absolute; font: 12px/17px var(--mono, monospace); padding: 4px 8px; color: var(--warn);" +
      " background: var(--bg); border: 1px solid var(--warn); max-width: 60ch; }" +
      "[hidden] { display: none; }" +
      "</style><button class=\"mark\" hidden>edit</button><div class=\"notice\" hidden></div>";
    ui = { host: host, mark: shadow.querySelector(".mark"), notice: shadow.querySelector(".notice") };
    ui.mark.addEventListener("mousedown", function (e) { e.preventDefault(); });
    ui.mark.addEventListener("click", function (e) {
      e.stopPropagation();
      var b = markedEl;
      hideMark();
      if (b) openBlock(b);
    });
    ui.mark.addEventListener("mouseenter", function () { clearTimeout(markTimer); });
    ui.mark.addEventListener("mouseleave", function () { hideMark(true); });
    root.appendChild(host);
    return ui;
  }

  // The marked element under `target` that opens now, or null.
  function blockAt(target) {
    if (editLocked || editing || !target || !target.closest) return null;
    return target.closest("[data-block]");
  }
  function showMark(el) {
    var u = editUi();
    clearTimeout(markTimer);
    markedEl = el;
    u.mark.hidden = false;
    var r = el.getBoundingClientRect(), w = u.mark.offsetWidth;
    var left = r.left - w - 8 >= 0 ? r.left - w - 8 : r.right + w + 8 <= root.clientWidth ? r.right + 8 : r.right - w;
    u.mark.style.left = (left + scrollX) + "px";
    u.mark.style.top = (r.top + scrollY) + "px";
  }
  function hideMark(later) {
    clearTimeout(markTimer);
    if (later) { markTimer = setTimeout(function () { hideMark(); }, 400); return; }
    markedEl = null;
    if (ui) ui.mark.hidden = true;
  }


  // The notice under the open block (above it when the frame ends below); "" hides it.
  function notice(text) {
    var u = editUi();
    u.notice.textContent = text;
    u.notice.hidden = !text;
    if (editing) editing.lockNote = text === LOCK_NOTE;
    if (!text || !editing) return;
    var r = editing.el.getBoundingClientRect(), h = u.notice.offsetHeight;
    var below = r.bottom + scrollY + 4;
    u.notice.style.top = (below + h > root.scrollHeight && r.top + scrollY - h - 4 >= 0 ? r.top + scrollY - h - 4 : below) + "px";
    u.notice.style.left = (r.left + scrollX) + "px";
  }

  // The line height of a block, in pixels.
  function lineHeight(el) {
    var cs = getComputedStyle(el), lh = parseFloat(cs.lineHeight);
    return isNaN(lh) ? parseFloat(cs.fontSize) * 1.3 : lh;
  }
  // The rectangle of the first (or the last) character of a block's runs, or null.
  function runRect(el, last) {
    var nodes = runNodes(el).filter(function (n) { return n.data.length; });
    if (!nodes.length) return null;
    var n = last ? nodes[nodes.length - 1] : nodes[0], o = last ? n.data.length - 1 : 0;
    var r = document.createRange();
    r.setStart(n, o);
    r.setEnd(n, o + 1);
    var rs = r.getClientRects();
    return rs.length ? rs[last ? rs.length - 1 : 0] : null;
  }
  // The rectangle of the caret, or null when the selection is not a caret.
  function caretRect() {
    var sel = getSelection();
    if (!sel || !sel.rangeCount || !sel.isCollapsed) return null;
    var r = sel.getRangeAt(0), rs = r.getClientRects();
    if (rs.length) return rs[0];
    var n = r.startContainer;
    if (n.nodeType !== 3 || !n.data.length) return null;
    var o = Math.min(r.startOffset, n.data.length - 1), c = document.createRange();
    c.setStart(n, o);
    c.setEnd(n, o + 1);
    rs = c.getClientRects();
    return rs.length ? rs[0] : null;
  }
  // Whether the caret is on the open block's first (up) or last line, as wrapped on screen.
  function onEdgeLine(el, up) {
    var c = caretRect(), ref = runRect(el, !up);
    if (!c || !ref) return !!c && !ref;
    return Math.abs((up ? c.top - ref.top : c.bottom - ref.bottom)) < lineHeight(el) / 2;
  }
  // Whether the caret is at the start (or the end) of the open block's own text.
  function atEdge(el, end) {
    var sel = getSelection();
    if (!sel || !sel.rangeCount || !sel.isCollapsed) return false;
    var nodes = runNodes(el), r = document.createRange(), at = sel.getRangeAt(0);
    if (!nodes.length) return true;
    if (end) {
      var last = nodes[nodes.length - 1];
      r.setStart(at.startContainer, at.startOffset);
      r.setEnd(last, last.data.length);
    } else {
      r.setStart(nodes[0], 0);
      r.setEnd(at.startContainer, at.startOffset);
    }
    return !r.toString().length;
  }

  /* Puts the caret of a block just opened: "start", "end", {x, y} the point clicked, or
     {x, edge} a column on its first (edge "top") or last line. */
  function placeCaret(el, caret) {
    var sel = getSelection();
    if (!sel) return;
    var nodes = runNodes(el);
    if (caret && typeof caret.x === "number") {
      var b = el.getBoundingClientRect(), lh = lineHeight(el);
      var y = caret.edge === "top" ? b.top + lh / 2 : caret.edge === "bottom" ? b.bottom - lh / 2 : caret.y;
      var pos = null;
      if (document.caretRangeFromPoint) pos = document.caretRangeFromPoint(caret.x, y);
      else if (document.caretPositionFromPoint) {
        var cp = document.caretPositionFromPoint(caret.x, y);
        if (cp) { pos = document.createRange(); pos.setStart(cp.offsetNode, cp.offset); }
      }
      if (pos && el.contains(pos.startContainer)) { sel.collapse(pos.startContainer, pos.startOffset); return; }
      caret = caret.edge === "top" ? "start" : "end";
    }
    if (caret === "start" && nodes[0]) { sel.collapse(nodes[0], 0); return; }
    var end = nodes[nodes.length - 1];
    if (end) sel.collapse(end, end.data.length);
  }

  function openBlock(el, caret) {
    if (editLocked || editing || !el.hasAttribute("data-block")) return;
    untypesetMath(el);
    var nodes = runNodes(el);
    editing = { el: el, n: Number(el.getAttribute("data-block")), before: textsOf(nodes), rest: restOf(el), shape: shapeOf(el),
                original: Array.prototype.map.call(el.childNodes, function (c) { return c.cloneNode(true); }),
                off: [], had: el.getAttribute("contenteditable"), saving: null, resolveSave: null, timer: 0,
                refused: false, dirty: false, lockNote: false };
    // A nested block is a block of its own: it stays closed.
    Array.prototype.forEach.call(el.querySelectorAll(BLOCK_SEL), function (n) {
      if (n.hasAttribute("contenteditable")) return;
      n.setAttribute("contenteditable", "false");
      editing.off.push(n);
    });
    el.contentEditable = "plaintext-only";
    if (el.contentEditable !== "plaintext-only") el.contentEditable = "true";
    el.setAttribute("data-vc-editing", "");
    hideMark();
    el.focus();
    placeCaret(el, caret || "end");
    post({ viewConcept: "edit-open", block: editing.n });
  }

  // Close the open block: `restore` puts its text back as it was at open; `quiet` (the
  // caret moving to another block of the frame) tells the page nothing.
  function closeBlock(restore, quiet) {
    var e = editing;
    if (!e) return;
    editing = null;
    clearTimeout(e.timer);
    if (restore) {
      var nodes = runNodes(e.el);
      if (shapeOf(e.el) === e.shape && nodes.length === e.before.length) {
        nodes.forEach(function (n, i) { if (n.data !== e.before[i]) n.data = e.before[i]; });
      } else {
        while (e.el.firstChild) e.el.removeChild(e.el.firstChild);
        e.original.forEach(function (c) { e.el.appendChild(c); });
      }
    }
    e.off.forEach(function (n) { n.removeAttribute("contenteditable"); });
    if (e.had === null) e.el.removeAttribute("contenteditable");
    else e.el.setAttribute("contenteditable", e.had);
    e.el.removeAttribute("data-vc-editing");
    notice("");
    if (document.activeElement === e.el && !quiet) e.el.blur();
    typesetMath(e.el);
    if (!quiet) post({ viewConcept: "edit-closed" });
  }

  // A run's text as typed: the U+00A0 the browser writes for a typed space turned back
  // into a space, in the part of the run that changed since open (its common start and
  // end with the run at open kept as they were, so a U+00A0 the file held stays).
  function typed(before, now) {
    if (now.indexOf(" ") < 0) return now;
    var a = 0, max = Math.min(before.length, now.length);
    while (a < max && before[a] === now[a]) a++;
    var b = 0;
    while (b < max - a && before[before.length - 1 - b] === now[now.length - 1 - b]) b++;
    return now.slice(0, a) + now.slice(a, now.length - b).replace(/ /g, " ") + now.slice(now.length - b);
  }
  // Whether the open block holds unsaved words: posted to the page each time it flips.
  function checkDirty() {
    var e = editing;
    if (!e) return;
    var st = editState(e);
    var dirty = st.shape !== e.shape || st.after.length !== e.before.length || st.rest !== e.rest
      || st.splits.length > 0 || st.after.some(function (t, i) { return t !== e.before[i]; });
    if (dirty === e.dirty) return;
    e.dirty = dirty;
    post({ viewConcept: "edit-dirty", dirty: dirty });
  }
  // The open block saves AUTOSAVE_DELAY after the last change.
  var AUTOSAVE_DELAY = 800; // ms
  function autosave() {
    var e = editing;
    if (!e) return;
    clearTimeout(e.timer);
    e.timer = setTimeout(function () { if (editing === e && e.dirty) saveBlock(); }, AUTOSAVE_DELAY);
  }

  /* Saves the open block, one save at a time: a Promise of true once its words are in the
     file. A save of its words alone keeps it open, on the runs it saved. A save that
     changes the blocks (a line break, a deletion, changed tags) closes it, and the frame
     reloads on the new file: those wait for `close` (Esc, ⌘↵, the caret leaving the
     block), but a line break, which saves at once. `reopen` ({block, caret}) is the block
     the page opens in the reloaded frame. */
  function saveBlock(opts) {
    opts = opts || {};
    var e = editing;
    if (!e) return Promise.resolve(true);
    if (e.saving) return e.saving.then(function () { return editing === e ? saveBlock(opts) : true; });
    clearTimeout(e.timer);
    var msg, stays = false;
    if (emptied(e)) {
      if (!opts.close) return Promise.resolve(true);
      notice("deleting…");
      msg = { after: [], delete: true };
    } else {
      var st = editState(e);
      var same = !st.splits.length && st.after.every(function (t, i) { return t === e.before[i]; });
      if (st.shape !== e.shape || st.after.length !== e.before.length) {
        if (!opts.close) return Promise.resolve(true);
        // The tags changed (a paste over a styled word drops it): the whole content goes,
        // as the screen shows it, unless a nested block makes it more than this block.
        if (e.el.querySelector(BLOCK_SEL)) {
          e.refused = true;
          notice("Refused: this block holds a nested list, so only its words can change, not its tags. Undo it (⌘Z), or press Esc to drop your edit.");
          return Promise.resolve(false);
        }
        notice("saving…");
        msg = { content: contentParts(e.el) };
      } else if (st.rest !== e.rest) {
        e.refused = true;
        notice("Refused: the text after the nested list is not part of this block. Undo it (⌘Z), or press Esc to drop your edit.");
        return Promise.resolve(false);
      } else if (same) {
        if (opts.close) closeBlock(false);
        return Promise.resolve(true);
      } else if (st.splits.length && !opts.close) {
        return Promise.resolve(true);
      } else {
        stays = !opts.close;
        if (!stays) notice("saving…");
        msg = { after: st.after, splits: st.splits };
      }
    }
    msg.viewConcept = "edit-save";
    msg.block = e.n;
    msg.before = e.before;
    msg.close = !stays;
    if (opts.reopen) msg.reopen = opts.reopen;
    var sent = msg.after;
    e.saving = new Promise(function (resolve) {
      e.resolveSave = function (d) {
        e.saving = null;
        if (!d.ok) {
          e.refused = true;
          notice(String(d.error || "The save was refused."));
          resolve(false);
          return;
        }
        e.refused = false;
        if (!stays) { closeBlock(false); resolve(true); return; }
        // Open on the runs it saved, the next save stands on them.
        e.before = sent.slice();
        e.original = Array.prototype.map.call(e.el.childNodes, function (c) { return c.cloneNode(true); });
        if (!e.lockNote) notice("");
        checkDirty();
        if (e.dirty) autosave();
        resolve(true);
      };
    });
    post(msg);
    return e.saving;
  }

  function saved(d) {
    var e = editing;
    if (!e || !e.resolveSave) return;
    var done = e.resolveSave;
    e.resolveSave = null;
    done(d);
  }

  // The page asks the open block to close: saved first with `save`, else dropped. A save
  // refused keeps it open, and the page hears so (the edit kept).
  function closeAsked(d) {
    if (!editing) { post({ viewConcept: "edit-closed" }); return; }
    if (!d.save) { closeBlock(true); return; }
    saveBlock({ close: true }).then(function (ok) { if (!ok) post({ viewConcept: "edit-kept" }); });
  }

  var LOCK_NOTE = "A batch is processing: saving waits until the batch indicator reads « done ». Your words stay here.";
  function setEditLock(locked) {
    editLocked = locked;
    if (locked) hideMark();
    var e = editing;
    if (!e || e.saving) return;
    if (locked && !e.lockNote) notice(LOCK_NOTE);
    else if (!locked && e.lockNote) { notice(""); if (e.dirty) autosave(); }
  }

  // Enter in a paragraph or an item: a line break at the caret, in text that is the
  // block's own; anywhere else, a notice and nothing added. True when it broke the line.
  function breakLine() {
    var e = editing;
    if (!e || e.saving) return false;
    if (e.el.tagName !== "P" && e.el.tagName !== "LI") return false;
    var sel = getSelection();
    if (!sel || !sel.rangeCount) return false;
    if (!sel.isCollapsed) document.execCommand("delete");
    var node = sel.focusNode, off = sel.focusOffset;
    if (node === e.el) {
      var prev = e.el.childNodes[off - 1], next = e.el.childNodes[off];
      if (prev && prev.nodeType === 3) { node = prev; off = prev.data.length; }
      else if (next && next.nodeType === 3) { node = next; off = 0; }
    }
    if (!node || node.nodeType !== 3 || node.parentNode !== e.el || runNodes(e.el).indexOf(node) < 0) {
      notice("A new paragraph starts only in plain text: move the caret out of the link or styled words around it.");
      return false;
    }
    var rest = node.splitText(off), br = document.createElement("br");
    br.setAttribute("data-vc-split", "");
    e.el.insertBefore(br, rest);
    sel.collapse(rest, 0);
    if (!e.lockNote) notice("");
    checkDirty();
    return true;
  }

  // The blocks of the frame in document order, and the one `step` away from the open one.
  function blockBeside(step) {
    var all = Array.prototype.slice.call(document.querySelectorAll("[data-block]"));
    var i = editing ? all.indexOf(editing.el) : -1;
    return i < 0 ? null : all[i + step] || null;
  }
  /* The caret leaves the open block for `target`, placed by `caret`: the open block saves
     first. A save that closes it (a line break, a deletion, changed tags) reloads the
     frame, and the page opens the block the caret went to in it (`reopen`). */
  function moveTo(target, caret, step) {
    var e = editing;
    if (!e || !target) return;
    var st = emptied(e) ? null : editState(e);
    var changesBlocks = !st || st.splits.length || st.shape !== e.shape || st.after.length !== e.before.length;
    if (changesBlocks && e.dirty) {
      // The blocks after it move by the blocks it becomes, less itself.
      var parts = !st ? 0 : st.shape !== e.shape || st.after.length !== e.before.length ? contentParts(e.el).length : st.splits.length + 1;
      var to = Number(target.getAttribute("data-block"));
      var n = step < 0 ? to : to + parts - 1;
      saveBlock({ close: true, reopen: { block: n, caret: caret } });
      return;
    }
    saveBlock().then(function (ok) {
      if (!ok || editing !== e) return;
      closeBlock(false, true);
      openBlock(target, caret);
    });
  }

  // The open block takes no line but breakLine's, a pasted line break is a space, nothing is dropped in.
  function inEditing(target) { return !!editing && !!target && editing.el.contains(target); }
  document.addEventListener("beforeinput", function (e) {
    if (inEditing(e.target) && (e.inputType === "insertParagraph" || e.inputType === "insertLineBreak")) e.preventDefault();
  });
  document.addEventListener("paste", function (e) {
    if (!inEditing(e.target) || !e.clipboardData) return;
    e.preventDefault();
    document.execCommand("insertText", false, e.clipboardData.getData("text/plain").replace(/\s*[\r\n]+\s*/g, " "));
  });
  document.addEventListener("drop", function (e) { if (inEditing(e.target)) e.preventDefault(); });
  document.addEventListener("input", function (e) {
    if (!inEditing(e.target)) return;
    checkDirty();
    autosave();
  });

  /* A click opens the block under it, with the caret where you clicked: a press and
     release within a few pixels that selects nothing, outside a link and a side thread's
     passage (which opens the thread). A click in the frame outside any block closes the
     open one, saving it. */
  var pressAt = null;
  addEventListener("mousedown", function (e) { pressAt = { x: e.clientX, y: e.clientY }; }, true);
  function clickOpens(e, s) {
    if (touch || s || e.button !== 0 || !pressAt || Math.hypot(e.clientX - pressAt.x, e.clientY - pressAt.y) > 4) return false;
    if (inEditing(e.target) || (ui && e.target === ui.host)) return true;
    if (hit(threadRanges, e.clientX, e.clientY)) return false;
    var link = e.target && e.target.closest ? e.target.closest("a, button, input, textarea, select, summary, label") : null;
    var block = !link && e.target && e.target.closest ? e.target.closest("[data-block]") : null;
    if (!block || editLocked) {
      if (editing && !link) saveBlock({ close: true });
      return false;
    }
    var caret = { x: e.clientX, y: e.clientY };
    if (editing) {
      var all = Array.prototype.slice.call(document.querySelectorAll("[data-block]"));
      moveTo(block, caret, all.indexOf(block) < all.indexOf(editing.el) ? -1 : 1);
    } else openBlock(block, caret);
    return true;
  }

  /* ---- Escape ----
     A click in the frame gives it the focus, so the page never sees the key: the frame
     passes Escape on, and the page closes its pin window as on its own Escape. In an
     open block, Escape and ⌘↵ save it and close it (Escape drops your words when their
     save was refused), Enter breaks the line (breakLine) and saves at once, and the
     arrows at the block's edge move the caret to the block before or after it. */
  addEventListener("keydown", function (e) {
    var ed = editing;
    if (ed) {
      if (e.key === "Escape") {
        e.preventDefault();
        if (ed.refused) closeBlock(true);
        else saveBlock({ close: true });
        return;
      }
      if (e.key === "Enter") {
        e.preventDefault();
        if (e.metaKey || e.ctrlKey) saveBlock({ close: true });
        else if (!e.shiftKey && !e.isComposing && breakLine()) {
          // A new paragraph with words after the caret is its own block at once.
          var st = editState(ed);
          if (st.splits.length) saveBlock({ close: true, reopen: { block: ed.n + st.splits.length, caret: "start" } });
        }
        return;
      }
      if (e.shiftKey || e.metaKey || e.ctrlKey || e.altKey || ed.saving) return;
      var up = e.key === "ArrowUp" || e.key === "ArrowLeft";
      var edge = e.key === "ArrowUp" ? onEdgeLine(ed.el, true) : e.key === "ArrowDown" ? onEdgeLine(ed.el, false)
        : e.key === "ArrowLeft" ? atEdge(ed.el, false) : e.key === "ArrowRight" ? atEdge(ed.el, true) : false;
      if (!edge) return;
      var target = blockBeside(up ? -1 : 1);
      if (!target) return;
      e.preventDefault();
      var c = caretRect(), x = c ? c.left : 0;
      var caret = e.key === "ArrowUp" ? { x: x, edge: "bottom" } : e.key === "ArrowDown" ? { x: x, edge: "top" }
        : up ? "end" : "start";
      moveTo(target, caret, up ? -1 : 1);
      return;
    }
    if (e.key === "Escape") post({ viewConcept: "escape" });
  });

  /* ---- the term hover ---- */
  var hovered = null;
  // `always`: post even when the term is unchanged (a tap, since the page may have
  // hidden the tip since the last one).
  function hover(t, rect, always) {
    if (t === hovered && !always) return;
    hovered = t;
    post(t ? { viewConcept: "term-hover", key: t.key, rect: rectOf(rect) } : { viewConcept: "term-hover", key: null });
  }
  addEventListener("mousemove", function (e) {
    if (touch) return;
    pointer = { x: e.clientX, y: e.clientY };
    paintChanges(e.target);
    // A term under the pointer wins over the rewrite around it.
    var h = hit(termRanges, e.clientX, e.clientY) || rewriteAt(e.clientX, e.clientY);
    hover(h && h[0], h && h[1]);
    // The passage of a thread is clickable: say so with the cursor.
    root.style.cursor = hit(threadRanges, e.clientX, e.clientY) ? "pointer" : "";
  });
  document.addEventListener("mouseleave", function () { if (!touch) { hover(null); pointer = null; paintChanges(null); } });
  // Under touch controls a tap does what a resting pointer does: on a term, its tip; on a
  // changed block, its new words, until a tap elsewhere; on a side thread's passage (off
  // its terms), the thread.
  addEventListener("click", function (e) {
    if (!touch || inEditing(e.target)) return;
    var sel = getSelection();
    if (sel && !sel.isCollapsed) return;
    post({ viewConcept: "tap" });
    var block = blockAt(e.target);
    if (block) showMark(block);
    else if (!(ui && e.target === ui.host)) hideMark();
    pointer = { x: e.clientX, y: e.clientY };
    paintChanges(e.target);
    var h = hit(termRanges, e.clientX, e.clientY), rw = !h && rewriteAt(e.clientX, e.clientY);
    hover((h || rw) && (h || rw)[0], (h || rw) && (h || rw)[1], true);
    if (!h) clickAt(e.target, e.clientX, e.clientY);
  });
  addEventListener("scroll", function () { hover(null); });

  addEventListener("message", function (e) {
    var d = e.data;
    if (e.source !== parent || !d) return;
    if (d.viewConcept === "theme" && d.theme) root.setAttribute("data-theme", d.theme);
    else if (d.viewConcept === "anchors" && Array.isArray(d.anchors)) { anchors = d.anchors; highlight(true); }
    else if (d.viewConcept === "changes" && Array.isArray(d.changes)) {
      changes = d.changes;
      rewrites = Array.isArray(d.rewrites) ? d.rewrites : [];
      highlight();
    }
    else if (d.viewConcept === "terms" && Array.isArray(d.terms)) { terms = d.terms; hover(null); highlight(); }
    else if (d.viewConcept === "reveal") reveal(d.quote, d.prefix);
    else if (d.viewConcept === "pins" && Array.isArray(d.pins)) { pins = d.pins; markPins(); }
    else if (d.viewConcept === "reveal-element") revealElement(d.element);
    else if (d.viewConcept === "tap-elsewhere" && touch) { pointer = null; paintChanges(null); }
    else if (d.viewConcept === "channel-answer") answered(d);
    else if (d.viewConcept === "edit-lock") setEditLock(d.locked !== false);
    else if (d.viewConcept === "edit-close") closeAsked(d);
    else if (d.viewConcept === "edit-open-at") {
      var at = document.querySelector('[data-block="' + Number(d.block) + '"]');
      if (at) openBlock(at, d.caret);
    }
    else if (d.viewConcept === "edit-saved") saved(d);
  });
})();
