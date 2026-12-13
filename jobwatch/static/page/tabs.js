"use strict";
// The page's script, in parts index.html loads in order into one shared scope (docs/guide/development.md). This
// part: switching tabs, and the filters.

// -- tabs

// On a wide screen, a sticky sidebar (stats, search, facets) beside the list; on a narrow one, stacked.
function layout(side, content) {
  return h("div", { class: "layout" }, h("aside", {}, side), h("section", { class: "content" }, content));
}
function panel(title, ...kids) { return h("div", { class: "panel" }, title ? h("h4", {}, title) : null, kids); }
// A row of choices that never spills out of its box, at any width: the buttons share a row equally; if a label doesn't
// fit, the font steps down a size, then the buttons wrap onto more rows, as even as they can be (3 + 2, not 4 + 1);
// only a label wider than the whole control is cut short with an ellipsis (its full text in the tooltip).
function segmented(options, value, onpick) {
  const el = h("div", { class: "seg-ctl" });
  let btns = [], rows = 0, seen = "", watched = null;
  const place = n => {
    const focused = btns.indexOf(document.activeElement);
    const per = Math.floor(btns.length / n), extra = btns.length % n;
    let at = 0;
    fill(el, Array.from({ length: n }, (_, i) => h("div", { class: "seg-row" }, btns.slice(at, at += per + (i < extra ? 1 : 0)))));
    if (focused >= 0) btns[focused].focus({ preventScroll: true });
    rows = n;
  };
  const clipped = () => btns.some(b => b.scrollWidth > b.clientWidth);
  const size = () => `${el.parentElement ? el.parentElement.clientWidth : 0}/${el.clientWidth}`;
  const fit = () => {
    if (!el.clientWidth) return;  // not showing yet: fitted when it does
    search: for (let n = 1; n <= btns.length; n++) for (const tight of [false, true]) {
      el.classList.toggle("tight", tight);
      if (n !== rows) place(n);
      if (!clipped()) break search;
    }
    for (const b of btns) b.title = b.scrollWidth > b.clientWidth ? b.textContent : "";
    seen = size();
  };
  const watcher = new ResizeObserver(() => {
    if (el.parentElement && el.parentElement !== watched) { watched = el.parentElement; watcher.observe(watched); }
    if (size() !== seen) fit();
  });
  watcher.observe(el);
  const draw = v => {
    btns = options.map(([k, label]) =>
      h("button", { class: k === v ? "on" : null, onclick: () => { draw(k); onpick(k); } }, label));
    rows = 0;
    place(1);
    fit();
  };
  draw(value);
  el.set = draw;  // shows another choice as picked, without calling onpick (a choice taken back)
  return el;
}
// `toggle`, when given ({hidden: name -> count, onhide, onshow}): a checkbox on each row, ticked while its jobs
// show. Unticking hides that name (a company from Today's view); the hidden ones stay listed at the end, unticked
// with the jobs they'd show, so ticking one again is a click away.
// With `toggle.onhideall` and `toggle.onshowall` (each given the names), a search box narrows the list and All / None
// tick or untick every name it shows at once.
function facetList(counts, active, onpick, most = 12, toggle = null) {
  const list = h("div", {});
  let open = false, q = "";
  const matches = name => !q || name.toLowerCase().includes(q);
  const bulk = toggle && toggle.onhideall ? (() => {
    const search = h("input", { type: "search", class: "facet-search", placeholder: "Filter companies", "aria-label": "Filter companies" });
    search.oninput = () => { q = search.value.trim().toLowerCase(); draw(); };
    const names = on => Object.keys(on ? counts : toggle.hidden()).filter(matches);
    const btn = (label, title, on) => h("button", { class: "btn ghost", title, onclick: () => {
      const pick = names(on);
      if (pick.length) (on ? toggle.onhideall : toggle.onshowall)(pick);
    } }, label);
    return h("div", { class: "facet-tools" }, search,
      btn("All", "Tick every company listed (the filter's matches when you've typed one)", false),
      btn("None", "Hide every company listed from this view (the filter's matches when you've typed one), like " +
        "unticking each, until you tick them again. They're still checked and scored", true));
  })() : null;
  const el = h("div", {}, bulk, list);
  const fill_ = (...kids) => fill(list, ...kids);
  const box = (name, on) => {
    const c = h("input", { type: "checkbox", title: on ? `Untick to hide ${name}'s jobs from this view` : `Tick to show ${name}'s jobs again`,
      "aria-label": `Show ${name}'s jobs` });
    c.checked = on;
    c.onchange = () => (on ? toggle.onhide : toggle.onshow)(name);
    return c;
  };
  const draw = () => {
    const rows = Object.entries(counts).filter(([name]) => matches(name)).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
    const off = toggle ? Object.entries(toggle.hidden()).filter(([name]) => matches(name)).sort((a, b) => a[0].localeCompare(b[0])) : [];
    fill_((open || q ? rows : rows.slice(0, most)).map(([name, n]) => !toggle
      ? h("button", { class: "facet" + (name === active() ? " on" : ""), onclick: () => { onpick(name === active() ? "" : name); draw(); } },
        h("span", {}, name), h("span", { class: "c" }, n))
      : h("div", { class: "facet row" + (name === active() ? " on" : "") }, box(name, true),
        h("button", { class: "fname", title: `Only ${name}'s jobs`, onclick: () => { onpick(name === active() ? "" : name); draw(); } }, name),
        h("span", { class: "c" }, n))),
      rows.length > most && !q ? h("button", { class: "facet more", onclick: () => { open = !open; draw(); } },
        open ? "Show fewer" : `Show all ${rows.length}`) : null,
      q && !rows.length && !off.length ? h("div", { class: "small muted", style: "padding:4px 8px" }, "No company matches") : null,
      off.length ? h("div", { class: "facet-sep" }, `Hidden · ${off.length}`) : null,
      off.map(([name, n]) => h("label", { class: "facet row off", title: `Tick to show ${name}'s jobs again` }, box(name, false),
        h("span", { class: "fname" }, name), h("span", { class: "c" }, n || ""))));
  };
  draw();
  el.redraw = draw;
  return el;
}

