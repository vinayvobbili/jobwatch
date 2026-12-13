"use strict";
// The shell of a one-job-at-a-time view: Quick triage on Today (triage.js) and Quick apply on the Queue
// (quick-apply.js). A large dialog with the progress line at the top, the job in the middle, Pip and the keys on the
// right and the calls at the foot; its keyboard; and the marks it makes, each with Undo.
const deckKbd = k => h("kbd", { class: "tri-kbd" }, k);
const deckKeyed = (b, k) => { b.append(deckKbd(k)); b.setAttribute("aria-keyshortcuts", k); return b; };
// What a view has decided so far. done: job key -> status; log: the calls in order, for Undo ({job, to, from, prev}).
const deckState = () => ({ at: 0, dir: 1, done: new Map(), log: [], busy: false, error: "", marked: false });
// The next job not decided yet, after this one and then from the start; past the end when every one is decided.
function deckNext(st, jobs) {
  const all = [...jobs.keys()];
  return all.slice(st.at + 1).concat(all.slice(0, st.at + 1)).find(i => !st.done.has(jobs[i].key)) ?? jobs.length;
}
// One job marked (/api/mark, the cards' own) and logged for Undo. Answers {entry, warning}, or null with st.error set.
async function deckMark(st, job, to, redraw) {
  const prev = st.done.get(job.key);
  st.busy = true; st.error = "";
  redraw();
  let r;
  try { r = await slowGuard(api("/api/mark", { keys: job.keys || [job.key], status: to })); }
  catch (e) { st.busy = false; st.error = `Not saved: ${e.message}`; return null; }
  st.busy = false; st.marked = true;
  const entry = { job, to, from: prev || job.status, prev };
  st.done.set(job.key, to); st.log.push(entry);
  return { entry, warning: r.warning };
}
// Takes one logged call back. True when the server has it back; a failure is said in a toast and changes nothing.
async function deckUnmark(st, entry, redraw) {
  if (!entry || !st.log.includes(entry) || st.busy) return false;
  st.busy = true;
  try { await slowGuard(api("/api/mark", { keys: entry.job.keys || [entry.job.key], status: entry.from })); }
  catch (e) { st.busy = false; toast(`Not undone: ${e.message}`); redraw(); return false; }
  st.busy = false;
  st.log.splice(st.log.indexOf(entry), 1);
  if (entry.prev) st.done.set(entry.job.key, entry.prev); else st.done.delete(entry.job.key);
  document.getElementById("toast").style.display = "none";  // its Undo is spent
  return true;
}

// name: the dialog's title and label. legend: [[key, what it does]]. tallies: [{cls, icon, title}], the counts at the
// top. keymap(key) answers what a key does (or nothing); U and Cmd/Ctrl+Z are `undo`. `closed` runs after closing.
function openDeck({ name, cls = "", opener, legend: keysListed, tallies, keymap, undo, closed }) {
  const shade = h("div", { class: "overlay tri-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: `dialog tri-dialog ${cls}`.trim(), role: "dialog", "aria-modal": "true", "aria-label": name, tabindex: "-1" });
  const count = h("span", { class: "tri-count" }), fillBar = h("i"), tally = h("div", { class: "tri-tally" });
  const stage = h("div", { class: "tri-stage" }), line = h("div", { class: "tri-line" });
  const acts = h("div", { class: "tri-acts" }), foot = h("div", { class: "tri-foot" });
  const main = h("div", { class: "tri-main" }, stage, acts);
  const pip = pipButton("ready", 128, PIP_HEAD_BOX), say = h("div", { class: "tri-say", role: "status" }, line);
  const legend = h("div", { class: "tri-keys", "aria-label": "Keys" },
    keysListed.map(([k, w]) => h("div", { "data-k": k.toLowerCase() }, deckKbd(k), h("span", {}, w))));
  box.append(
    h("div", { class: "tri-head" }, h("h2", {}, icon("zap", 18), name), count,
      h("div", { class: "tri-bar", "aria-hidden": "true" }, fillBar), tally, closeButton(close)),
    h("div", { class: "tri-body" }, main, h("aside", { class: "tri-side" }, h("div", { class: "tri-pip" }, say, pip), legend)),
    foot);
  shade.append(box);

  const keys = e => {
    if (topDialog() !== shade) return;  // a dialog over it (Details, Prepare, a hold) has the keys
    if (e.key === "Tab") { trapTab(box, e); return; }
    if (e.key === "Escape") { e.preventDefault(); e.stopImmediatePropagation(); close(); return; }
    if (e.target.closest?.("input, textarea, select, [contenteditable]") || e.altKey) return;
    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key, mod = e.metaKey || e.ctrlKey;
    if (mod && k !== "z") return;
    const act = mod ? undo : k === "u" ? undo : keymap(k);
    if (!act) return;
    e.preventDefault(); e.stopPropagation();
    if (!e.repeat || k.startsWith("Arrow")) act();  // a held letter makes one call; a held arrow keeps stepping
  };
  function close() {
    document.removeEventListener("keydown", keys, true);
    shade.remove();
    if (opener?.isConnected) opener.focus();
    closed?.();
  }
  return {
    shade, box, stage, acts, main, foot, pip, legend, close,
    get open() { return shade.isConnected; },
    mount() {
      document.body.append(shade);
      box.focus();
      document.addEventListener("keydown", keys, true);
    },
    talk([mood, words]) {
      if (pip.firstElementChild.dataset.anchor !== mood) { pip.firstElementChild.replaceWith(pipArt(mood, 128, PIP_HEAD_BOX)); pipDress(pip); }
      line.textContent = words;
      bump(say);
    },
    // "3 of 12", the bar filled by what is decided, and the counts
    progress(at, total, decided, counts) {
      count.textContent = `${Math.min(at + 1, total)} of ${total}`;
      fillBar.style.width = `${total ? Math.round(decided / total * 100) : 100}%`;
      fill(tally, tallies.map((t, i) => h("span", { class: t.cls, title: t.title }, icon(t.icon, 13), counts[i])));
    },
    show(view, moved, dir) {
      if (moved) view.classList.add(dir < 0 ? "from-left" : "from-right");
      fill(stage, view);
    },
  };
}
