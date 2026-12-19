"use strict";
// "Open in reader" on Settings' page header: the watchlist file's text, read-only, in a large dialog on the stack (the
// same shell as the prompt editor: Esc and the backdrop close it, focus goes back to the button). The text comes from
// GET /api/watchlist/file, which serves only the watchlist itself and hides the value of a secret-looking key.
function watchFileButton() {
  const b = h("button", { class: "btn ghost wf-view", type: "button", title: "Read the watchlist file as text. Read-only: you can't change it here." },
    icon("file", 12), "View");
  b.onclick = () => openWatchFile(b);
  return b;
}

// "Open in editor" opens the file in this computer's own text editor (POST /api/watchlist/open, which takes no path),
// only when the page is served from this computer. The answer, or the reason it failed, stays beside the buttons until
// the next try. "View" is the in-page read-only reader.
const onThisComputer = () => /^(localhost|127\.0\.0\.1|\[::1\]|.*\.localhost)$/.test(location.hostname);
function watchFileTools() {
  const note = h("span", { class: "wf-note small", role: "status", "aria-live": "polite" });
  const say = (words, bad) => { note.textContent = words; note.classList.toggle("error", !!bad); };
  const edit = onThisComputer() ? h("button", { class: "btn ghost wf-open", type: "button",
    title: "Open the watchlist file in your computer's text editor. Changes you save there are used the next time jobwatch checks for jobs; reload Settings to see them here." },
    icon("pencil", 14), "Open in editor") : null;
  if (edit) edit.onclick = async () => {
    say("Opening…");
    try { await api("/api/watchlist/open", {}); say("Opened in your editor"); setTimeout(() => note.isConnected && !note.classList.contains("error") && say(""), 5000); }
    catch (e) { say(e.message, true); }
  };
  return [edit, watchFileButton(), note];
}

// One line, tinted: a comment muted, a key in the accent, the rest as written.
function watchFileLine(text) {
  const m = /^(\s*(?:-\s+)?)([\w.\-"' ]+?)(:)(\s.*|)$/.exec(text);
  if (/^\s*#/.test(text)) return h("span", { class: "wf-c" }, text || " ");
  if (!m) return text || " ";
  return [m[1], h("span", { class: "wf-k" }, m[2]), m[3], m[4] ? h("span", { class: "wf-v" }, m[4]) : ""];
}

function openWatchFile(opener) {
  const shade = h("div", { class: "overlay rank-shade wf-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog rank-dialog wf-dialog", role: "dialog", "aria-modal": "true",
    "aria-label": "Your watchlist file", tabindex: "-1" });
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true);
    // Settings draws its header twice (a shell while it loads, then the page): a View pressed in the shell is gone by
    // now, so focus goes to the View that replaced it rather than to nowhere
    const back = opener?.isConnected ? opener : document.querySelector(".wf-view");
    if (back && back !== document.body) back.focus();
  };
  const keys = e => {
    if (topDialog() !== shade) return;
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "Tab") trapTab(box, e);
  };
  const body = h("div", { class: "wf-body" }, h("div", { class: "muted small" }, busyNote("Loading…")));
  const sub = h("div", { class: "small muted" }, "Read-only: use Open in editor to change it.");
  const copy = h("button", { class: "btn ghost", type: "button", disabled: true, title: "Copy the text shown" }, icon("copy", 14), "Copy");
  box.append(h("div", { class: "rk-head" }, h("span", { class: "rtw-mark wf-mark" }, icon("file", 20)),
      h("div", { class: "rk-title" }, h("h2", {}, "Your watchlist file"), sub), copy, closeButton(close)),
    body);
  document.addEventListener("keydown", keys, true);
  shade.append(box);
  document.body.append(shade);
  box.focus();
  api("/api/watchlist/file").then(r => {
    const rows = r.text.replace(/\n$/, "").split("\n");
    sub.replaceChildren(h("code", {}, r.path), " · read-only",
      ...(r.hidden ? [h("span", { class: "wf-hidden", title: "A value under a key named like a password, token or secret" },
        icon("lock", 12), `${plural(r.hidden, "value")} hidden (••••)`)] : []));
    fill(body, h("ol", { class: "wf-code" }, rows.map(line => h("li", {}, h("code", {}, watchFileLine(line))))));
    copy.disabled = false;
    copy.onclick = async () => {
      try { await navigator.clipboard.writeText(r.text); toast("Copied the watchlist text"); } catch { /* it is on the page to select */ }
    };
  }, e => fill(body, h("p", { class: "small error" }, e.message)));
}
