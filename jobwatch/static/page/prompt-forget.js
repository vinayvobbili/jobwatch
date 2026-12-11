"use strict";
// The question before a version is removed from a prompt's history (POST /api/prompts/forget): a small dialog on the
// stack that says it can't be undone and that the text leaves the file. o.what is "version 3" or "every old version",
// o.go() does it (a promise) and its error is shown here, inline, in plain words. Esc and a click outside close it,
// Tab stays inside, focus goes back to the button that opened it.
function askForget(o) {
  const opener = document.activeElement;
  const shade = h("div", { class: "overlay rank-shade pe-shade pf-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog pf-dialog", role: "alertdialog", "aria-modal": "true", "aria-label": `Remove ${o.what}`, tabindex: "-1" });
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true);
    if (opener?.isConnected) opener.focus();
  };
  const keys = e => {
    if (topDialog() !== shade) return;
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "Tab") trapTab(box, e);
  };
  const err = h("p", { class: "pe-msg error", role: "alert" });
  const keep = h("button", { class: "btn primary", type: "button", onclick: close }, "Keep it");
  const go = h("button", { class: "btn danger", type: "button" }, icon("trash", 14), "Remove for good");
  go.onclick = async () => {
    go.disabled = keep.disabled = true;
    fill(err, "");
    const kids = [...go.childNodes], stop = buttonBusy(go, "Removing…");
    try { await o.go(); stop(true); close(); }
    catch (e) { stop(true); go.replaceChildren(...kids); fill(err, [icon("alert", 14), " ", e.message]); go.disabled = keep.disabled = false; }
  };
  box.append(
    h("div", { class: "pf-head" }, h("span", { class: "set-orb pf-orb" }, icon("trash", 18)), h("h2", {}, `Remove ${o.what}?`)),
    h("p", {}, o.detail),
    h("p", { class: "pf-warn" }, "This cannot be undone. The text is removed from the history file on your computer, so it can't be restored or compared."),
    err,
    h("div", { class: "pe-actions" }, keep, go));
  shade.append(box);
  document.body.append(shade);
  document.addEventListener("keydown", keys, true);
  keep.focus();
}
