"use strict";
// One prompt in a large dialog on the stack: its text to edit on the left; on the right what stays fixed, the data it
// fills in, and its versions (GET /api/prompts/history) with a diff of any two (GET /api/prompts/diff) and Restore.
// Save, Restore and Reset each keep a version (POST /api/prompts/save|restore|reset), so every change has a way back.
// Esc and the backdrop close it (asking first when there are unsaved changes), focus goes back to the tile, and the
// arrow buttons (or the arrow keys outside the text) step through the prompts ("3 of 34").
function openPromptEditor(name, latest, reload, opener) {
  const shade = h("div", { class: "overlay rank-shade pe-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog rank-dialog pe-dialog", role: "dialog", "aria-modal": "true", "aria-label": "Prompt", tabindex: "-1" });
  let at = latest().prompts.findIndex(p => p.name === name), view = null;
  const close = () => {
    if (view && view.dirty() && !confirm("Close without saving your changes to this prompt?")) return;
    shade.remove(); document.removeEventListener("keydown", keys, true);
    // A save redraws the tiles, so the tile that opened it may be gone: focus its new copy.
    const back = opener?.isConnected ? opener : document.querySelector(`.pr-tile[data-prompt="${opener?.dataset.prompt}"]`);
    back?.focus();
  };
  const show = i => {
    if (view && view.dirty() && !confirm("Leave without saving your changes to this prompt?")) return;
    const list = latest().prompts;
    at = (i + list.length) % list.length;
    view = promptView(list[at], { at, total: list.length, step: d => show(at + d), close, saved: reload });
    fill(box, view.el);
    box.setAttribute("aria-label", `Prompt: ${list[at].title}`);
    view.text.focus({ preventScroll: true });
  };
  const keys = e => {
    if (topDialog() !== shade) return;
    const typing = e.target.closest?.("textarea, input, select");
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "Tab") trapTab(box, e);
    else if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && !typing) { e.preventDefault(); show(at + (e.key === "ArrowLeft" ? -1 : 1)); }
    else if (e.key === "s" && (e.metaKey || e.ctrlKey) && view) { e.preventDefault(); view.save(); }
  };
  document.addEventListener("keydown", keys, true);
  shade.append(box);
  document.body.append(shade);
  show(at);
}

