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

// Where a remote job must be open (filters.remote_country): the US, anywhere, or a country /api/settings lists
// (homecountry.py). A value written another way in the file ("DE", "USA") is kept as it is, so a save never changes it.
const US_NAMES = new Set(["", "us", "usa", "u.s.", "u.s.a.", "united states", "united states of america"]);
// others: only the other countries (the first run's "Another country" has chips for the US and anywhere).
function countrySelect(value, others = false) {
  const v = String(value || "US").trim(), low = v.toLowerCase(), names = (settings && settings.countries) || [];
  const sel = h("select", { "aria-label": "Where remote jobs must be open" },
    others ? null : [h("option", { value: "US" }, "Remote jobs open in the US"), h("option", { value: "any" }, "Remote jobs anywhere")],
    names.map(n => h("option", { value: n }, `Remote jobs open in ${n}`)));
  if (others && (low === "any" || US_NAMES.has(low))) return sel;
  const own = low === "any" ? "any" : US_NAMES.has(low) ? "US" : names.find(n => n.toLowerCase() === low) || v;
  if (![...sel.options].some(o => o.value === own)) sel.append(h("option", { value: own }, `Remote jobs open in ${own}`));
  sel.value = own;
  return sel;
}
// The currency the pay filter is in, said only when it isn't the dollar: " (in EUR)".
const payIn = () => settings && settings.pay_currency && settings.pay_currency !== "USD" ? ` (in ${settings.pay_currency})` : "";

// The inputs for each filter, filled from the saved ones.
function filterInputs(f) {
  const area = (v, placeholder) => { const t = h("textarea", { placeholder }); t.value = lines(v); return t; };
  // the title and text filters as words (ruleList), read from the patterns settings.rules has for them
  const rules = settings.rules || {}, list = kind => ruleList(kind, f[kind] || [], rules[kind], { labels: f.labels || {} });
  const inp = {
    titles: list("titles"), exclude: list("exclude_titles"), excludeText: list("exclude_text"),
    labels0: f.labels || {},
    excludeCompanies: area(f.exclude_companies, "Initech\nGlobex"),
    locations: area(f.locations, "remote\nNew York"),
    nearOffices: area(f.nearby_offices, "Initech\nGlobex"),
    country: countrySelect(f.remote_country),
    home: h("input", { type: "text", placeholder: "e.g. NC", maxlength: 30 }),
    minPay: h("input", { type: "number", min: 0, step: 5000, placeholder: "e.g. 150000" }),
    requirePay: h("input", { type: "checkbox" }),
    maxAge: h("input", { type: "number", min: 1, placeholder: "e.g. 30" }),
    minFit: h("input", { type: "range", min: 0, max: 100, step: 5, "aria-label": "Minimum fit score" }),
    fitOut: h("output", {}),
  };
  const showFit = () => { inp.fitOut.textContent = Number(inp.minFit.value) ? `≥ ${inp.minFit.value}` : "off"; };
  inp.minFit.addEventListener("input", showFit);
  inp.home.value = f.home_state || "";
  inp.minPay.value = f.min_salary ?? "";
  inp.requirePay.checked = !!f.require_salary;
  inp.maxAge.value = f.max_age_days ?? "";
  inp.minFit.value = f.min_fit || 0;
  showFit();
  inp.tryBox = ruleTry(() => ({ titles: inp.titles.values(), exclude_titles: inp.exclude.values(),
    exclude_text: inp.excludeText.values() }), { titles: inp.titles, exclude_titles: inp.exclude, exclude_text: inp.excludeText });
  return inp;
}
// Words typed in a list's add box and not added yet are added before a save.
const flushRules = inp => Promise.all([inp.titles.flush(), inp.exclude.flush(), inp.excludeText.flush()]);
// The rules' names (filters.labels): the three lists' own, and any the file has for other patterns, kept.
function ruleLabels(inp) {
  const lists = [inp.titles, inp.exclude, inp.excludeText];
  const mine = new Set(lists.flatMap(l => l.values()));
  const out = Object.fromEntries(Object.entries(inp.labels0).filter(([p]) => !mine.has(p) &&
    !["titles", "exclude_titles", "exclude_text"].some(k => ((settings.filters || {})[k] || []).includes(p))));
  for (const l of lists) Object.assign(out, l.labels() || {});
  return Object.keys(out).length ? out : null;
}
function filterValues(inp) {
  return { titles: inp.titles.values(), exclude_titles: inp.exclude.values(), labels: ruleLabels(inp),
    exclude_text: inp.excludeText.values(), exclude_companies: placeLines(inp.excludeCompanies.value),
    locations: placeLines(inp.locations.value), remote_country: inp.country.value,
    home_state: inp.home.value.trim() || null, nearby_offices: placeLines(inp.nearOffices.value),
    min_salary: inp.minPay.value ? Number(inp.minPay.value) : null, require_salary: inp.requirePay.checked || null,
    max_age_days: inp.maxAge.value ? Number(inp.maxAge.value) : null,
    min_fit: Number(inp.minFit.value) || null };
}
// The saved filters with these keys replaced; others (exclude_departments, flags...) are kept as they are.
function mergeFilters(f, values, keys = Object.keys(values)) {
  const out = { ...f };
  for (const k of keys) out[k] = values[k];
  for (const [k, v] of Object.entries(out)) if (v === null || v === undefined || (Array.isArray(v) && !v.length)) delete out[k];
  if (String(out.remote_country || "").toUpperCase() === "US") delete out.remote_country;
  return out;
}
function filterLabel(text, hint) { return h("label", {}, text, hint ? [" ", h("span", { class: "hint" }, hint)] : null); }
// The state you live in: leaves out remote jobs open only in other states ("remote in CA, NV, OR or WA").
function homeField(inp) {
  return h("div", {}, filterLabel("Your state", "US only: remote jobs open only in other states are left out"), inp.home);
}
// Companies with an office in your places: their jobs anywhere show, to ask the recruiter about that office.
const NEAR_OFFICES_HINT = "one per line; their jobs anywhere show, to ask the recruiter about working from that " +
  "office (`jobwatch offices` finds them)";
function nearOfficesField(inp) {
  return h("div", { style: "margin-top:6px" }, filterLabel("Companies with an office near you", NEAR_OFFICES_HINT),
    inp.nearOffices);
}

// The minimum fit score: a slider in steps of 5, 0 is off. Unscored jobs aren't hidden (scoring catches up).
function fitField(inp) {
  return h("div", {}, filterLabel("Minimum fit score", "hides jobs scored below it; jobs not scored yet still show"),
    h("div", { class: "fitrange" }, inp.minFit, inp.fitOut));
}

// What each part of the bar edits: [label, hint] and input pairs, and the filter keys it saves.
const FILTER_GROUPS = {
  titles: { keys: ["titles", "exclude_titles", "exclude_text", "labels"], fields: inp => [
    filterLabel("Job titles", "a title must have one's words, in any order (in “quotes”: as written)"), inp.titles.el,
    filterLabel("Leave out titles with", "whole words; end one with … for its endings"), inp.exclude.el,
    filterLabel("Leave out postings that mention", "matched in the whole posting"), inp.excludeText.el,
    filterLabel("Try a job title"), inp.tryBox] },
  companies: { keys: ["exclude_companies"], fields: inp => [
    filterLabel("Leave out companies", "one per line, by name: never shown, scored or in digests; delete a line to bring its jobs back"),
    inp.excludeCompanies] },
  places: { keys: ["locations", "remote_country", "home_state", "nearby_offices"], fields: inp => [
    filterLabel("Places", "“remote”, or a city or state, one per line"), inp.locations,
    h("div", { style: "margin-top:6px" }, inp.country), homeField(inp), nearOfficesField(inp)] },
  pay: { keys: ["min_salary", "require_salary"], fields: inp => [
    filterLabel("Minimum pay per year" + payIn(), "jobs that don't list pay still show"), inp.minPay,
    h("label", { class: "row" }, inp.requirePay, h("span", { class: "hint" }, "Only show jobs that list pay"))] },
  age: { keys: ["max_age_days"], fields: inp => [filterLabel("Posted within (days)", "blank: any time"), inp.maxAge] },
  fit: { keys: ["min_fit"], fields: inp => [fitField(inp)] },
};

function money(n) { return n >= 1e6 ? `$${+(n / 1e6).toFixed(2)}M` : `$${Math.round(n / 1000)}K`; }
function some(list, most = 3) {
  return list.slice(0, most).join(", ") + (list.length > most ? ` +${list.length - most} more` : "");
}
// A list of title or text rules as one line, for the summary and tooltips, from their plain reading (settings.rules,
// plainrules.py): "engineer, architect, developer +9 more, 2 with conditions, 1 advanced". A rule with a name says it.
function readable(views, most = 3, labels = {}) {
  const vs = views || [], named = v => labels[v.pattern];
  const words = vs.filter(v => v.kind === "words" && !named(v)).flatMap(v => v.parts[0].chips.map(c => c.text));
  const cond = vs.filter(v => v.kind === "sentence" && !named(v)), adv = vs.filter(v => v.kind === "advanced" && !named(v));
  const names = vs.filter(named).map(v => `“${named(v)}”`);
  return [words.length ? some(words, most) : "", names.length ? some(names, most) : "",
    cond.length ? (cond.length === 1 ? `${some(cond[0].parts[0].chips.map(c => c.text), 2)} with conditions`
      : `${cond.length} rules with conditions`) : "",
    adv.length ? `${adv.length} advanced rule${adv.length === 1 ? "" : "s"}` : ""].filter(Boolean).join(", ");
}

// -- the title and text filters in words. The watchlist keeps them as regular expressions; plainrules.py reads each one
// for the page (settings.rules and /api/rules/*): word chips, a sentence ("Has engineer… · but none of product"), or,
// when it can't be put in words faithfully, an advanced rule shown by what it finds among the saved jobs. The patterns
// themselves show only under Advanced, and a rule no one edits is saved exactly as it was written.
const RULE_KINDS = {
  titles: { add: "Add a job title", eg: "e.g. Data Engineer",
    roles: { has: "Has", also: "and one of", not: "but none of" }, out: false,
    found: "Shows these", near: "Not these, though they share a word", none: "None of your saved jobs' titles match it yet." },
  exclude_titles: { add: "Add a word to leave out", eg: "e.g. intern, or recruit… for recruiter and recruiting",
    roles: { has: "Has", also: "and one of", not: "unless it has" }, out: true,
    found: "Leaves these out", near: "Lets these through, though they share a word", none: "None of your saved jobs' titles have it yet." },
  exclude_text: { add: "Add words to leave out", eg: "e.g. security clearance",
    roles: { has: "Mentions", also: "and one of", not: "unless it mentions" }, out: true,
    found: "Leaves these out", none: "None of your newest saved postings mention it." },
  flags: { add: "Add words to warn about", eg: "e.g. on-call rotation",
    roles: { has: "Mentions", also: "and one of", not: "unless it mentions" }, out: false, flag: true,
    found: "Warns on these", none: "None of your newest saved postings mention it." },
};
const RULE_GAPS = { any: "Anything may come between", line: "Anything may come between, on the same line",
  sentence: "In the same sentence: no full stop between" };