// Fit scores are worked out in the background after each check for new jobs: say how far along, and offer to
// show the new ones (redrawing on its own would move cards while you read).
let scoringTimer = null;
function watchScoring(first, el, told) {  // told(status): each time it is read
  clearTimeout(scoringTimer);
  const seen = first.done;
  const draw = s => {
    told?.(s);
    const fresh = s.done - seen;
    const show = fresh > 0 ? h("button", { class: "btn ghost", onclick: () => renderToday() },
      `Show ${fresh} new score${fresh === 1 ? "" : "s"}`) : null;
    el.classList.toggle("spin", s.running && !s.hint);
    if (s.hint) fill(el, h("span", {}, s.hint));  // no scoring add-on: why every score is blank, and the fix
    else if (s.running) fill(el, icon("refresh", 14), `Scoring fit in the background: ${s.left} to go`,
      s.current ? h("span", { class: "hint", title: s.current }, ` · now ${s.current}`) : null, show);
    else if (s.error) fill(el, h("span", { title: s.error }, "Background scoring stopped: " + s.error), show);
    else fill(el, show);
  };
  const poll = async () => {
    if (!el.isConnected) return;
    try { const s = await api("/api/scoring"); draw(s); if (s.running) scoringTimer = setTimeout(poll, 15000); }
    catch { /* the page may be restarting: the next render tries again */ }
  };
  draw(first);
  if (first.running) scoringTimer = setTimeout(poll, 15000);
}