function promptView(p, nav) {
  const text = h("textarea", { class: "pe-text", spellcheck: "false", "aria-label": `${p.title} prompt` });
  text.value = p.text;
  const msg = h("p", { class: "pe-msg", role: "status", "aria-live": "polite" });
  const say = (words, tone = "") => { msg.className = "pe-msg" + (tone ? " " + tone : ""); fill(msg, words); };
  const save = h("button", { class: "btn primary", type: "button" }, icon("check", 14), "Save");
  const reset = h("button", { class: "btn ghost", type: "button", title: "Go back to jobwatch's own text (kept as a version, so you can restore yours)" },
    icon("refresh", 14), "Reset to built-in");
  const dirty = () => text.value.trimEnd() !== p.text.trimEnd();
  const sync = () => { save.disabled = !dirty(); reset.disabled = !p.edited && !dirty(); };
  text.addEventListener("input", () => { sync(); if (msg.classList.contains("error")) say(""); });
  const history = h("div", { class: "pe-hist" }, busyNote("Loading versions…"));
  const done = (r, words) => {
    p = r.prompt;
    text.value = p.text;
    sync();
    const rescored = p.home === "scoring.prompts" ? " Today's jobs are scored again with it." : "";
    say(r.changed ? [icon("check", 14), " ", words(r.version), rescored] : "Nothing changed.", r.changed ? "good" : "");
    nav.saved();
    loadHistory();
  };
  const act = async (btn, path, body, words) => {
    const kids = [...btn.childNodes];
    btn.disabled = true;
    const stop = buttonBusy(btn, btn.textContent.trim() + "…");
    try { done(await api(path, { name: p.name, ...body }), words); }
    catch (e) { say([icon("alert", 14), " ", e.message], "error"); }
    finally { stop(true); btn.replaceChildren(...kids); btn.disabled = false; sync(); }
  };
  const doSave = () => { if (dirty()) act(save, "/api/prompts/save", { text: text.value }, v => `Saved as version ${v}.`); };
  save.onclick = doSave;
  reset.onclick = () => act(reset, "/api/prompts/reset", {}, v => `Back to the built-in prompt (version ${v}). Restore an older version to undo.`);
  const restore = (v, btn) => act(btn, "/api/prompts/restore", { version: v }, n => `Version ${v} is back in use, as version ${n}.`);
  // Removing versions is asked first (prompt-forget.js); the text in use is not touched, only the history file.
  const forget = (what, detail, body) => askForget({ what, detail, go: async () => {
    const r = await api("/api/prompts/forget", { name: p.name, ...body });
    p = r.prompt;
    say([icon("check", 14), " ", r.removed.length === 1 ? `Version ${r.removed[0]} is removed for good.` : `${r.removed.length} old versions are removed for good.`], "good");
    nav.saved();
    loadHistory();
  } });
  const forgetOne = v => forget(`version ${v}`, `Version ${v} of the ${p.title} prompt is taken out of its history. Your other versions keep their numbers.`, { version: v });
  const forgetOld = () => forget("every old version", "Every version except the one in use is taken out of this prompt's history. The prompt in use is not changed.", { old: true });
  const loadHistory = () => api(`/api/prompts/history?name=${encodeURIComponent(p.name)}`)
    .then(r => fill(history, promptHistory(p, r.versions, restore, { one: forgetOne, old: forgetOld })), e => fill(history, h("p", { class: "small error" }, e.message)));
  sync();
  loadHistory();
  const el = h("div", { class: "pe-wrap" },
    h("div", { class: "rk-head" }, h("span", { class: "set-orb pe-orb" }, icon("pencil", 19)),
      h("div", { class: "rk-title" }, h("h2", {}, p.title, " ", h("code", { class: "pe-name" }, p.name)),
        h("div", { class: "small muted" }, p.about)),
      h("div", { class: "rk-step" },
        h("button", { class: "btn ghost rk-arrow", type: "button", title: "The prompt before (←)", "aria-label": "Previous prompt", onclick: () => nav.step(-1) }, "‹"),
        h("span", { class: "rk-count" }, `${nav.at + 1} of ${nav.total}`),
        h("button", { class: "btn ghost rk-arrow", type: "button", title: "The next prompt (→)", "aria-label": "Next prompt", onclick: () => nav.step(1) }, "›")),
      closeButton(nav.close)),
    h("div", { class: "pe-body" },
      h("div", { class: "pe-left" },
        p.problem ? h("p", { class: "pe-msg error" }, icon("alert", 14), " ", p.problem) : null,
        p.source === "watchlist" ? h("p", { class: "small muted" }, icon("info", 13),
          " This edit is in your watchlist. Saving here keeps it as version 1 and moves the prompt to the prompts folder.") : null,
        p.home === "scoring.prompts" ? h("p", { class: "small muted" }, icon("gauge", 13), " Fit scores are kept per prompt: a change ",
          "sets the current scores aside and scores Today's jobs again; putting the prompt back brings those scores back.") : null,
        text, msg,
        h("div", { class: "pe-actions" }, save, reset, h("span", { class: "small muted" }, "⌘S saves · every save is a version"))),
      h("div", { class: "pe-right" }, promptFixed(p), h("section", { class: "rk-card" }, h("h3", { class: "rk-h" }, "Versions"), history))));
  return { el, text, dirty, save: doSave };
}

// What an edit can't change: the fixed parts it must keep a place for, what is always sent with it, and the data.
function promptFixed(p) {
  const keep = [...p.placeholders.map(x => [x, "the data goes here"]), ...p.fixed.map(f => [f.name, "fixed text, below"])];
  return h("section", { class: "rk-card pe-fixed" },
    h("h3", { class: "rk-h" }, icon("lock", 12), " Stays fixed"),
    keep.length ? h("p", { class: "small" }, "Keep every one of these, anywhere in the text: ",
      keep.map(([x, why], i) => [i ? " " : "", h("code", { class: "pe-ph", title: why }, `{${x}}`)])) : null,
    p.optional.length ? h("p", { class: "small muted" }, "May also use: ", p.optional.map(x => h("code", { class: "pe-ph opt" }, `{${x}}`))) : null,
    p.keys.length ? h("p", { class: "small" }, "One line for each: ", p.keys.map((k, i) => [i ? ", " : "", h("code", {}, k)]), ".") : null,
    p.fixed.map(f => h("div", { class: "pe-block" }, h("div", { class: "pe-bh" }, h("code", {}, `{${f.name}}`), h("span", {}, f.why)),
      h("pre", {}, f.text))),
    p.added.length ? h("div", { class: "pe-block" }, h("div", { class: "pe-bh" }, h("b", {}, "Always sent after it"),
      h("span", {}, "added back even if your text leaves it out")), h("pre", {}, p.added.join("\n"))) : null,
    p.request ? h("div", { class: "pe-block" }, h("div", { class: "pe-bh" }, h("b", {}, "The request sent with it")), h("pre", {}, p.request)) : null,
    !keep.length && !p.added.length && !p.request && !p.keys.length ? h("p", { class: "small muted" }, "Nothing: all of it is yours to change.") : null);
}