// A chip's reading as spans: "recruit…" (the word may go on), "senior … engineer" (anything between), "(maybe hands-on)",
// "(front-end / frontend)" (any one of these); each odd bit says what it means on hover.
function ruleSegs(segs) {
  return segs.map(s => {
    if (s.k === "w") return s.sep ? h("span", { class: "rs-sep", title: "Spaces, dashes or dots here may differ" }, s.v) : s.v;
    if (s.k === "more") return h("span", { class: "rs-more", title: s.need ? "At least one more letter goes here"
      : "The word may go on (or start earlier) here: recruit… finds recruiter and recruiting" }, "…");
    if (s.k === "gap") return s.within === "sentence"
      ? [" ", h("span", { class: "rs-gap s", title: RULE_GAPS.sentence }, s.v), " "]
      : [s.left === "spaced" ? " " : "", h("span", { class: "rs-gap", title: RULE_GAPS[s.within] || RULE_GAPS.any }, "…"),
        s.right === "spaced" ? " " : ""];
    if (s.k === "or") return h("span", { class: "rs-or", title: "Any one of these" }, segs.length === 1 ? s.v : `(${s.v})`);
    const v = s.v;  // "opt": "(relevant )?" keeps its space outside the brackets
    return [v[0] === " " ? " " : "", h("span", { class: "rs-opt", title: "This may be there or not" }, `(maybe ${v.trim()})`),
      v[v.length - 1] === " " ? " " : ""];
  });
}
function ruleChip(c, onDrop) {
  return h("span", { class: "rchip", title: c.note || null }, h("span", { class: "rc-t" }, ruleSegs(c.segments)),
    onDrop ? h("button", { class: "rc-x", type: "button", "aria-label": `Remove ${c.text}`, title: "Remove", onclick: onDrop },
      icon("x", 11)) : null);
}

// One of the lists as words: plain words-rules as chips (× takes one out), sentences, named and advanced rules as cards,
// and a box to add words, matched as written (no escaping). Advanced opens the patterns themselves. kind: a RULE_KINDS
// key; views: plainrules' readings of the patterns, where the page has them (any missing are asked for). labels: a
// name for a rule (filters.labels), warnings: a flag's why (filters.flags). Edits report in with a bubbling "change".
// => {el, values(), labels(), warnings(), add(text), flush(), flash(i)}
function ruleList(kind, patterns, views, { labels = {}, warnings = {}, readonly = false, code = true } = {}) {
  const K = RULE_KINDS[kind];
  const items = (patterns || []).map((p, i) => ({ pattern: p, view: views && views[i] && views[i].pattern === p ? views[i] : null,
    label: labels[p] || "", warning: warnings[p] || "", open: false }));
  const el = h("div", { class: "rl" + (readonly ? " ro" : ""), "data-list": kind });
  const cloud = h("div", { class: "rl-chips" }), cards = h("div", { class: "rl-cards" });
  const msg = h("div", { class: "rl-msg small", role: "status" });
  const say = (text, bad) => { msg.textContent = text || ""; msg.className = "rl-msg small" + (bad ? " error" : " muted"); };
  const told = () => el.dispatchEvent(new Event("change", { bubbles: true }));
  const quiet = node => { for (const t of ["input", "change"]) node.addEventListener(t, e => e.stopPropagation()); return node; };
  const reread = async its => {
    if (!its.length) return;
    try {
      const r = await api("/api/rules/view", { kind, patterns: its.map(it => it.pattern) });
      its.forEach((it, i) => { if (r.rules[i].pattern === it.pattern) it.view = r.rules[i]; });
    } catch (e) { say(e.message, true); }
    draw();
  };
  const edit = (it, pattern) => {  // one rule changed by a chip: its name goes with it
    if (pattern === null) items.splice(items.indexOf(it), 1);
    else { it.pattern = pattern; it.view = null; reread([it]); }
    draw(); told();
  };
  const examples = async (it, box) => {
    const ex = (head, list, out) => h("div", { class: "rx " + (out ? "out" : "in") },
      h("div", { class: "rx-h" }, icon(K.flag ? "flag" : out ? "x" : "check", 12), head),
      h("ul", {}, list.map(x => h("li", {}, h("b", {}, x.title), x.said ? h("div", { class: "muted small" }, x.said) : null))));
    fill(box, h("div", { class: "muted small" }, busyNote("Looking through your saved jobs…")));
    try {
      const r = await api("/api/rules/examples", { kind, pattern: it.pattern });
      fill(box, r.found.length ? ex(`${K.found} (${r.found_n.toLocaleString()} of ${r.scanned.toLocaleString()})`, r.found, K.out)
        : h("p", { class: "muted small" }, r.scanned ? K.none : "No saved jobs to look through yet."),
        r.near && r.near.length && K.near ? ex(K.near, r.near, !K.out) : null);
    } catch (e) { fill(box, h("p", { class: "error small" }, e.message)); }
  };
  // a word added beside a part's words ("+" on a sentence card)
  const plus = (it, part) => {
    const box = quiet(h("input", { type: "text", class: "rc-plus-in", placeholder: "a word", "aria-label": "Add a word here" }));
    const btn = h("button", { class: "rc-plus", type: "button", title: "Add a word here", "aria-label": "Add a word here",
      onclick: () => { btn.replaceWith(box); box.focus(); } }, icon("plus", 11));
    box.addEventListener("keydown", async e => {
      if (e.key === "Escape") { e.stopPropagation(); box.replaceWith(btn); btn.focus(); return; }
      if (e.key !== "Enter") return;
      e.preventDefault(); e.stopPropagation();
      try {
        const r = await api("/api/rules/add", { kind, pattern: it.pattern, at: part.add_at, text: box.value });
        it.pattern = r.pattern; it.view = r.rule; draw(); told();
      } catch (x) { say(x.message, true); }
    });
    return btn;
  };
  const card = (it, i) => {
    const v = it.view, adv = v && v.kind === "advanced";
    const c = h("div", { class: "rcard " + (v ? v.kind : "wait") + (v && v.error ? " bad" : ""), "data-rule": i });
    const name = K.flag ? "warning" : "label";
    const head = readonly && !it[name] && !adv ? null : h("div", { class: "rc-head" },
      icon(K.flag ? "flag" : adv ? "sliders" : v && v.kind === "sentence" ? "layers" : "note", 14),
      readonly ? h("b", { class: "rc-name" }, it[name] || "An advanced rule")
      : h("input", { class: "rc-name", type: "text", value: it[name], maxlength: 80,
        placeholder: K.flag ? "Why it matters, e.g. clearance" : adv ? "Name it, e.g. what it's for" : "Name it (optional)",
        "aria-label": K.flag ? "Why it matters" : "The rule's name", oninput: e => { it[name] = e.target.value; } }),
      readonly ? null : h("button", { class: "rc-act", type: "button", title: "Examples from your saved jobs", "aria-label": "Examples",
        "aria-pressed": String(it.open), onclick: () => { it.open = !it.open; draw(); } }, icon("eye", 13)),
      readonly ? null : h("button", { class: "rc-act", type: "button", title: "Remove this rule", "aria-label": "Remove this rule",
        onclick: () => { items.splice(items.indexOf(it), 1); draw(); told(); } }, icon("x", 13)));
    let body;
    if (!v) body = h("div", { class: "muted small" }, busyNote("Reading…"));
    else if (v.error) body = h("p", { class: "small error" }, `This pattern doesn't work: ${v.error}. Fix it under Advanced.`);
    else if (adv) body = h("div", { class: "rc-adv" }, h("p", { class: "small" }, `More than words can say faithfully: it ${v.why}. `,
      readonly ? "" : "What it does to your saved jobs is below; change it under Advanced."),
      v.words && v.words.length ? h("div", { class: "rc-about" }, h("span", { class: "muted small" }, "Written with"),
        v.words.slice(0, 10).map(w => h("span", { class: "chip pw" }, w))) : null);
    else body = v.parts.map(p => h("div", { class: "rc-part " + p.role },
      v.parts.length > 1 || kind !== "titles" ? h("span", { class: "rc-role" }, K.roles[p.role]) : null,
      p.chips.map(ch => ruleChip(ch, readonly ? null : () => edit(it, ch.drop))),
      !readonly && p.add_at !== null && p.add_at !== undefined ? plus(it, p) : null));
    const show = it.open || (adv && !readonly);
    if (show && it.exFor !== it.pattern) {  // asked once a pattern: a redraw shows the same ones
      it.exFor = it.pattern; it.ex = h("div", { class: "rc-ex" });
      examples(it, it.ex);
    }
    fill(c, head, body, show ? it.ex : null);
    return c;
  };
  const draw = () => {
    const chips = [], other = [];
    items.forEach((it, i) => (it.view && it.view.kind === "words" && !it.label && !K.flag ? chips : other).push(i));
    fill(cloud, chips.flatMap(i => items[i].view.parts[0].chips.map(ch => {
      const chip = ruleChip(ch, readonly ? null : () => edit(items[i], ch.drop));
      chip.dataset.rule = i;
      return chip;
    })), readonly && !items.length ? h("span", { class: "muted small" }, "none") : null);
    cloud.hidden = !cloud.childElementCount && !readonly;
    fill(cards, other.map(i => card(items[i], i)));
  };
  const addBox = quiet(h("input", { type: "text", placeholder: K.eg, "aria-label": K.add }));
  const add = async text => {
    text = String(text || "").trim();
    if (!text) return false;
    try {
      const r = await api("/api/rules/add", { kind, text });
      const at = items.findIndex(x => x.pattern === r.pattern);
      if (at >= 0) { flash(at, true); say("Already in the list."); return false; }
      items.push({ pattern: r.pattern, view: r.rule, label: "", warning: K.flag ? text : "", open: false });
      draw(); told(); flash(items.length - 1, true); say("");
      return true;
    } catch (e) { say(e.message, true); return false; }
  };
  const addNow = async () => { if (await add(addBox.value)) { addBox.value = ""; addBox.focus(); } };
  addBox.addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.metaKey && !e.ctrlKey) { e.preventDefault(); e.stopPropagation(); addNow(); }
  });
  const flash = (i, scroll = false) => {  // lights a rule's chips or card for a moment
    for (const n of el.querySelectorAll(`[data-rule="${i}"]`)) {
      n.classList.remove("flash"); void n.offsetWidth; n.classList.add("flash");
      if (scroll) n.scrollIntoView({ block: "nearest" });
    }
  };
  draw();
  reread(items.filter(it => !it.view));
  fill(el, cloud, cards, readonly ? null : h("div", { class: "rl-add" }, icon("plus", 14), addBox,
    h("button", { class: "btn", type: "button", onclick: addNow }, "Add"),
    code && h("button", { class: "btn ghost rl-adv", type: "button", title: "The rules as regular expressions, for the technically minded",
      onclick: e => openRuleCode(kind, items, e.currentTarget, next => { items.splice(0, items.length, ...next); draw(); told(); }) },
      icon("sliders", 13), "Advanced")), readonly ? null : msg);
  const named = key => {
    const out = Object.fromEntries(items.filter(it => it[key].trim()).map(it => [it.pattern, it[key].trim()]));
    return Object.keys(out).length ? out : null;
  };
  return { el, values: () => items.map(it => it.pattern), labels: () => named("label"),
    warnings: () => {
      const out = Object.fromEntries(items.map(it => [it.pattern, it.warning.trim() || "check this"]));
      return Object.keys(out).length ? out : null;
    },
    add, flash,
    // words typed in the add box but not added yet are added now (a save picks them up)
    flush: async () => { if (addBox.value.trim() && await add(addBox.value)) addBox.value = ""; } };
}

