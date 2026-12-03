# static

The browser side of the page, the local web page that renders a session's files and sends your comments back to the agent: plain HTML, CSS and JavaScript, served by `server.py` with no build step.

## Files

```
session.html      # the session page: tabs, batch box, side threads
home.html         # the list of sessions
app.js            # the session page's script: rendering, comments, batches, the scoping tab, the Doc tab
app.css           # the session page's rules, semantic colour tokens only
sidebar.js        # the sessions sidebar, grouped by project, on both pages
metrics.js        # the Metrics tab of a feature
dictation.js      # the microphone button of a text box, on both pages: records and inserts the transcribed text
frame.js          # the script written into every section frame (see below)
frame.css         # the base style and component kit of a section frame
published.html    # template of a published page
published.css     # the published page's reading rules
reader.js         # the published page's script; mirrors app.js's term, maths, Mermaid and tooltip code and its answers to a section frame's requests
vault-section.js  # Obsidian Dataview view that draws an HTML section of an exported note
sw.js             # service worker of the home-screen app: shows the server's notices
theme.js          # picks the saved theme before the stylesheets apply
themes.css        # the 22 Omarchy palettes, copied from the omarchy-terminal-skin skill
terminal.css      # the skin's semantic tokens, copied from the same skill
icon*.png, icon.svg  # home-screen app icons
```

## Section frames

A **section frame** is the sandboxed `<iframe>` an HTML section runs in, with an origin of its own; the frame and the page talk by `postMessage` only. Its head, the messages and the tabs of its kit are in [`docs/html-sections.md`](../../../docs/html-sections.md). The section's script also asks the server, through the page, for its entry of the parameters file and for a small agent's answers: the channel, which `frame.js` gives the script as `viewConcept` ([`../README.md`](../README.md#the-channel)).
