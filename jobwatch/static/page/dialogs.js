"use strict";
// Stacked dialogs: an overlay dialog is lifted above every one already open as it opens (so a job's details are never behind
// the list they were opened from), its backdrop covers everything below, and only it is live: the mouse can't reach what is
// under it, focus is held inside it (a Tab, or a click on a toast, cannot leave it) and it alone takes Esc; closing it hands
// all of that back to the one below. Dialogs only have to show themselves (display: flex, or be added to the body) and go
// away; this watches for both.
let dialogLevel = 40;  // above the highest z-index the stylesheet gives an overlay
const allDialogs = () => [...document.querySelectorAll(".overlay")];
const openDialogs = () => allDialogs().filter(o => o.style.display === "flex");
const levelOf = o => +o.dataset.level || 0;
const topDialog = () => { syncDialogs(); return openDialogs().reduce((top, o) => !top || levelOf(o) >= levelOf(top) ? o : top, null); };
const watchedDialogs = new WeakSet();
function syncDialogs() {
  const open = openDialogs();
  for (const o of allDialogs()) {
    // one shown or hidden by its style, without leaving the body, is seen too
    if (!watchedDialogs.has(o)) { watchedDialogs.add(o); dialogWatch.observe(o, { attributes: true, attributeFilter: ["style"] }); }
    if (!open.includes(o)) { delete o.dataset.level; o.style.zIndex = ""; }
    else if (!o.dataset.level) { o.dataset.level = String(++dialogLevel); o.style.zIndex = o.dataset.level; }
  }
  // the page behind is locked from the first dialog's opening until the last one closes
  document.documentElement.classList.toggle("dialog-open", open.length > 0);
}
// The wheel over a part of the top dialog that doesn't scroll (its header or footer, or its backdrop) scrolls the
// dialog's own scroll area, the tallest pane in it that scrolls; the page behind never moves (html.dialog-open).
const scrollsY = el => el.scrollHeight > el.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(el).overflowY);
const dialogPane = new WeakMap();
document.addEventListener("wheel", e => {
  const top = !e.ctrlKey && e.deltaY && topDialog();
  if (!top) return;
  for (let el = e.target; el instanceof Element; el = el.parentElement) {
    if (scrollsY(el)) return;  // it scrolls itself
    if (el === top) break;
  }
  let pane = dialogPane.get(top);
  if (!pane || !top.contains(pane) || !scrollsY(pane)) {
    pane = [...top.querySelectorAll("*")].filter(scrollsY).sort((a, b) => b.clientHeight - a.clientHeight)[0];
    if (pane) dialogPane.set(top, pane);
  }
  if (!pane) return;
  pane.scrollTop += e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? pane.clientHeight : 1);
  e.preventDefault();
}, { passive: false });
const dialogWatch = new MutationObserver(syncDialogs);
dialogWatch.observe(document.body, { childList: true });
dialogWatch.observe(document.getElementById("overlay"), { attributes: true, attributeFilter: ["style"] });
document.addEventListener("focusin", e => {
  const top = topDialog(), box = top && top.firstElementChild;
  if (!top || top.contains(e.target) || !box) return;
  if (box.tabIndex < 0 && !box.hasAttribute("tabindex")) box.tabIndex = -1;
  box.focus({ preventScroll: true });
});
document.addEventListener("keydown", e => {
  if (e.key !== "Escape") return;
  const top = topDialog();
  if (top && top.id === "overlay") closeDetails();
  else if (top?.classList.contains("cd-zoom")) pipDock.zoom(false);
  else if (!top) pipDock.close();
});

// -- what you sent: copies of the resume, letter and form answers for an application, kept with the job

const APPLIED = ["applied", "screening", "interviewing", "offer", "rejected", "withdrawn", "closed"];
function hasPackage(p) { return !!p && (p.files.length || p.answers.length || p.note); }
function fmtSize(n) { return n < 1024 ? `${n} B` : n < 1048576 ? `${Math.round(n / 1024)} KB` : `${(n / 1048576).toFixed(1)} MB`; }

// Stored files come back with the token header, so open them from a blob: PDFs and images in a tab, the rest saved.
async function openStored(key, name) {
  try {
    const r = await fetch(`/api/package/file?key=${encodeURIComponent(key)}&name=${encodeURIComponent(name)}`,
      { headers: { "X-Jobwatch-Token": TOKEN } });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || `HTTP ${r.status}`);
    const blob = await r.blob(), url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    if (/^(application\/pdf|image\/|text\/plain)/.test(blob.type)) { a.target = "_blank"; a.rel = "noopener"; }
    else a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  } catch (e) { toast(e.message); }
}