// Advanced: a list's rules as the regular expressions the watchlist keeps, each with its reading beside it, in a large
// dialog. A row left as it was keeps the pattern exactly as written; a changed one is checked before it's taken.
function openRuleCode(kind, items, from, apply) {
  const shade = h("div", { class: "overlay story-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog story-dialog rcode-dialog", role: "dialog", "aria-modal": "true", tabindex: "-1",
    "aria-label": "Rules as patterns" });
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true);
    if (from && from.isConnected) from.focus({ preventScroll: true });
  };
  const keys = e => {
    if (topDialog() !== shade) return;
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); } else if (e.key === "Tab") trapTab(box, e);
  };
  const rows = h("div", { class: "rcode-rows" }), err = h("p", { class: "small error", role: "alert" });
  const row = it => {
    const area = h("textarea", { class: "rcode-p", rows: 1, spellcheck: "false", "aria-label": "Pattern" });
    area.value = it ? it.pattern : "";
    const said = h("div", { class: "rcode-said small muted" }, it && it.view ? it.view.text : "a new rule");
    const r = h("div", { class: "rcode-row" }, area,
      h("button", { class: "rc-act", type: "button", title: "Remove", "aria-label": "Remove this pattern",
        onclick: () => r.remove() }, icon("x", 13)), said);
    r.item = it; r.area = area; r.said = said;
    return r;
  };
  fill(rows, items.map(row));
  const done = async () => {
    const list = [...rows.children].filter(r => r.area.value.trim());
    const fresh = list.filter(r => !r.item || r.area.value !== r.item.pattern);
    fill(err);
    try {
      const r = fresh.length ? await api("/api/rules/view", { kind, patterns: fresh.map(x => x.area.value.trim()) }) : { rules: [] };
      let bad = false;
      fresh.forEach((x, i) => {
        const v = r.rules[i];
        x.said.textContent = v.error ? `Doesn't work: ${v.error}` : v.text;
        x.said.className = "rcode-said small " + (v.error ? "error" : "muted");
        x.view = v; bad = bad || !!v.error;
      });
      if (bad) { err.textContent = "Fix the patterns marked in red first."; return; }
      apply(list.map(x => fresh.includes(x)
        ? { pattern: x.area.value.trim(), view: x.view, label: x.item ? x.item.label : "", warning: x.item ? x.item.warning : "", open: false }
        : x.item));
      close();
    } catch (e) { err.textContent = e.message; }
  };
  box.append(h("div", { class: "sd-head" }, icon("sliders", 18), h("h2", {}, `Advanced: ${RULE_KINDS[kind].add.replace(/^Add (a |an )?/, "")} as patterns`),
    closeButton(close)),
    h("div", { class: "sd-body" },
      h("p", { class: "small muted" }, "Each rule is a regular expression, matched ignoring case. A row you don't touch is " +
        "kept exactly as it is written; the plain reading under each one is what the page shows."),
      rows, err,
      h("div", { class: "row rcode-foot" },
        h("button", { class: "btn", type: "button", onclick: () => { const r = row(null); rows.append(r); r.area.focus(); } },
          icon("plus", 13), "Add a pattern"),
        h("span", { style: "flex:1" }),
        h("button", { class: "btn ghost", type: "button", onclick: close }, "Cancel"),
        h("button", { class: "btn primary", type: "button", onclick: done }, icon("check", 13), "Use these"))));
  document.addEventListener("keydown", keys, true);
  shade.append(box);
  document.body.append(shade);
  box.focus();
}

// "Try a job title": whether a job with that title shows, with the plain reason, and the rule that decides it lit up.
// getFilters() gives the titles and words to leave out as they stand in the editors, saved or not.
function ruleTry(getFilters, lists) {
  const input = h("input", { type: "text", placeholder: "Try a job title, e.g. Senior Data Engineer", "aria-label": "Try a job title" });
  const out = h("div", { class: "rt-out small", role: "status", "aria-live": "polite" });
  let timer = 0, seq = 0;
  const run = async () => {
    const title = input.value.trim(), n = ++seq;
    if (!title) return fill(out);
    try {
      const r = await api("/api/rules/try", { title, filters: getFilters() });
      if (n !== seq) return;
      fill(out, h("span", { class: "rt-v " + (r.shown ? "yes" : "no") }, icon(r.shown ? "check" : "x", 12), r.shown ? "Shown" : "Left out"),
        h("span", {}, r.why.replace(/^(Shown|Left out): /, "")));
      if (r.rule && lists[r.rule.list]) lists[r.rule.list].flash(r.rule.index);
    } catch (e) { if (n === seq) fill(out, h("span", { class: "error" }, e.message)); }
  };
  input.addEventListener("input", e => { e.stopPropagation(); clearTimeout(timer); timer = setTimeout(run, 350); });
  input.addEventListener("change", e => e.stopPropagation());
  input.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); clearTimeout(timer); run(); } });
  return h("div", { class: "rtry" }, h("div", { class: "rt-in" }, icon("search", 14), input), out,
    h("div", { class: "help" }, "Checks the title alone; on Today a posting's text is checked against what it mustn't mention too."));
}

// Why a job was hidden, as rejection() in filters.py names it, and which part of the bar changes that filter.
const HIDDEN = {
  company: { label: "company", part: "companies", why: "From a company you leave out." },
  client: { label: "client not named", part: null,
    why: "From a staffing or list source (Ladders) that doesn't name its client. Name the client, or run jobwatch resolve to match each to the named company's copy. The company page and search still list them." },
  title: { label: "title", part: "titles", why: "Their titles contain none of your job titles." },
  excluded: { label: "excluded", part: "exclude",
    why: "Their titles or postings contain something you leave out." },
  department: { label: "department", part: null,
    why: "Their department is one you leave out (exclude_departments in the watchlist file)." },
  place: { label: "place", part: "places",
    why: "Not in one of your places, or remote somewhere else (or only in states other than yours, or paid only in another country's currency)." },
  pay: { label: "pay", part: "pay",
    why: "Their listed pay tops out below your minimum, or they don't list pay and you want ones that do." },
  age: { label: "age", part: "age", why: "Posted longer ago than you want." },
  fit: { label: "fit", part: "fit", why: "Their fit score is below your minimum. Jobs not scored yet still show." },
};

// The places as the bar and the dialog say them: "remote" with its country and your state.
function placeWords(f) {
  const country = String(f.remote_country || "US").trim(), low = country.toLowerCase();
  const remote = (low === "any" ? "Remote (anywhere" : US_NAMES.has(low) ? "Remote (US" : `Remote (${country}`) +
    (f.home_state ? `, open to ${f.home_state})` : ")");
  return (f.locations || []).map(p => p.toLowerCase() === "remote" ? remote : p);
}
// A pay floor in the currency the filter is in: "$180K", or "120K EUR" for another.
function floorWords(n) {
  const cur = (settings && settings.pay_currency) || "USD";
  return cur === "USD" ? money(n) : `${n >= 1e6 ? +(n / 1e6).toFixed(2) + "M" : Math.round(n / 1000) + "K"} ${cur}`;
}
function payWords(f) {
  return [f.min_salary ? `≥ ${floorWords(f.min_salary)}` : f.require_salary ? "" : "any", f.require_salary ? "listed only" : ""]
    .filter(Boolean).join(", ");
}
// How many of the filters are doing something: the number on the Filters button.
function activeFilters(f) {
  return [f.titles, f.exclude_titles, f.exclude_text, f.exclude_companies, f.locations].filter(l => (l || []).length).length +
    [f.min_salary || f.require_salary, f.max_age_days, f.min_fit].filter(Boolean).length;
}
const SUMMARY_KEY = "today.filterSummary";  // this browser's choice to show the long summary strip on Today (off by default)
const showSummary = () => remembered(SUMMARY_KEY, "") === "1";
let fbarBar = null, fbarHidden = null;  // the bar on the page now, and what its last draw said was hidden

// The top of Today. By default one slim line: the Filters button (with how many are in force) and what they hide, each kind a
// way to peek at those jobs. The filters themselves are edited in the Filters dialog, the same settings as Settings > Your
// search. With "Show the filter summary on Today" on (the dialog has it), the long strip returns:
// "Titles: engineer, architect · Places: Remote (US), Denver · Pay ≥ $180K · Posted within 45 days", each part opening
// the dialog at that part.
function filterBar(hidden) {
  const f = settings.filters || {};
  const strip = showSummary();
  const bar = fbarBar = h("div", { class: "fbar" + (strip ? "" : " slim"), role: "group", "aria-label": "Filters" });
  fbarHidden = hidden;
  const n = activeFilters(f);
  const button = h("button", { class: "btn ghost fbtn" + (strip ? " edit" : ""), type: "button", "aria-haspopup": "dialog",
    "aria-label": `Filters, ${n} in force`, title: "What Today leaves out and why", onclick: () => openFilters() },
    icon("filter", 14), "Filters", h("span", { class: "fcount" }, String(n)));
  if (!strip) {
    fill(bar, button, hiddenLine(hidden), brokenLine());
    return bar;
  }
  const pays = payWords(f), places = placeWords(f);
  const rules = settings.rules || {}, labels = f.labels || {};
  const part = (kind, most) => ({ v: readable(rules[kind], most, labels), full: readable(rules[kind], Infinity, labels) });
  const parts = [
    ["titles", "Titles", (f.titles || []).length ? part("titles", 3) : { v: "any title" }],
    (f.exclude_titles || []).length ? ["exclude", "Not", part("exclude_titles", 4)] : null,
    (f.exclude_text || []).length ? ["exclude_text", "Not in text", part("exclude_text", 3)] : null,
    (f.exclude_companies || []).length
      ? ["companies", "Not from", { v: some(f.exclude_companies, 3), full: f.exclude_companies.join(", ") }] : null,
    ["places", "Places", places.length ? { v: some(places, 4), full: places.join(", ") } : { v: "anywhere" }],
    ["pay", "Pay", { v: pays }],
    ["age", "Posted", { v: f.max_age_days ? `within ${f.max_age_days} days` : "any time" }],
    ["fit", "Fit", { v: f.min_fit ? `≥ ${f.min_fit}` : "any" }],
  ].filter(Boolean);
  fill(bar, icon("sparkle", 15), parts.map(([which, k, p], i) =>
    [i ? h("span", { class: "sep" }, "·") : null, h("button", { class: "fpart" + (/^any/.test(p.v) ? " off" : ""),
      title: p.full ? `${k}:\n${p.full}\n\nClick to change` : "Click to change", "aria-haspopup": "dialog",
      onclick: () => openFilters(which) }, h("span", { class: "k" }, k + (k === "Pay" || k === "Posted" || k === "Fit" ? "" : ":")),
      h("span", { class: "v" }, p.v))]), button, hiddenLine(hidden), brokenLine());
  return bar;
}
// The bar drawn again in the same place (its summary setting changed).
function redrawFilterBar() {
  if (fbarBar && fbarBar.isConnected) fbarBar.replaceWith(filterBar(fbarHidden));
}