// The resume against the scores (scorestate.py). A new resume leaves every score as it is, flagged stale, and nothing is
// scored again: what the change means for them is decided here. Mark stale puts the scores picked in line to be scored
// again (the background scorer, the Score button, `jobwatch score --rescore`); Keep scores makes the current resume
// their baseline, scoring nothing.
function scoresLine(s) {
  if (!s.scored) return "No job has a fit score yet.";
  return (s.older ? `${s.older} of ${s.scored} fit scores were made under an older resume` : `All ${s.scored} fit scores match the resume`) +
    (s.marked ? `; ${s.marked} marked stale, waiting to be scored again` : "") + ".";
}
async function openScoreDecision(done = () => {}) {
  const shade = h("div", { class: "overlay rescore-shade", style: "display:flex" });
  const box = h("div", { class: "dialog rescore-dialog", role: "dialog", "aria-modal": "true",
    "aria-label": "Scores and your resume" }, h("p", { class: "muted" }, busyNote("Loading…")));
  const close = () => { shade.remove(); document.removeEventListener("keydown", esc); };
  const esc = e => { if (e.key === "Escape") { e.stopPropagation(); close(); } };
  shade.onclick = e => { if (e.target === shade) close(); };
  document.addEventListener("keydown", esc);
  shade.append(box);
  document.body.append(shade);
  let s;
  try { s = await api("/api/scores"); }
  catch (e) { fill(box, h("p", { class: "small error" }, e.message)); return; }
  const cut = s.min_fit || 60;
  const scopes = [["all", `Every score (${s.scored})`], ["min", `Scoring ${cut}+`], ["queued", "Queued jobs"],
    ["both", `Scoring ${cut}+, and queued jobs`]];
  const which = h("select", { "aria-label": "Which scores" }, scopes.map(([v, t]) => h("option", { value: v }, t)));
  which.value = "both";
  const reason = h("input", { type: "text", maxlength: 200, placeholder: "What changed? (kept in the log)", "aria-label": "Reason" });
  const msg = h("span", { class: "small muted", role: "status" });
  const decide = async (path, body, said) => {
    for (const b of box.querySelectorAll("button")) b.disabled = true;
    msg.className = "small muted"; fill(msg, busyNote("Saving…"));
    try {
      const r = await api(path, { reason: reason.value, ...body });
      close(); toast(said(r.count)); done(r);
    } catch (e) {
      for (const b of box.querySelectorAll("button")) b.disabled = false;
      msg.className = "small error"; msg.textContent = e.message;
    }
  };
  const mark = () => decide("/api/scores/stale", { min_score: ["min", "both"].includes(which.value) ? cut : null,
    queued: ["queued", "both"].includes(which.value) },
    n => `${n} score${n === 1 ? "" : "s"} marked stale: ${n === 1 ? "it is" : "they are"} scored again`);
  const keep = () => decide("/api/scores/keep", {}, n => `${n} score${n === 1 ? "" : "s"} kept as made: nothing was scored`);
  const take = () => decide("/api/scores/unmark", {}, n => `${n} mark${n === 1 ? "" : "s"} taken back: those scores stand`);
  fill(box,
    h("div", { class: "row", style: "align-items:center" }, h("h2", { style: "flex:1;margin:0" }, "Scores and your resume"),
      closeButton(close, true)),
    h("p", { class: "small", "data-scores-line": "1" }, scoresLine(s)),
    h("p", { class: "small muted" }, "A new resume doesn't change a score or ask for a new one: each job keeps the score it has, marked " +
      "stale. You decide what the change means. Keep scores when it was small; Mark stale to have them scored again (that costs " +
      "scoring, so pick the scores that matter)."),
    s.by_resume && s.by_resume.length ? h("ul", { class: "small muted scores-by" }, s.by_resume.map(r =>
      h("li", {}, `${r.jobs} made under ${r.resume} (newest ${r.last})`))) : null,
    h("div", { class: "scores-decide" },
      reason,
      h("div", { class: "row", style: "align-items:center;gap:8px;flex-wrap:wrap" },
        h("button", { class: "btn", type: "button", "data-keep": "1", disabled: !s.older,
          title: "The scores stand as made: the current resume is their baseline", onclick: keep }, "Keep scores"),
        h("span", { class: "muted small" }, "or"),
        which,
        h("button", { class: "btn primary", type: "button", "data-mark": "1", disabled: !s.scored,
          title: "Put these scores in line to be scored again", onclick: mark }, icon("refresh", 13), "Mark stale"),
        s.marked ? h("button", { class: "btn ghost", type: "button", onclick: take,
          title: "Leave the marked scores as they are" }, `Take back ${s.marked} mark${s.marked === 1 ? "" : "s"}`) : null),
      msg),
    s.decisions && s.decisions.length ? h("div", { class: "small muted scores-log" }, h("b", {}, "Decisions"),
      s.decisions.map(d => h("div", {}, `${d.at.slice(0, 10)}: ${d.action === "stale" ? "marked stale" : d.action === "keep" ? "kept" : "took back marks"}, ` +
        `${d.jobs} (${d.scope})${d.reason ? ` · ${d.reason}` : ""}`))) : null);
}
// Today's line: some scores predate the resume (or are marked and waiting), with the way to decide.
function watchScoreState(el) {
  api("/api/scores").then(s => {
    if (!el.isConnected || !(s.older || s.marked)) return;
    fill(el, h("span", { class: "stale-note", title: scoresLine(s) },
      s.older ? `${s.older} score${s.older === 1 ? " predates" : "s predate"} your resume` : `${s.marked} marked stale`,
      s.older && s.marked ? ` · ${s.marked} marked` : ""),
      h("button", { class: "btn ghost", type: "button", onclick: () => openScoreDecision(() => renderToday()) }, "Decide…"));
  }, () => { /* the page may be restarting */ });
}
function scoresCard() {
  const body = h("div", {}, h("p", { class: "small muted lead" }, busyNote("Loading…")));
  const el = setCard("stale", "Scores and your resume", "decide what a resume change means for them", body);
  const draw = () => api("/api/scores").then(s => fill(body,
    h("p", { class: "small", "data-scores-line": "1" }, scoresLine(s)),
    h("p", { class: "small muted" }, "A rebuilt resume asks for no new scores. Keep them as they are, or mark stale the ones worth scoring again."),
    h("button", { class: "btn", type: "button", onclick: () => openScoreDecision(draw) }, "Decide…")),
    e => fill(body, h("p", { class: "small error" }, e.message)));
  draw();
  return el;
}