// The versions, newest first, each with Compare (against the one in use) and Restore; and a diff of any two.
function promptHistory(p, versions, restore, forget) {
  const out = h("div", { class: "pe-diff-out" });
  const opts = [["default", "built-in"], ...versions.map(v => [String(v.v), `v${v.v}`]), ["current", "in use now"]];
  const pick = val => { const s = h("select", { "aria-label": "Version" }, opts.map(([v, label]) => h("option", { value: v }, label))); s.value = val; return s; };
  // The version before the latest (the latest is usually the text in use), so "Show changes" shows the last edit.
  const a = pick(versions.length > 1 ? String(versions[versions.length - 2].v) : "default"), b = pick("current");
  const compare = (x, y) => {
    a.value = x; b.value = y;
    fill(out, busyNote("Comparing…"));
    api(`/api/prompts/diff?name=${encodeURIComponent(p.name)}&a=${x}&b=${y}`)
      .then(r => fill(out, promptDiff(r.lines)), e => fill(out, h("p", { class: "small error" }, e.message)));
  };
  const when = at => { const d = new Date(at); return isNaN(d) ? at : d.toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }); };
  const ACTION = { save: "saved", restore: "restored", reset: "reset to built-in", "from the watchlist": "from the watchlist" };
  const newest = versions.length ? versions[versions.length - 1].v : 0;
  return h("div", {},
    versions.length > 1 ? h("div", { class: "pe-forget-all" },
      h("button", { class: "btn ghost danger", type: "button", title: "Take every version but the one in use out of the history file, for good",
        onclick: forget.old }, icon("trash", 13), "Clear old versions")) : null,
    versions.length ? h("ol", { class: "pe-versions", reversed: true }, [...versions].reverse().map(v => h("li", {},
      h("b", {}, `v${v.v}`), h("span", { class: "pe-act" }, ACTION[v.action] || v.action, v.from ? ` (from v${v.from})` : ""),
      h("span", { class: "muted small pe-when" }, when(v.at)),
      h("span", { class: "pe-vbtns" },
        h("button", { class: "btn ghost", type: "button", title: `What changed between v${v.v} and the prompt in use`, onclick: () => compare(String(v.v), "current") }, "Compare"),
        h("button", { class: "btn ghost", type: "button", title: `Put v${v.v} back in use (kept as a new version)`, onclick: e => restore(v.v, e.currentTarget) }, "Restore"),
        h("button", { class: "btn ghost danger pe-del", type: "button", "aria-label": `Remove version ${v.v}`, disabled: v.v === newest,
          title: v.v === newest ? "This is the version in use. Restore another version or reset first, then remove it."
            : `Remove v${v.v} from the history for good`, onclick: () => forget.one(v.v) }, icon("trash", 13))))))
      : h("p", { class: "small muted" }, p.source === "watchlist" ? "No versions yet: the first save keeps your watchlist's edit as version 1."
        : "No versions yet: this is jobwatch's built-in prompt. Your first save is version 1."),
    h("div", { class: "pe-compare" }, "Compare", a, "with", b,
      h("button", { class: "btn", type: "button", onclick: () => compare(a.value, b.value) }, icon("layers", 13), "Show changes")),
    out);
}

function promptDiff(lines) {
  if (!lines.length) return h("p", { class: "small muted" }, "The two are the same.");
  return h("pre", { class: "pe-diff" }, lines.slice(2).map(l => h("span", {
    class: l.startsWith("+") ? "add" : l.startsWith("-") ? "del" : l.startsWith("@@") ? "hunk" : "" }, l + "\n")));
}