// A title or text filter list as words, for the dialog: the same chips and cards as the editors, without their controls.
function patternView(kind) {
  const f = settings.filters || {};
  return ruleList(kind, f[kind] || [], (settings.rules || {})[kind], { labels: f.labels || {}, readonly: true }).el;
}
const listView = items => h("div", { class: "fs-group" }, items.map(w => h("span", { class: "chip pw" }, w)));

// What one part of the filters says, in plain words, for the dialog: [label, element] rows.
const FILTER_PARTS = [
  ["titles", "Titles", "briefcase", f => [
    ["Looks for", (f.titles || []).length ? patternView("titles") : h("span", { class: "muted" }, "any title")],
    (f.exclude_titles || []).length ? ["Leaves out titles with", patternView("exclude_titles")] : null,
    (f.exclude_text || []).length ? ["Leaves out postings that mention", patternView("exclude_text")] : null]],
  ["companies", "Companies left out", "building", f => [
    [null, (f.exclude_companies || []).length ? listView(f.exclude_companies) : h("span", { class: "muted" }, "none")]]],
  ["places", "Places", "pin", f => [
    [null, placeWords(f).length ? listView(placeWords(f)) : h("span", { class: "muted" }, "anywhere")],
    (f.nearby_offices || []).length ? ["Companies with an office near you", listView(f.nearby_offices)] : null]],
  ["pay", "Pay", "dollar", f => [[null, h("b", {}, payWords(f))]]],
  ["age", "Posted", "calendar", f => [[null, h("b", {}, f.max_age_days ? `within ${f.max_age_days} days` : "any time")]]],
  ["fit", "Fit", "target", f => [[null, h("b", {}, f.min_fit ? `≥ ${f.min_fit}` : "any")]]],
];
const FILTER_PART_OF = { exclude: "titles", exclude_text: "titles" };

// Saves the filters one part of the dialog edits (the keys of its FILTER_GROUPS, nothing else), with an Undo; Today redraws
// with them. The same settings, and the same save, as Settings > Your search.
async function saveFilterPart(group, inp) {
  const before = settings.filters || {};
  if (group === "titles") await flushRules(inp);
  await api("/api/settings", { filters: mergeFilters(before, filterValues(inp), FILTER_GROUPS[group].keys) });
  settings = await api("/api/settings");
  toast("Filters saved. Today shows what they match now.", async () => {
    await api("/api/settings", { filters: before });
    settings = await api("/api/settings");
    await render();
    toast("Filters put back.");
  });
  await render();
}

// The Filters dialog: what Today leaves out, in plain words, a part at a time (Edit opens that part's editors in place).
// `which` opens that part already in edit (the hidden-jobs peek's "Change this filter"). Esc and a click outside close it,
// Tab stays inside, focus goes back to the button it came from.
function openFilters(which) {
  const opener = document.activeElement;
  const shade = h("div", { class: "overlay rank-shade filters-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog rank-dialog filters-dialog", role: "dialog", "aria-modal": "true", tabindex: "-1", "aria-label": "Filters" });
  let editing = FILTER_PART_OF[which] || which || null;
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true);
    const back = opener && opener.isConnected && opener !== document.body ? opener : document.querySelector(".fbar .fbtn");
    if (back) back.focus();
  };
  const keys = e => {
    if (topDialog() !== shade) return;  // a toast or another dialog on top takes the keys
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "Tab") trapTab(box, e);
  };
  const section = ([group, title, ico, rows]) => {
    const f = settings.filters || {};
    const card = h("section", { class: "rk-card fs-card" + (editing === group ? " editing" : ""), "data-part": group });
    const head = h("div", { class: "fs-head" }, icon(ico, 16), h("h3", {}, title));
    if (editing !== group) {
      head.append(h("button", { class: "btn ghost fs-edit", type: "button", "aria-label": `Edit ${title.toLowerCase()}`,
        onclick: () => { editing = group; draw(); const t = box.querySelector(`[data-part=${group}] textarea, [data-part=${group}] input`); if (t) t.focus(); } },
        icon("pencil", 13), "Edit"));
      fill(card, head, rows(f).filter(Boolean).map(([k, v]) => h("div", { class: "fs-row" },
        k ? h("div", { class: "fs-k" }, k) : null, v)));
      return card;
    }
    const inp = filterInputs(f), msg = h("span", { class: "msg" });
    const saveBtn = h("button", { class: "btn primary", type: "submit" }, icon("check", 14), "Save");
    const cancel = () => { editing = null; draw(); const b = box.querySelector(`[data-part=${group}] .fs-edit`); if (b) b.focus(); };
    const form = h("form", { class: "fs-form", onsubmit: async e => {
      e.preventDefault();
      saveBtn.disabled = true; fill(msg, busyNote("Saving…")); msg.className = "msg muted";
      try { await saveFilterPart(group, inp); editing = null; draw(); }
      catch (x) { saveBtn.disabled = false; msg.textContent = x.message; msg.className = "msg error"; }
    } }, FILTER_GROUPS[group].fields(inp), h("div", { class: "foot" }, msg,
      h("button", { class: "btn ghost", type: "button", onclick: cancel }, "Cancel"), saveBtn));
    form.addEventListener("keydown", e => {
      if (e.key === "Enter" && e.target.tagName === "INPUT") { e.preventDefault(); form.requestSubmit(); }
      if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); form.requestSubmit(); }
    });
    fill(card, head, form);
    return card;
  };
  const draw = () => {
    const f = settings.filters || {};
    const summary = h("input", { type: "checkbox", id: "fs-summary", checked: showSummary(),
      onchange: e => { remember(SUMMARY_KEY, e.target.checked ? "1" : ""); redrawFilterBar(); } });
    fill(box,
      h("div", { class: "rk-head" }, h("div", { class: "addp-av fs-av", "aria-hidden": "true" }, icon("filter", 22)),
        h("div", { class: "rk-title" }, h("h2", {}, "Filters"),
          h("div", { class: "muted small" }, `What Today leaves out and why: ${activeFilters(f)} in force`)),
        closeButton(close)),
      h("div", { class: "fs-body" }, FILTER_PARTS.map(section)),
      h("div", { class: "fs-foot" },
        h("a", { href: "#settings/search", onclick: close }, "Same settings as Settings → Your search"),
        h("label", { class: "row fs-opt", for: "fs-summary" }, summary,
          h("span", {}, "Show the filter summary on Today"))));
  };
  document.addEventListener("keydown", keys, true);
  shade.append(box);
  document.body.append(shade);
  draw();
  const list = { exclude: "exclude_titles", exclude_text: "exclude_text" }[which] || "titles";
  const field = editing && (box.querySelector(`[data-part=${editing}] [data-list=${list}] .rl-add input`) ||
    box.querySelector(`[data-part=${editing}] textarea, [data-part=${editing}] input`));
  (field || box).focus();
}

// "38 roles hidden by your filters: 20 title · 9 place · 5 pay", each a way to peek at those jobs.
function hiddenLine(hidden) {
  if (!hidden) return null;
  if (!hidden.total) return h("div", { class: "fline" }, "Your filters hide nothing right now.");
  return h("div", { class: "fline" }, h("span", {}, h("b", {}, hidden.total.toLocaleString()),
    ` role${hidden.total === 1 ? "" : "s"} hidden by your filters:`),
    Object.entries(hidden.by).map(([kind, n]) => h("button", { class: "hchip", title: `See the ${n} hidden by ${HIDDEN[kind].label}`,
      onclick: () => openHidden(kind) }, h("span", { class: "n" }, n.toLocaleString()), HIDDEN[kind].label)));
}

// Boards the running jobwatch can't read (a newer version's source): they're skipped, and Settings removes them.
function brokenLine() {
  const bad = settings.companies.filter(c => c.error);
  if (!bad.length) return null;
  return h("div", { class: "fline bad", title: bad[0].error }, h("span", {},
    h("b", {}, `${bad.length} board${bad.length === 1 ? "" : "s"} skipped: `),
    bad.map(c => `${c.name || c.board} (${c.source}:${c.board})`).join(", "),
    ` ${bad.length === 1 ? "uses a source" : "use sources"} this version of jobwatch can't read. Update jobwatch, or remove ${bad.length === 1 ? "it" : "them"} in `,
    h("a", { href: "#settings", onclick: e => { e.preventDefault(); go("settings"); } }, "Settings"), "."));
}

// A peek at the jobs one filter hides, with a way to change that filter.
async function openHidden(kind) {
  const overlay = document.getElementById("overlay"), dialog = document.getElementById("dialog");
  const info = HIDDEN[kind];
  dialog.classList.remove("with-chat");
  overlay.style.display = "flex";
  try {
    const d = await dialogLoad(dialog, "Finding the jobs your filter hides", () => api("/api/hidden?kind=" + encodeURIComponent(kind)), { kind: "hidden" });
    const n = d.by[kind] || 0;
    fill(dialog,
      h("div", { class: "row", style: "align-items:flex-start;flex-wrap:nowrap" },
        h("div", { style: "flex:1" }, h("h2", {}, `${n.toLocaleString()} hidden by ${info.label}`),
          h("p", { class: "sub small" }, info.why)),
        info.part ? h("button", { class: "btn", onclick: () => { closeDetails(); openFilters(info.part); } },
          icon("pencil", 13), "Change this filter") : null,
        closeButton(closeDetails, true)),
      h("div", { class: "hidden-list", style: "margin-top:10px" }, d.jobs.map(j => h("div", { class: "list-item" },
        h("div", { style: "flex:1;min-width:0" }, link(j.url, j.title, "title"),
          h("div", { class: "meta" }, h("b", {}, j.company),
            [j.locations.slice(0, 3).join("; "), j.pay ? h("span", { class: payClass("pay", j.pay) }, j.pay) : null, age(j.age_days, j.posted_approx)]
              .filter(Boolean).map(x => [h("span", { class: "sep" }, "·"), x]))),
        h("span", { class: "chip why" }, j.why)))),
      d.more ? h("p", { class: "small muted" }, `and ${d.more.toLocaleString()} more, newest shown first`) : null);
  } catch (e) { showError(dialog, e); }
}

// Applications sent today against the watchlist's pace: "Applied today: 1 of 3". Advice only: nothing is held
// back once it's met. Nothing shows when the pace is off (pace.daily 0). "I applied" redraws it.
let drawPace = () => {};
function paceLine(el, p, again) {  // again(pace): told each time the pace is read anew
  const draw = p => {
    el.classList.toggle("met", !!(p && p.met));
    fill(el, p ? h("span", { title: `Your pace: ${p.daily} a day, ${p.max} at most (Settings)` }, p.line) : null);
  };
  drawPace = async () => {
    try { if (el.isConnected) { const { pace } = await api("/api/pace"); draw(pace); again?.(pace); } } catch { /* a hint, not the page */ }
  };
  draw(p);
  return el;
}