// What the fit scorer reads about you (scoring.context, scorecontext.py): the resume alone (the default), and your
// profile's confirmed facts, and a sanitized digest of your stories. Switching to more opens the preview of exactly
// what would be sent, and only its Send this click saves the setting; back to the resume alone saves at once. A
// switch never makes a score stale: scores stand as made, each saying what it read, and new ones use the new setting.
const CONTEXT_MODES = [["resume", "Resume only"], ["resume_facts", "+ Profile facts"], ["resume_facts_stories", "+ Facts and story digest"]];
function contextField(s) {
  const scoring = s.scoring || (s.scoring = {});
  const msg = h("span", { class: "small muted", role: "status", "data-context-msg": "1" });
  const save = async mode => {
    fill(msg, busyNote("Saving…")); msg.className = "small muted";
    const next = { ...scoring, context: mode === "resume" ? null : mode };
    await api("/api/settings", { scoring: next });
    if (mode === "resume") delete scoring.context; else scoring.context = mode;  // the page's Save keeps it
    msg.textContent = "Saved. Scores you have stand as made; new scores read this."; msg.className = "small muted";
  };
  const seg = segmented(CONTEXT_MODES, scoring.context || "resume", async mode => {
    const was = scoring.context || "resume";
    if (mode === was) return;
    try {
      if (mode === "resume" || await openContextPreview(mode, true)) await save(mode);
      else seg.set(was);
    } catch (e) { seg.set(was); msg.textContent = e.message; msg.className = "small error"; }
  });
  const look = h("button", { class: "btn", type: "button", "data-context-preview": "1",
    onclick: () => openContextPreview(scoring.context || "resume", false, look) }, icon("eye", 13), "What the scorer sees");
  return field("What the scorer reads about you", h("div", { class: "stack context-pick" }, seg,
    h("div", { class: "row", style: "align-items:center;gap:10px;flex-wrap:wrap" }, look, msg)),
    "Fit scores judge a posting against what the scorer is sent. Resume only is the default. Profile facts adds the " +
    "confirmed lines from your profile (profile.yaml) that your guardrails allow; the story digest adds each story's " +
    "title, tags and one outcome line, cleaned of names, internal names and figures not on your resume. Full stories " +
    "never leave your computer. Switching shows exactly what would be sent first.", "span3");
}
// The preview: the resume text and what is added to it, as sent, with its size; what was left out and why (never
// sent) below. `confirm`: it asks to send this, and resolves true only on that click (Esc, Cancel or the backdrop:
// false). Focus goes back to `from` when it closes.
function openContextPreview(mode, confirm = false, from = document.activeElement) {
  return new Promise(resolve => {
    const shade = h("div", { class: "overlay story-shade", style: "display:flex", onclick: e => { if (e.target === shade) done(false); } });
    const box = h("div", { class: "dialog story-dialog context-dialog", role: "dialog", "aria-modal": "true",
      "aria-label": "What the scorer sees", tabindex: "-1" });
    let finished = false;
    const done = ok => {
      if (finished) return;
      finished = true; shade.remove(); document.removeEventListener("keydown", keys, true);
      if (from && from.focus) from.focus({ preventScroll: true });
      resolve(ok);
    };
    const keys = e => { if (e.key === "Escape") { e.stopImmediatePropagation(); done(false); } else if (e.key === "Tab") trapTab(box, e); };
    document.addEventListener("keydown", keys, true);
    const title = h("h2", {}, confirm ? "Send this to the fit scorer?" : "What the fit scorer sees");
    const body = h("div", { class: "sd-body" }, h("p", { class: "muted" }, busyNote("Reading your resume, profile and stories…")));
    box.append(h("div", { class: "sd-head" }, icon("eye", 18), title, closeButton(() => done(false))), body);
    shade.append(box);
    document.body.append(shade);
    box.focus();
    api(`/api/scoring-context?mode=${encodeURIComponent(mode)}`).then(d => {
      const payload = d.resume + (d.sent ? "\n\n" + d.sent : "");
      const tile = (num, lbl, cls = "") => h("div", { class: "tile " + cls }, h("b", {}, num), h("span", { class: "small muted" }, lbl));
      const copy = h("button", { class: "btn", type: "button", "data-context-copy": "1", onclick: async () => {
        try { await navigator.clipboard.writeText(payload); toast("Copied what the scorer is sent"); } catch { /* the text is on the page to select */ }
      } }, icon("copy", 13), "Copy");
      const pane = (head, text, cls) => h("section", { class: "ctx-pane " + cls },
        h("h3", {}, head), h("pre", { class: "ctx-text", tabindex: "0" }, text));
      const actions = confirm
        ? h("div", { class: "row ctx-actions" },
            h("button", { class: "btn primary", type: "button", "data-context-confirm": "1", onclick: () => done(true) },
              icon("check", 13), "Send this"),
            h("button", { class: "btn ghost", type: "button", onclick: () => done(false) }, "Cancel"), copy)
        : h("div", { class: "row ctx-actions" }, copy);
      fill(body,
        h("div", { class: "tiles ctx-tiles" },
          tile(`~${d.tokens.toLocaleString()}`, "tokens in all"),
          tile(`~${d.resume_tokens.toLocaleString()}`, "the resume"),
          d.mode !== "resume" ? tile(`~${d.sent_tokens.toLocaleString()}`, "added to it", "with") : null,
          d.mode !== "resume" ? tile(`${d.facts.length} · ${d.stories.length}`, "facts · story lines", "with") : null),
        h("p", { class: "ctx-mode" }, h("b", {}, d.label), d.id ? h("span", { class: "muted small" }, ` · context ${d.id}`) : null),
        d.local_only ? h("p", { class: "ctx-local", "data-context-local": "1" }, icon("lock", 14), d.local_only) : null,
        d.mode === "resume" ? h("p", { class: "small muted" }, "Only your resume is sent: no profile facts, no stories.") : null,
        d.notes.length ? h("ul", { class: "small error ctx-notes" }, d.notes.map(n => h("li", {}, n))) : null,
        confirm ? h("p", { class: "small muted" }, "Scores you have stand as made, each saying what it read; new scores " +
          "read this. Nothing is sent until a job is scored.") : null,
        actions,
        h("div", { class: "ctx-cols" + (d.mode === "resume" ? " one" : "") },
          pane("The resume, as read", d.resume || "(no resume text)", "resume"),
          d.mode !== "resume" ? pane("Added to the resume", d.sent || "(nothing passed the checks)", "added") : null),
        d.left.length ? h("details", { class: "ctx-left" }, h("summary", {}, `Left out, and why (${d.left.length}): shown here only, never sent`),
          h("ul", { class: "small muted" }, d.left.map(x => h("li", {}, x)))) : null);
      if (confirm) box.querySelector("[data-context-confirm]")?.focus();
    }, e => fill(body, h("p", { class: "error" }, e.message),
      h("div", { class: "row ctx-actions" }, h("button", { class: "btn ghost", type: "button", onclick: () => done(false) }, "Close"))));
  });
}