function sentSection(j) {
  const el = h("div", { class: "sent" });
  let pkg = j.package, editing = false;
  const picker = h("input", { type: "file", multiple: true, style: "display:none" });
  const upload = async files => {
    for (const f of files) {
      try { pkg = await api(`/api/package/file?key=${encodeURIComponent(j.key)}&name=${encodeURIComponent(f.name)}`, undefined, f); }
      catch (e) { toast(`${f.name}: ${e.message}`); }
    }
    if (files.length) { toast(`📎 Kept ${files.length === 1 ? files[0].name : files.length + " files"} with this application`); sentChanged = true; draw(); }
  };
  picker.onchange = () => { upload([...picker.files]); picker.value = ""; };
  el.ondragover = e => { e.preventDefault(); el.classList.add("drag"); };
  el.ondragleave = () => el.classList.remove("drag");
  el.ondrop = e => { e.preventDefault(); el.classList.remove("drag"); upload([...e.dataTransfer.files]); };

  const fileChip = f => h("div", { class: "file" },
    h("button", { class: "open", title: `Open ${f.name}`, onclick: () => openStored(j.key, f.name) },
      icon("file", 15), h("b", {}, f.name)),
    f.kind !== "other" ? h("span", { class: "tag " + f.kind }, f.kind) : null,
    h("small", {}, `${fmtSize(f.size)} · ${fmtDay(localDay(f.added))}`),
    h("button", { class: "x", title: "Remove (it's moved aside, not deleted)", "aria-label": `Remove ${f.name}`, onclick: async () => {
      try { pkg = await api("/api/package/remove", { key: j.key, name: f.name }); sentChanged = true; draw(); toast(`Removed ${f.name}`); }
      catch (e) { toast(e.message); }
    } }, icon("x", 13)));

  const editor = () => {
    const rows = h("div", {});
    const row = (qa = {}) => {
      const q = h("input", { type: "text", placeholder: "Question on the form" }); q.value = qa.question || "";
      const a = h("textarea", { placeholder: "What you answered" }); a.value = qa.answer || "";
      const r = h("div", { class: "qa-edit" }, q, a,
        h("button", { class: "icon-btn", title: "Remove", "aria-label": "Remove this answer", onclick: () => r.remove() }, icon("x", 14)));
      r.values = () => ({ question: q.value, answer: a.value });
      return r;
    };
    fill(rows, (pkg.answers.length ? pkg.answers : [{}]).map(row));
    const note = h("textarea", { placeholder: "A cover letter or message you pasted in (optional)", style: "min-height:90px" });
    note.value = pkg.note || "";
    return h("div", {},
      h("label", {}, "Answers you gave ", h("span", { class: "hint" }, "salary expectation, why this company, visa, notice period…")),
      rows,
      h("button", { class: "btn ghost", onclick: () => rows.append(row()) }, icon("plus", 13), "Add a question"),
      h("label", {}, "Cover letter or message"), note,
      h("div", { class: "row actions" },
        h("button", { class: "btn primary", onclick: async () => {
          try {
            pkg = await api("/api/package", { key: j.key, answers: [...rows.children].map(r => r.values()), note: note.value });
            editing = false; sentChanged = true; draw(); toast("Saved what you sent");
            if ((pkg.you_asked || null) !== (j.you_asked || null)) {  // the facts and the Ask chip above say it, in place
              j.you_asked = pkg.you_asked;
              document.querySelector("#dialog .d-facts").replaceWith(detailsFacts(j));
              await refreshPay(j);
            }
          } catch (e) { toast(e.message); }
        } }, "Save"),
        h("button", { class: "btn", onclick: () => { editing = false; draw(); } }, "Cancel")));
  };

  const draw = () => fill(el,
    h("div", { class: "sent-head" },
      h("h4", {}, icon("clip", 15), "What you sent"),
      h("button", { class: "btn ghost", onclick: () => { editing = !editing; draw(); } }, icon("pencil", 13),
        pkg.answers.length || pkg.note ? "Edit answers" : "Add answers")),
    h("div", { class: "files" }, pkg.files.map(fileChip),
      h("button", { class: "drop", onclick: () => picker.click() }, icon("plus", 13),
        pkg.files.length ? "Add a file" : "Drop the resume or cover letter you sent")),
    editing ? editor() : [
      pkg.answers.length ? h("dl", { class: "qa" }, pkg.answers.map(a => h("div", {}, h("dt", {}, a.question), h("dd", {}, a.answer)))) : null,
      pkg.note ? h("dl", { class: "qa" }, h("div", {}, h("dt", {}, "Cover letter or message"), h("dd", {}, pkg.note))) : null],
    pkg.posting_saved ? h("div", { class: "saved-posting" }, `The posting as it read on ${fmtDay(pkg.posting_saved)} is kept too · `,
      h("button", { onclick: () => openStored(j.key, "posting.md") }, "open it")) : null,
    picker);
  draw();
  return el;
}

// -- chat: ask the model from scoring.backend (Claude, or the one on this computer) about the search or one job