// Reading postings by itself (the extension's auto-reader, with "Read postings automatically" on in Settings): the status
// the extension sends through its page bridge, in a line, with Pause / Resume / Off. The words are the extension's own
// (chrome-extension/auto-read.js statusLine); tests/test_auto_read.py holds the two to the same text.
function autoReadCountdown(ms) { const s = Math.max(1, Math.ceil(ms / 1000)); return s < 60 ? `${s}s` : `${Math.ceil(s / 60)}m`; }
function autoReadLine(st, now = Date.now()) {
  if (st.state === "off") return "Auto-read is off in this browser.";
  if (st.state === "paused") return "Reading postings is paused. Press Resume to continue.";
  if (st.state === "disabled") return "Reading postings is off in jobwatch's Settings.";
  if (st.state === "stopped") return st.reason;
  const head = `Reading postings: ${st.planned > st.done ? `${st.done} of ${st.planned} today` : `${st.done} today`}`;
  const tail = { capped: "done for today, back tomorrow", reading: "reading one now", deferred: "waiting until you leave LinkedIn or Indeed",
    empty: "nothing waiting" }[st.state] || `next in ${autoReadCountdown(Math.max(0, st.nextAt - now))}`;
  return `${head} · ${tail}`;
}
const AUTO_READ_BUTTONS = { pause: ["Pause", "Pause reading for now"], resume: ["Resume", "Read again, after a new pause"],
  off: ["Off", "Turn automatic reading off in this browser (jobwatch's Settings still has it on)"], on: ["Turn on", "Read postings automatically again"] };
const autoReadHearers = new Set();
window.addEventListener("message", e => {
  if (e.source === window && e.data?.type === "jobwatch:auto-read-status") autoReadHearers.forEach(f => f(e.data.status));
});
// A stop for the day lists the pages that led to it, each a link to the job's page (opened in a new tab) with why it had no
// posting; the tab the stop kept open (the last of them) has "Open the tab", which brings it to the front.
function autoReadPages(st) {
  return (st.state === "stopped" && Array.isArray(st.pages) ? st.pages : []).map(p => {
    const name = [p.title, p.company].filter(Boolean).join(" · ") || p.url || "A page";
    return h("li", {}, p.url ? h("a", { href: p.url, target: "_blank", rel: "noopener", title: "Open this job's page in a new tab" },
      h("span", { class: "ar-go", "aria-hidden": "true" }, "↗"), name) : h("span", {}, name),
      p.reason ? h("span", { class: "ar-why" }, ` — ${p.reason.replace(/\.+$/, "")}`) : null);
  });
}
function autoReadChip() {
  const line = h("span", { role: "status" }), buttons = h("span", { class: "ar-buttons" }), pages = h("ul", { class: "ar-pages", hidden: true });
  const el = h("div", { class: "autoread", id: "autoread", hidden: true, title: "The jobwatch extension reads LinkedIn and Indeed postings by itself, " +
    "one at a time, a few a day. Settings > Browser extension has the limits." }, h("span", { class: "ar-dot" }), line, buttons, pages);
  let st = null, shape = "";
  const draw = () => {
    el.hidden = !st || st.state === "disabled";  // jobwatch's own setting is off: nothing to show
    if (el.hidden) return;
    el.dataset.state = st.state;
    // the countdown and the count change, the pill's width doesn't; a line without them (a stop's why) is plain words
    if (["off", "paused", "disabled", "stopped"].includes(st.state)) line.textContent = autoReadLine(st);
    else steadyNumbers(line, autoReadLine(st));
    const open = st.state === "stopped" && st.kept?.open;
    const now = JSON.stringify([st.buttons, open, st.state === "stopped" ? st.pages : []]);
    if (now === shape) return;  // drawn every second for the countdown: the buttons and links change only with the status
    shape = now;
    buttons.replaceChildren(...(open ? [h("button", { class: "btn", id: "autoread-open-tab", title: `Bring the ${st.kept.name || "site"} tab that needs you to the front`,
      onclick: () => ask("open-tab") }, "Open the tab")] : []),
      ...st.buttons.map(cmd => h("button", { class: "btn", title: AUTO_READ_BUTTONS[cmd][1], onclick: () => ask(cmd) }, AUTO_READ_BUTTONS[cmd][0])));
    pages.replaceChildren(...autoReadPages(st));
    pages.hidden = !pages.children.length;
  };
  const ask = (command = "status") => window.postMessage({ type: "jobwatch:auto-read", command }, location.origin);
  const hear = s => { st = s; draw(); };
  autoReadHearers.add(hear);
  let ticks = 0;
  const timer = setInterval(() => {
    if (!el.isConnected) { clearInterval(timer); autoReadHearers.delete(hear); return; }
    if (++ticks % 15 === 0) ask();  // the extension changes it as it reads: asked again every 15 seconds
    draw();
  }, 1000);
  if (document.documentElement.dataset.jobwatchBridge === "1") ask(); else setTimeout(() => document.documentElement.dataset.jobwatchBridge === "1" && ask(), 1500);
  return el;
}

// "No score yet" as this browser keeps it: what it was set to with no fit chip on. A fit chip being on never changes it.
function keptNoScore() { return remembered("today.noscore", "show") === "hide" ? "hide" : "show"; }
// Choosing a fit minimum hides the jobs with no score yet (they can't meet it); the switch shows Hide, and a Show picked
// by hand sticks until the fit changes. Back to Any, the switch is what the browser kept.
function setFit(v, k) {
  v.fit = k;
  v.noScore = k ? "hide" : keptNoScore();
}
// all: every matching job, paged, rather than today's picks (the top display.today in the order picked).
// where, fit, pay: the quick narrowing (see quickNarrow); "any" and 0 mean off.
const todayView = { q: "", sort: remembered("today.sort", "fit"), company: "", where: "any", source: "any", fit: 0, pay: 0, posted: 0, page: 1, all: false,
  noScore: keptNoScore(),  // jobs with no fit score yet, while a fit chip is on (Hide whenever one is chosen: setFit)
  noClue: remembered("today.noclue", "hide") === "show" ? "show" : "hide",  // jobs with no pay clue, while a pay chip is on: Hide until chosen
  rolesOff: rolesOffKept() };
// Today's Roles checkboxes: the kinds of work unticked, kept in this browser (a view, not a filter in the watchlist).
function rolesOffKept() {
  try { return new Set(JSON.parse(remembered("today.roles-off", "[]"))); } catch { return new Set(); }
}
// A job stays while any kind of work its title names is ticked (a server from before `roles` sends none: it stays).
const roleShown = (j, v) => !(v.rolesOff && v.rolesOff.size) || !(j.roles || []).length ||
  j.roles.some(r => !v.rolesOff.has(r));
const SORTED = { fit: "best fit first", new: "newest first", pay: "top pay first", worth: "most worth it first" };
// Today's picks: the top `n` in order, but each company's best job before a second one from anywhere, so the
// applications go to many companies rather than again and again to one.
function spreadPicks(jobs, n) {
  const seen = new Set(), first = [], rest = [];
  for (const j of jobs) (seen.has(j.company) ? rest : (seen.add(j.company), first)).push(j);
  return [...first, ...rest].slice(0, n);
}
// The work wanted most (the watchlist's focus) leads whichever sort is picked, a title hitting more focus patterns
// first ("Cybersecurity AI" above "AI"); each part keeps that sort's order (sort is stable).
// Under Best fit, a posting past display.age_decay.cutoff_days stays below every younger one, focus or not (the
// server's order, which is where the age penalty is).
function focusFirst(jobs, v) {
  const aged = v && v.sort === "fit" ? j => +!!j.aged_out : () => 0;
  return [...jobs].sort((a, b) => aged(a) - aged(b) || (+b.focus || 0) - (+a.focus || 0));
}
// Posted within: the chip Today opens on is the watchlist's (7 days unless set); a choice made here, Any included, is
// kept in this browser and wins; Clear filters forgets it. A server from before the default sends none: Any.
const POSTED = [[0, "Any"], [1, "24h"], [3, "3d"], [7, "7d"], [14, "14d"]];
function postedStart(fallback) {
  const kept = remembered("today.posted", "");
  return kept !== "" && Number.isFinite(Number(kept)) ? Number(kept) : fallback;
}
const dayCount = n => `${n} day${n === 1 ? "" : "s"}`;
// "Worth it": the Comps tab's weighted score (career, pay, fit, company health); a card's score box shows it under
// must-haves once it has come (the list's extra part), whatever the order.
// A card whose bottom line says skip it comes after all the others, whatever it would be worth.
// The same for Best fit: the order stays as it was, and the skip-it cards move to the end (a stable sort).
function skipLast(jobs) { return [...jobs.filter(j => j.verdict?.call !== "skip"), ...jobs.filter(j => j.verdict?.call === "skip")]; }
function byWorth(a, b) { return (a.verdict?.call === "skip") - (b.verdict?.call === "skip") || (b.worth?.score ?? -1) - (a.worth?.score ?? -1); }
// A part with nothing to go on shows "?", not its neutral 50, so an unknown doesn't read as middling.
const partText = ([k, p]) => p.known === false ? `${k}: not found, default ${p.score} assumed (${p.input})` : `${k} ${p.score} (${p.input})`;
function worthLine(worth) {
  if (!worth) return null;
  const parts = Object.entries(worth.parts).map(partText).join("\n");
  return h("small", { class: "worth", "data-worth": worth.score,
    title: `Worth it ${worth.score}/100 weighs the whole job (your career, the pay, the fit and the company's health); the ` +
      "ring is only how well your resume matches. The two can differ, a fit of 100 with a middling worth it, by the " +
      "Comps tab's rules:\n" + parts }, "worth it ", h("b", {}, worth.score));
}

// Today's quick narrowing, on top of the saved filters: how the job is worked, a lowest fit score, a lowest top of
// the best known pay. A job with no location or no score yet isn't hidden by that part, the same as the saved
// filters treat them.
// The pay chip compares its threshold with the job's best pay clue (payTop): a clue under it hides the job, one at or
// over it keeps it. A job with no clue at all is hidden by default (so a $175K+ chip lists only jobs known to pay that),
// and shows when "No pay clue" is on Show, a choice kept in this browser.
const payShown = (j, v) => { const t = payTop(j); return !v.pay || (t == null ? v.noClue !== "hide" : t >= v.pay); };
// The Top pay chips' steps. A watchlist whose pay floor is well under the usual ones (nursing, teaching and most
// work outside software) steps up from its own floor instead: a $78K floor gives $90K+, $110K+, $130K+, $150K+.
const payChips = floor => {
  const from = Math.ceil((floor || 0) / 10000) * 10000 + 10000;
  const steps = floor && floor < 150000 ? [0, 1, 2, 3].map(i => from + i * 20000) : [175000, 200000, 250000, 300000];
  return [[0, "Any"], ...steps.map(n => [n, `$${n / 1000}K+`])];
};
// With a pay chip on, jobs with a pay clue come before the ones without, each part in the order it was in.
const cluesFirst = (jobs, v) => !v.pay ? jobs : [...jobs.filter(j => payTop(j) != null), ...jobs.filter(j => payTop(j) == null)];
// With a fit chip on, scored jobs come before the ones not scored yet, each part in the order it was in.
const scoredFirst = (jobs, v) => !v.fit ? jobs : [...jobs.filter(j => j.fit), ...jobs.filter(j => !j.fit)];
// The kinds of source Today can be narrowed to: [value, label, the kinds of origin.py's it takes in]. A job seen more
// than one way is under each.
const SOURCE_KINDS = [["board", "Boards", ["board"]], ["alert", "Alerts", ["alert"]], ["list", "Lists", ["list"]],
  ["yours", "Yours", ["link", "pasted", "hand", "you"]], ["hn", "HN", ["hn"]], ["vc", "VC", ["vc"]]];