// The daily backup runs where nobody's looking and a failure only reaches its log, so Today says when it has stopped.
function backupLate(b) {
  return !b ? null : b.last ? `Last backup ${b.last}` : "No backup found";
}

// How many new jobs came in since the page drew `first` (a status of the checks): a check's, or those of newly added
// boards read by themselves (`added`), which is no check.
const newSince = (first, c) => c.at !== first.at ? c.new || 0
  : c.added && c.added.at !== first.added?.at ? c.added.new : 0;

// When the boards were last checked. The page checks them by itself every few hours (fetch_every in the
// watchlist) and the button checks now; a check that finishes while you read offers to show what it found.
let checkedTimer = null;
function watchChecked(first, el, told) {  // told(status): each time it is read
  clearTimeout(checkedTimer);
  const hours = n => n === 24 ? "day" : n % 24 === 0 ? `${n / 24} days` : n === 1 ? "hour" : `${+n.toFixed(1)} hours`;
  const draw = c => {
    told?.(c);
    const failed = Object.keys(c.errors || {}), warned = Object.keys(c.warnings || {});
    const found = c.running ? 0 : newSince(first, c);
    const fresh = found ? h("button", { class: "btn ghost", onclick: () => renderToday() },
      `Show ${found} new job${found === 1 ? "" : "s"}`) : null;
    el.classList.toggle("spin", c.running);
    radarChecking("background", c.running, RADAR_STALE_MS);
    fill(el, c.running ? icon("refresh", 14) : null,
      c.at ? `Boards checked ${ago(c.at)}` : "Boards not checked yet", c.running ? " · checking now…" : null,
      c.every_hours ? h("span", { class: "hint" }, ` · every ${hours(c.every_hours)}`) : null,
      c.times && c.times.length ? h("span", { class: "hint", title: c.next ? `Next check ${clock(c.next)}` : null },
        ` · at ${listed(c.times.map(t => clock("2000-01-01T" + t)))}`) : null,
      failed.length ? h("span", { class: "hint", title: failed.map(b => `${b}: ${c.errors[b]}`).join("\n") },
        ` · ${failed.length} failed`) : null,
      warned.length ? h("span", { class: "hint", title: warned.map(b => `${b}: ${c.warnings[b]}`).join("\n") },
        ` · ${warned.length} to look at`) : null,
      c.error ? h("span", { class: "hint", title: c.error }, " · the last scheduled check failed") : null,
      c.backup ? h("span", { style: "color:var(--bad);font-weight:600", title: `Folder: ${c.backup.dest}\nLog: ${c.backup.log}` },
        ` · ${backupLate(c.backup)}`) : null, fresh);
  };
  const poll = async () => {
    if (!el.isConnected) return;
    try { const c = await api("/api/checked"); draw(c); checkedTimer = setTimeout(poll, c.running ? 5000 : 60000); }
    catch { /* the page may be restarting: the next render tries again */ }
  };
  draw(first);
  checkedTimer = setTimeout(poll, first.running ? 5000 : 60000);
}

// -- filters: the watchlist's filters, edited from Settings or in place from Today's filter bar. Both save the
// whole `filters` setting through /api/settings, so the watchlist file stays the one place they live.

