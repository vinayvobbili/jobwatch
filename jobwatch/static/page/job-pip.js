"use strict";
// Pip in a job's dialog: the page's own round Ask button (copied, so the same face and look), at the dialog's bottom
// right corner. It opens that job's chat in a panel sliding in from the right (the same chat as before: chatBox, with
// the job's key). Closed each time a job opens; never remembered. Esc or the button closes the panel first.
let jobPipPanel = null;

function jobPipOpen(on) {
  if (!jobPipPanel) return;
  jobPipPanel.classList.toggle("open", on);
  jobPipPanel.inert = !on;
  const fab = jobPipPanel.parentElement.querySelector(".jd-pip-fab");
  fab?.setAttribute("aria-expanded", String(on));
  if (on) jobPipPanel.querySelector("textarea")?.focus({ preventScroll: true }); else fab?.focus({ preventScroll: true });
}

// The dock for a job's dialog: a zero-height sticky row at the end of the dialog, so the button rests at its bottom
// right corner and stays in view while a long job scrolls.
function jobPipDock(chat) {
  const fab = pipDock.fab.cloneNode(true);
  fab.classList.add("jd-pip-fab");
  fab.style.display = fab.style.visibility = "";
  fab.title = `Ask ${askWho()} about this job`;
  fab.setAttribute("aria-expanded", "false");
  fab.setAttribute("aria-haspopup", "dialog");
  const panel = jobPipPanel = h("div", { class: "jd-pip-panel", role: "region", "aria-label": `Ask ${askWho()} about this job` },
    chatBox({ ...chat, onclose: () => jobPipOpen(false) }));
  panel.inert = true;
  fab.onclick = () => jobPipOpen(!panel.classList.contains("open"));
  return h("div", { class: "jd-pip-dock" }, panel, fab);
}

// Esc closes the open panel and nothing else; the next Esc closes the dialog.
document.addEventListener("keydown", e => {
  if (e.key !== "Escape" || !jobPipPanel?.isConnected || !jobPipPanel.classList.contains("open")) return;
  e.stopImmediatePropagation();
  e.preventDefault();
  jobPipOpen(false);
}, true);