const fromSource = (j, value) => !value || value === "any" || !j.sources?.length ||
  j.sources.some(s => SOURCE_KINDS.find(k => k[0] === value)?.[2].includes(s.kind));
function quickNarrow(j, v) {
  const where = j.where || [];  // a server from before `where` sends none
  const old = v.posted ? leastAge(j) : null;  // no posting date: it counts from the day jobwatch first saw it
  return roleShown(j, v) && fromSource(j, v.source) && (v.where === "any" || !where.length || where.includes(v.where)) &&
    (!v.fit || (j.fit ? fitValue(j.fit) >= v.fit : v.noScore !== "hide")) &&  // not scored yet: shows unless set to Hide
    payShown(j, v) &&
    (old === null || old <= v.posted);
}
// Jobs per company among the ones the other filters (search, quick narrowing) let through: a company's count is what
// picking it shows. `into` is refilled in place, since the Companies list keeps reading it.
function companyCounts(jobs, v, into = {}) {
  const q = v.q.trim().toLowerCase();
  for (const k of Object.keys(into)) delete into[k];
  for (const j of jobs)
    if ((!q || `${j.title} ${j.posted_as || ""} ${j.company}`.toLowerCase().includes(q)) && quickNarrow(j, v))
      into[j.company] = (into[j.company] || 0) + 1;
  if (v.company && !(v.company in into)) into[v.company] = 0;  // the picked one stays listed, to unpick
  return into;
}
let todayJobs = [], todayCanScore = false, drawToday = () => {}, sayToday = () => {};  // sayToday: Pip's line, again

// Today's Roles list: a checkbox per kind of work ([key, label] from the server), with how many of Today's jobs
// name it. Unticking one hides the jobs that are only that kind (see roleShown); the name shows that kind alone,
// and again brings every kind back. Kept in this browser.
function rolesList(kinds, jobs, v, changed) {
  const list = h("div", {});
  const keep = () => { remember("today.roles-off", JSON.stringify([...v.rolesOff])); changed(); };
  // All ticks every kind; None unticks them all (an empty wall), to tick just the ones wanted.
  const tools = h("div", { class: "facet-tools" },
    h("button", { class: "btn ghost", title: "Tick every kind of role", onclick: () => { v.rolesOff = new Set(); keep(); } }, "All"),
    h("button", { class: "btn ghost", title: "Untick every kind of role, then tick the ones you want",
      onclick: () => { v.rolesOff = new Set(kinds.map(([k]) => k)); keep(); } }, "None"));
  const el = h("div", {}, tools, list);
  const draw = () => {
    const n = Object.fromEntries(kinds.map(([k]) => [k, jobs.filter(j => (j.roles || []).includes(k)).length]));
    const only = k => v.rolesOff.size === kinds.length - 1 && !v.rolesOff.has(k);
    fill(list, kinds.filter(([k]) => n[k]).map(([k, label]) => {
      const box = h("input", { type: "checkbox", "aria-label": `Show ${label} jobs`,
        title: v.rolesOff.has(k) ? `Tick to show ${label} jobs` : `Untick to hide jobs that are only ${label}` });
      box.checked = !v.rolesOff.has(k);
      box.onchange = () => { box.checked ? v.rolesOff.delete(k) : v.rolesOff.add(k); keep(); };
      return h("div", { class: "facet row" + (only(k) ? " on" : "") + (v.rolesOff.has(k) ? " off" : "") }, box,
        h("button", { class: "fname", title: only(k) ? "Show every kind again" : `Only ${label} jobs`, onclick: () => {
          v.rolesOff = only(k) ? new Set() : new Set(kinds.map(([x]) => x).filter(x => x !== k)); keep();
        } }, label),
        h("span", { class: "c" }, n[k]));
    }));
  };
  draw();
  el.redraw = draw;
  return el;
}

// The checkboxes in Today's Companies list are a view: unticking one hides its cards from Today and nothing else. Its
// board is still read and its jobs scored, notified and in digests; "Leave out companies" in Settings
// (filters.exclude_companies) is the rule for a company never wanted. Ticking it again shows them, each change with
// Undo. The unticked names are kept in this browser, as the Roles ticks are: a tick never writes the watchlist.
let settingsSaves = Promise.resolve();  // the page's own watchlist saves, one at a time
const sameName = (a, b) => a.toLowerCase() === b.toLowerCase();
let hiddenNames = null;  // read once; held here too, so a browser that keeps nothing has them until the page is reloaded
function keptHidden() {
  try {
    const kept = JSON.parse(remembered("today.hidden", "[]"));
    return Array.isArray(kept) ? kept.filter(n => typeof n === "string") : [];
  } catch { return []; }
}
const viewHidden = () => hiddenNames ??= keptHidden();
function keepHidden(names, hide) {
  hiddenNames = [...viewHidden().filter(n => !names.some(m => sameName(m, n))), ...(hide ? names : [])];
  remember("today.hidden", JSON.stringify(hiddenNames));
}
// A list an earlier jobwatch saved in the watchlist (display.today_hidden) moves to this browser, and the key goes
// from the watchlist, only once the browser has kept it. A list taken over before isn't taken again: a removal that
// failed doesn't hide a company that has been ticked back since.
function adoptSavedHidden() {
  const saved = (settings.display || {}).today_hidden;
  if (!saved?.length) return;
  const list = JSON.stringify(saved);
  if (remembered("today.hidden-from-watchlist", "") !== list) {
    keepHidden(saved, true);
    if (JSON.stringify(keptHidden()) !== JSON.stringify(viewHidden())) return;  // not kept: it stays in the watchlist
    remember("today.hidden-from-watchlist", list);
  }
  const display = merged(settings.display, { today_hidden: [] });
  settings.display = display;
  settingsSaves = settingsSaves.then(() => api("/api/settings", { display }))
    .catch(() => { settings.display = { ...settings.display, today_hidden: saved }; });  // tried again next visit
}
// What Today's list asks for: the unticked companies' jobs aren't shown, so the server leaves them new to you. (As many
// names as fit a request line.)
function unseenQuery() {
  let q = "";
  for (const name of viewHidden()) {
    const next = `${q}&hidden=${encodeURIComponent(name)}`;
    if (next.length > 60000) break;
    q = next;
  }
  return q;
}
// [the jobs Today shows, the ones set aside because their company is unticked]
function splitHidden(jobs) {
  const gone = new Set(viewHidden().map(n => n.toLowerCase())), shown = [], aside = [];
  for (const j of jobs) (gone.has((j.company || "").toLowerCase()) ? aside : shown).push(j);
  return [shown, aside];
}
const companiesWord = names => names.length === 1 ? names[0] : `${names.length} companies`;
// Hides `names` from Today (hide) or shows them again, at once (the page keeps every job: nothing to fetch).
function changeViewHidden(names, hide) {
  keepHidden(names, hide);
  if (tab === "today") drawToday({ keepStaying: true });
}
// Over Today's cards while any company is unticked: which, how many jobs that keeps off the page, and all of them back.
function viewHiddenNote(names, n) {
  if (!names.length) return null;
  return h("div", { class: "view-hidden", role: "status" }, h("span", { class: "vh-eye", "aria-hidden": "true" }, "🙈"),
    h("span", { class: "vh-say", title: names.join(", ") },
      h("b", {}, `${companiesWord(names)} ${names.length === 1 ? "is" : "are"} hidden from this view`),
      n ? ` · ${n} job${n === 1 ? "" : "s"} not shown` : "",
      h("span", { class: "small muted" }, " Still checked, scored and in your digests.")),
    h("button", { class: "btn", onclick: () => showCompanies(names) }, "Show all"));
}
function hideCompany(name) {
  if (todayView.company === name) todayView.company = "";
  changeViewHidden([name], true);
  toast(`🙈 Hid ${name} from Today: it waits unticked at the bottom of Companies.`, () => changeViewHidden([name], false));
}
function hideCompanies(names) {
  if (names.includes(todayView.company)) todayView.company = "";
  const added = names.filter(n => !viewHidden().some(m => sameName(m, n)));
  changeViewHidden(names, true);
  toast(`🙈 Hid ${names.length} compan${names.length === 1 ? "y" : "ies"} from Today: tick the ones you want back.`,
    () => changeViewHidden(added, false));
}
function showCompanies(names) {
  changeViewHidden(names, false);
  toast(`👀 ${names.length} compan${names.length === 1 ? "y is" : "ies are"} back on Today.`, () => changeViewHidden(names, true), "win");
}
function showCompany(name) {
  changeViewHidden([name], false);
  toast(`👀 ${name}'s jobs are back on Today.`, () => changeViewHidden([name], true), "win");
}

// Today opens on its head, its filters and placeholders, and fills in as three calls come back, none waiting for another:
// the matching jobs themselves (the quick one), what takes longer to work out for each (pay, advice, worth it, why it
// has no score) and what the filters hide (a hint, not the page). A part that can't come says so where it goes.
async function renderToday() {
  stayClear(STAYING, staying.keep);  // opening Today (again) is a refresh: the cards kept after a score go
  if (!settings.companies.length) return renderWelcome();
  adoptSavedHidden();
  const ctx = loadCtx();
  const listPath = "/api/digest?part=list", extraPath = "/api/digest?part=extra";
  let built = null, extra = null, hidden = null;  // built: what the page drawn from the list answers to (see drawTodayPage)
  const pip = todayHead();  // one header for the visit: Pip's line follows what the page learns
  const barHost = h("div", {}, filterBar(null));
  // With nothing kept from an earlier visit there is nothing to look at until the list lands: a loading panel keeps
  // the wait company (its time is kept for the next visit's estimate). A revisit draws the last list at once.
  const wait = ctx.wait("Getting today's jobs ready", { kind: "today", path: listPath, expected: WAIT_DEFAULT_S });
  wait?.parts(2);  // the list, then the pay and advice: the bar moves as each lands
  // (the brief opens under the buttons that play it, so they stay where they were pressed)
  const waitingRow = () => h("div", { class: "status-row" }, todayActs(false));
  const listHost = h("div", {}, waitingRow(), briefBox(), skelCards(6)), extraNote = h("div");
  // (the loading panel is above the layout, not in the list: on a narrow screen the side column's placeholders come
  // first, and the panel would sit below the fold)
  const place = ctx.shell(pip.el, barHost, wait?.node, layout([skelHero(5), skelPanel(), skelPanel(), skelPanel()], [extraNote, listHost]));
  // The panel goes as soon as the cards are drawn: the list draws them (each holding the place of its pay and advice) and
  // the second call fills those in behind the panel's back. It waits for the second call only when what is shown needs it
  // (Top pay or Worth it as the order, or a pay chip on: until then the list is placeholders), and goes at once when the
  // list can't come (nothing more is on its way).
  const stages = { list: false, extra: false, failed: false };
  const stageDone = (name, ok = true) => {
    stages[name] = true; stages.failed ||= !ok;
    if (ok) wait?.part();
    if (stages.list && (stages.extra || !built.needsExtra())) { wait?.finish(!stages.failed); ctx.drawn(); }
  };
  const onList = d => { place(); built = drawTodayPage(d, { extra, hidden, bar: barHost, note: extraNote, wait: wait?.node, pip }); };
  const loadExtra = () => {
    fill(extraNote, null);
    return ctx.swr(extraPath, x => { extra = x.jobs; built?.setExtra(extra); }).then(() => stageDone("extra"), e => {  // ({jobs: {key: its extra}})
      if (!isAbort(e)) { fill(extraNote, partError(e, loadExtra, "each job's pay and advice")); built?.setExtraFailed(); }
      stageDone("extra", false);
    });
  };
  await Promise.all([
    ctx.swr(listPath, onList, listPath + unseenQuery()).then(() => stageDone("list"), e => {
      wait?.finish(false);
      if (isAbort(e)) throw e;
      place();
      pip.say({ phase: "failed" });
      fill(listHost, waitingRow(), briefBox(), partError(e, () => render(), "today's jobs"));
    }),
    loadExtra(),
    // What the filters hide: a hint, so Today opens without it if it can't be counted.
    ctx.swr("/api/hidden", x => { hidden = x; built?.setHidden(x); }).catch(e => { if (isAbort(e)) throw e; }),
  ]);
}

