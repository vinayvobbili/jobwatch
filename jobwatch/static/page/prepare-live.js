"use strict";
// The open Prepare (Review) dialog and changes made elsewhere (a `resume build`, `jobwatch ats`, MCP, the extension).
// refreshLive (shell.js) leaves the page under an open dialog alone, so it tells the dialog instead: the dialog reads
// its job again when the data version moves, or, with something being typed in it, offers "Changed, refresh".
let liveDialog = null;  // the open dialog's watcher, or null

// Watches for `box`, the button going before `before`. busy(): a step is running (it reads again by itself);
// typing(): something typed that a redraw shouldn't move under the person; refresh(): read the job again.
// Returns what to call when the dialog closes.
function watchDialog(box, before, { busy, typing, refresh }) {
  let seen = listVersion;
  const again = h("button", { class: "btn primary prep-changed", type: "button", hidden: true,
    title: "This job was changed elsewhere. Read it again: what you typed stays.",
    onclick: () => { again.hidden = true; box.focus(); refresh(); } }, icon("refresh", 14), "Changed, refresh");
  box.insertBefore(again, before);
  const watcher = { changed(version) {
    if (version === seen || busy()) return;
    seen = version;
    again.hidden = !typing();
    if (again.hidden) refresh();
  } };
  liveDialog = watcher;
  return () => { if (liveDialog === watcher) liveDialog = null; };
}