function drawTodayPage(d, state) {
  const addArea = h("div", {});  // the Add a job form, opened from the button beside Play brief
  let hidden = state.hidden, extraObj = state.extra, extraFailed = false;  // extraObj: the rest of each job's data, once it has come
  // (until it has, a card holds the places of its pay and advice: extraPending, see jobCard)
  const merge = ({ extraPending, ...j }) => extraObj ? (extraObj[j.key] ? { ...j, ...extraObj[j.key] } : j)
    : extraFailed ? j : { ...j, extraPending: true };
  // Top pay and Worth it (as the order) and a pay chip need what the second call brings: until it's here the list is placeholders
  const needsExtra = () => !extraObj && (v.pay || v.sort === "pay" || v.sort === "worth");
  // The jobs of companies unticked in the Companies list are set aside, not dropped: ticking one shows its cards at once,
  // each back in its place in the server's order. listed: the jobs the page counts (the ones not set aside).
  const place = new Map(d.jobs.map((j, i) => [j.key, i]));
  const hiddenSig = () => viewHidden().join("\n");
  let aside = [], listed = [], splitFor = hiddenSig();
  const applyHidden = () => {
    [todayJobs, aside] = splitHidden([...todayJobs, ...aside].sort((a, b) => place.get(a.key) - place.get(b.key)));
    [listed] = splitHidden(d.jobs);
  };
  todayJobs = d.jobs.map(merge);
  applyHidden();
  state.pip.matching(listed.length);
  todayCanScore = d.can_score;
  if (!todayView.seeded) {  // the chips Today opens on (display.today_defaults), once; Any is a click away
    todayView.seeded = true;
    Object.assign(todayView, { fit: (d.defaults || {}).fit || 0, pay: (d.defaults || {}).pay || 0,
      posted: postedStart((d.defaults || {}).posted || 0) });
  }
  const postedDefault = (d.defaults || {}).posted || 0;
  const out = Object.values(d.rejected).reduce((a, b) => a + b, 0);
  const drawTiles = () => {
    const fresh = listed.filter(j => j.status === "new").length, strong = listed.filter(j => j.fit && j.fit.score >= 75).length;
    const picks = d.picks && listed.length > d.picks ? d.picks : 0;  // Today's picks lead when there are more matches
    return hero([picks ? [picks, "picks for today", "lead wide"] : null, [listed.length, picks ? "matching" : "matching jobs", picks ? "" : "lead"],
      [fresh, "new since last look"], [strong, "strong fits (75+)", strong ? "good" : ""], [out, "hidden by filters"]].filter(Boolean));
  };
  let tiles = null;
  const byCompany = companyCounts(todayJobs, todayView);
  const v = todayView;
  const list = h("div", { class: "cards grid-cards" }), showing = h("div", { class: "showing" }), pager = h("div", {});
  const scoring = h("div", { class: "scoring" }), checked = h("div", { class: "scoring checked" });
  const staleScores = h("div", { class: "scoring stale-scores" }), hiddenNote = h("div", {});
  const search = h("input", { type: "search", placeholder: "Search titles and companies" });
  search.value = v.q;
  search.oninput = () => { v.q = search.value; drawToday(); };
  const companies = facetList(byCompany, () => v.company, name => { v.company = name; drawToday(); }, 12, {
    onhide: hideCompany, onshow: showCompany, onhideall: hideCompanies, onshowall: showCompanies,
    // (the unticked names, each with the jobs ticking it would show under the other filters)
    hidden: () => {
      const n = companyCounts(aside, { ...v, company: "" });
      return Object.fromEntries(viewHidden().map(name =>
        [name, Object.entries(n).reduce((sum, [c, k]) => sum + (sameName(c, name) ? k : 0), 0)]));
    } });
  const narrow = h("div", {});
  // Offered once there is something to choose between: the kinds of source among Today's jobs.
  const sourceFilter = () => {
    const there = SOURCE_KINDS.filter(([k]) => k === v.source || todayJobs.some(j => j.sources?.length && fromSource(j, k)));
    return there.length < 2 && v.source === "any" ? null : [
      h("div", { class: "hint", style: "margin-top:8px", title: "Where jobwatch saw the job: a company's own board, a " +
        "job-alert email, a job list, a link or paste of yours, Hacker News or a VC portfolio board" }, "Source"),
      segmented([["any", "Any"], ...there.map(([k, label]) => [k, label])], v.source, k => { v.source = k; drawToday(); })];
  };
  const drawNarrow = () => fill(narrow,
    h("div", { class: "hint" }, "Where"),
    segmented([["any", "Any"], ["remote", "Remote"], ["onsite", "On-site or hybrid"]], v.where, k => { v.where = k; drawToday(); }),
    h("div", { class: "hint", style: "margin-top:8px", title: "The lowest fit score a scored job may have" }, "Fit score"),
    segmented([[0, "Any"], [60, "60+"], [70, "70+"], [80, "80+"]], v.fit, k => { setFit(v, k); drawNarrow(); drawToday(); }),
    h("div", { class: "hint", style: "margin-top:8px",
      title: "Jobs with no fit score yet (some can't be scored: no posting text): hidden while a fit chip is on (Hide, until you pick Show), or shown after the scored ones" }, "No score yet"),
    segmented([["show", "Show"], ["hide", "Hide"]], v.noScore, k => {
      v.noScore = k;
      if (!v.fit) remember("today.noscore", k);  // with a fit chip on, the choice lasts until the fit changes
      drawToday();
    }),
    h("div", { class: "hint", style: "margin-top:8px",
      title: "The top of the posted range; with no posted pay, the Levels.fyi figure, else the H-1B filings'" }, "Top pay"),
    segmented(payChips(d.pay_floor), v.pay, k => { v.pay = k; drawToday(); }),
    h("div", { class: "hint", style: "margin-top:8px",
      title: "Jobs no source has any pay figure for: hidden while a pay chip is on (Hide, the default), or shown after the ones with a figure (Show)" }, "No pay clue"),
    segmented([["show", "Show"], ["hide", "Hide"]], v.noClue, k => { v.noClue = k; remember("today.noclue", k); drawToday(); }),
    h("div", { class: "hint", style: "margin-top:8px",
      title: "A job with no posting date counts from the day jobwatch first saw it (it can't be newer than that): it shows only while that is within the window" }, "Posted within"),
    segmented(POSTED.some(([n]) => n === v.posted) ? POSTED
      : [...POSTED, [v.posted, `${v.posted}d`]].sort((a, b) => a[0] - b[0]), v.posted, k => setPosted(k, false)),
    sourceFilter());
  const setPosted = (k, redrawChips = true) => {
    v.posted = k; remember("today.posted", k);
    if (redrawChips) drawNarrow();
    drawToday();
  };
  drawNarrow();
  const inRoles = [...todayJobs];  // refilled in place when companies are hidden or shown: the Roles list keeps reading it
  const roles = rolesList(d.role_kinds || [], inRoles, v, () => drawToday());
  // What Pip says in the header: from the cards in view and what the board check, the scorer and the pace last said.
  let inView = [], asPicks = false, pending = null, scorer = d.scoring, checks = d.checked, pace = d.pace, arrived = 0;
  const sayPip = () => {
    if (!list.isConnected) return;  // (a page drawn over this one says its own)
    const there = new Set(todayJobs.map(j => j.key)), shown = inView.filter(j => there.has(j.key));
    state.pip.say({ had: listed.length, total: todayJobs.length, shown: shown.length, picks: asPicks,
      fresh: shown.filter(j => j.status === "new").length, pending, extraFailed, arrived, scoring: scorer,
      checking: checks?.running, checkError: checks?.error, unchecked: !!checks && !checks.at, paceMet: !!pace?.met });
  };
  sayToday = sayPip;
  const clear = () => {
    Object.assign(v, { q: "", company: "", where: "any", source: "any", pay: 0, posted: postedDefault });
    setFit(v, 0);
    remember("today.posted", "");  // forget the choice: back to the watchlist's default
    search.value = ""; drawNarrow(); companies.redraw(); drawToday();
  };

  // A call from a filter, search, sort or page is a refresh: the cards kept after a score go. The page's own draws
  // (drawToday({ keepStaying: true })) leave them be.
  drawToday = ({ keepStaying } = {}) => {
    list.classList.toggle("settled", fadeLate);  // (the cards drawn again for the second call don't rise in again)
    // (the list the server filtered by the saved minimum still has them: they go from it too)
    for (const p of stayClear(STAYING, keepStaying === true))
      if (p.saved) todayJobs = todayJobs.filter(j => j.key !== p.job.key);
    applyHidden();
    for (const [k, p] of STAYING) if (splitHidden([p.job])[1].length) {  // a kept card's company is hidden too
      STAYING.delete(k);
      if (p.saved) aside = aside.filter(j => j.key !== k);
    }
    fill(hiddenNote, viewHiddenNote(viewHidden(), aside.length));
    if (splitFor !== hiddenSig()) {  // a company hidden or shown: what counts the jobs counts them again
      splitFor = hiddenSig();
      state.pip.matching(listed.length);
      const next = drawTiles();
      tiles.replaceWith(next);
      tiles = next;
      inRoles.splice(0, inRoles.length, ...todayJobs);
      drawNarrow();
      watchPay(todayJobs);
    }
    companyCounts(todayJobs, v, byCompany);
    companies.redraw();
    roles.redraw();
    // Top pay and Worth it need what the second call brings (pay, worth): until it's here the list is placeholders
    // rather than a short, wrong one. Nothing else waits for it.
    pending = !needsExtra() ? null : v.sort === "worth" ? "worth" : "pay";
    if (pending) {
      fill(showing, h("span", { class: "muted" }, v.sort === "worth" ? "Working out what each is worth…" : "Looking up pay…"));
      fill(list, [...skelCards(6).children]);
      fill(pager, null);
      sayPip();
      return;
    }
    const q = v.q.trim().toLowerCase();
    const through = (j, posted) => (!q || `${j.title} ${j.posted_as || ""} ${j.company}`.toLowerCase().includes(q)) &&
      (!v.company || j.company === v.company) && quickNarrow(j, { ...v, posted });
    let jobs = todayJobs.filter(j => through(j, v.posted));
    // How many only Posted within hides: every other filter lets them through.
    const older = v.posted ? todayJobs.filter(j => through(j, 0)).length - jobs.length : 0;
    const olderNote = older ? ` (${older} posted over ${dayCount(v.posted)} ago hidden)` : "";
    if (v.sort === "new") jobs = [...jobs].sort((a, b) => (a.age_days ?? 1e4) - (b.age_days ?? 1e4));
    if (v.sort === "pay") jobs = [...jobs].sort((a, b) => (payTop(b) ?? -1) - (payTop(a) ?? -1));
    if (v.sort === "worth") jobs = [...jobs].sort(byWorth);
    jobs = scoredFirst(cluesFirst(focusFirst(jobs, v), v), v);
    if (v.sort === "fit") jobs = skipLast(jobs);
    // a must-have you'd answer No to: after the rest in any sort, and never among the picks
    jobs = [...jobs.filter(j => !j.knockout?.out), ...jobs.filter(j => j.knockout?.out)];
    const leftOut = jobs.filter(j => j.knockout?.out).length;
    const leftNote = leftOut ? `, ${leftOut} left out for a must-have you'd answer No to` : "";
    const lastNote = leftOut ? `, ${leftOut} with a must-have you'd answer No to last` : "";
    const table = jobsView() === "table";  // every match as rows: no picks, no pages
    list.classList.toggle("sheet-host", table);
    list.classList.toggle("grid-cards", !table);
    todayOrder = table ? sheetOrder("today", shownColumns("today", jobColumns("today")), jobs) : jobs;  // what Quick triage goes through
    triageLive?.();
    // Posted within at the watchlist's default isn't narrowing: the picks still lead (a changed one, Any too, is).
    const narrowed = v.q || v.company || v.where !== "any" || v.source !== "any" || v.fit || v.pay ||
      v.posted !== postedDefault;
    // Today's picks: the top few in this order. A search, company or quick narrowing looks through every match.
    const top = !table && d.picks && jobs.length > d.picks;
    asPicks = !!(top && !narrowed && !v.all);
    inView = asPicks ? stayInsert(spreadPicks(jobs.filter(j => !j.knockout?.out), d.picks), STAYING) : jobs;
    if (asPicks) {
      fill(showing, `Today's ${d.picks} picks, ${SORTED[v.sort]}, of ${jobs.length} matching jobs${leftNote}${olderNote}`);
      fill(list, inView.map((j, i) => todayCard(j, d.can_score, i)));
      fill(pager, h("div", { class: "more-all" }, h("button", { class: "btn", onclick: () => { v.all = true; drawToday(); } },
        `Show all ${jobs.length} matching jobs`)));
      sayPip();
      return;
    }
    const pg = table ? { items: jobs, range: null, nav: null } : paged(jobs, v, JSON.stringify([v.q, v.company, v.where, v.source,
      v.fit, v.pay, v.posted, v.sort, v.noClue, v.noScore, [...v.rolesOff]]), drawToday);
    const back = top && !narrowed ? h("button", { class: "btn ghost", onclick: () => {
      v.all = false; drawToday(); scrollTo({ top: 0, behavior: REDUCED ? "auto" : "smooth" }); } }, `Back to today's ${d.picks} picks`) : null;
    fill(showing, (pg.range ? `Showing ${pg.range}` + (narrowed ? ` (${todayJobs.length} in all)` : "")
      : `Showing ${jobs.length} of ${todayJobs.length}`) + lastNote + olderNote,
      narrowed ? h("button", { class: "btn ghost", onclick: clear }, "Clear filters") : back);
    // Posted within hides everything left: say so, with the way to widen it (14 days, or any age).
    const widen = !jobs.length && older ? [
      v.posted < 14 ? h("button", { class: "btn", onclick: () => setPosted(14) }, "Widen to 14 days") : null,
      h("button", { class: "btn ghost", onclick: () => setPosted(0) }, "Show any age")] : null;
    const shown = stayInsert(pg.items, STAYING);  // the cards kept after a score, back where they stood
    // Nothing matches, mostly for its title: a first search's titles are often too specific to be in a board's ("Backend
    // Engineer" finds "Software Engineer, Backend", not "Backend Developer"), and the general advice doesn't say which
    // filter to loosen.
    const byTitle = !todayJobs.length && !aside.length && hidden?.by?.title && hidden.by.title * 2 >= hidden.total ? hidden.by.title : 0;
    fill(list, shown.length ? table ? jobSheet("today", shown, () => drawToday({ keepStaying: true }), () => [...todayJobs, ...[...STAYING.values()].map(p => p.job)])
        : shown.map((j, i) => todayCard(j, d.can_score, i))
      : !jobs.length && aside.some(j => through(j, v.posted)) ? emptyState("Every job that matches is at a company you've hidden from this view.",
          h("div", { class: "row", style: "justify-content:center;margin-top:10px" },
            h("button", { class: "btn", onclick: () => showCompanies(viewHidden()) }, "Show them all")))
      : byTitle ? emptyState(`None of the ${byTitle.toLocaleString()} role${byTitle === 1 ? "" : "s"} at your companies has one of your job titles in its own. ` +
          "A title has to hold every word of yours, in any order: “Backend Engineer” finds “Software Engineer, Backend”, not “Backend Developer”. Fewer words (“Backend”) find more.",
          h("div", { class: "row", style: "justify-content:center;margin-top:10px" },
            h("button", { class: "btn", onclick: () => openFilters("titles") }, "Change your titles"),
            h("button", { class: "btn ghost", onclick: () => openHidden("title") }, `See the ${byTitle.toLocaleString()} titles`)))
      : emptyState(!jobs.length && older
        ? `Nothing posted in the last ${dayCount(v.posted)} matches your filters, and ${older} older posting${older === 1 ? " is" : "s are"} hidden by Posted within. Widen it to 14 days or Any to see ${older === 1 ? "it" : "them"}.`
        : todayJobs.length ? "No jobs match these filters. Loosen one and see what turns up."
        : "Nothing to review right now. Press “Check for new jobs”, or loosen your filters (the Filters button above): new roles open every day.",
        widen || (v.q.trim() ? elsewhere(v.q) : null)));
    fill(pager, pg.nav);
    sayPip();
  };

  fill(state.bar, filterBar(hidden));
  tiles = drawTiles();
  put(
    state.pip.el,
    state.bar,
    state.wait,  // (the loading panel, if the page has one: it floats over the cards until their last part is drawn)
    layout([
      tiles,
      panel(null, search, h("div", { style: "margin-top:10px" },
        segmented([["fit", "Best fit"], ["new", "Newest"], ["pay", "Top pay"], ["worth", "Worth it"]], v.sort,
          k => { v.sort = k; remember("today.sort", k); remember("sheet.sort.today", ""); drawToday(); }))),
      panel("Narrow down", narrow),
      // the kinds are kinds of tech work: where no job is any of them (a nurse's), there is nothing to tick
      (d.role_kinds || []).length && (v.rolesOff.size || d.jobs.some(j => (j.roles || []).some(r => r !== "other")))
        ? panel("Roles", roles) : null,
      panel("Companies", companies),
      toWatchPanel(),
    ], [state.note, h("div", { class: "status-row" }, paceLine(h("div", { class: "pace" }), d.pace, p => { pace = p; sayPip(); }), autoReadChip(), checked, scoring, staleScores, showing, listSwitch(() => drawToday({ keepStaying: true })), todayActs(true, () => fill(addArea, addForm(null)))), addArea, briefBox(), hiddenNote, list, pager]));
  drawToday({ keepStaying: true });
  if (d.checked) watchChecked(d.checked, checked, c => {
    checks = c; arrived = c.running ? 0 : newSince(d.checked, c); sayPip();
  });
  if (d.scoring) watchScoring(d.scoring, scoring, s => { scorer = s; sayPip(); });
  watchScoreState(staleScores);
  watchPay(todayJobs);
  return {
    // the second call's answer: each job gets its pay, advice and the rest, in the cards where they stand
    setExtra(x) { extraObj = x; todayJobs = todayJobs.map(merge); aside = aside.map(merge); drawLate(list, () => drawToday({ keepStaying: true })); watchPay(todayJobs); },
    // it can't come: the cards stop holding places for it (what they have stays; the note says what's missing)
    setExtraFailed() { extraFailed = true; todayJobs = todayJobs.map(merge); aside = aside.map(merge); drawLate(list, () => drawToday({ keepStaying: true })); },
    needsExtra,
    // what the filters hide: the filter line and the Companies list know it now
    setHidden(x) { hidden = x; fill(state.bar, filterBar(hidden)); companies.redraw(); if (!todayJobs.length) drawToday(); },
  };
}

// Companies whose jobs come in from alerts (or Add a job, or HN posts) while their board isn't watched: watch one, or
// dismiss it.
// It fills in after Today is drawn: what's known first, then again once any boards not looked for yet are.
function toWatchPanel() {
  const body = h("div", {}), el = panel("Companies to watch", body);
  el.style.display = "none";
  const draw = list => {
    el.style.display = list.length ? "" : "none";
    fill(body, list.map(s => {
      const row = h("div", { class: "to-watch" },
        h("div", { class: "top" }, h("b", {}, s.company),
          h("span", { class: "c", title: `last one ${s.last_seen}` }, `${s.matching_jobs} job${s.matching_jobs === 1 ? "" : "s"}`)),
        h("div", { class: "hint" }, "e.g. " + s.sample_titles.slice(0, 2).join(" · ")),
        h("div", { class: "hint" }, s.board
          ? [link(s.careers, s.board), s.board_found === "name" ? " (found by name: check it's theirs)" : null]
          : s.looked_up ? "I couldn't find its board from its name." : "Looking for its board…"),
        s.board || !s.looked_up ? null : boardWatch(s.company, { label: "Find it from a link", ghost: true,
          onWatched: async () => { try { draw(await load(false)); } catch { /* the next visit will */ } } }),
        h("div", { class: "acts" },
          s.board ? h("button", { class: "btn primary", title: `Watch ${s.board}`, onclick: () => act("add", s, row) }, "Add") : null,
          h("button", { class: "btn ghost", title: "Don't suggest it again", onclick: () => act("dismiss", s, row) }, "Dismiss")),
        h("div", { class: "error small err", role: "alert", hidden: true }));
      return row;
    }));
  };
  const act = async (what, s, row) => {
    for (const b of row.querySelectorAll("button")) b.disabled = true;
    try {
      await api("/api/suggestions/" + what, { company: s.company });
      if (what === "add") {
        settings = await api("/api/settings");
        toast(`Watching ${s.company}. Check to see its roles.`, startCheck, null, "Check now", 8000);
      } else toast(`${s.company} won't be suggested again.`);
      draw(await load(false));
    } catch (e) {
      const err = row.querySelector(".err");  // in the row, until the next try
      err.textContent = e.message; err.hidden = false;
      for (const b of row.querySelectorAll("button")) b.disabled = false;
    }
  };
  const load = async lookup => (await api("/api/suggestions" + (lookup ? "?lookup=1" : ""))).companies;
  (async () => {
    try {
      const list = await load(false);
      draw(list);
      if (list.some(s => !s.looked_up)) draw(await load(true));
    } catch { /* a suggestion, not the page: Today works without it */ }
  })();
  return el;
}

