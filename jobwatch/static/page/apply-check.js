"use strict";
// Apply looks that the posting is still open before you spend time on its form (stillopen.py, the look Prepare makes).
// The form's tab opens on the click (one opened after waiting would be blocked as a popup) and waits there; open, or not
// to be told (a failed or slow look), it goes on to the form with no further click. Closed: the tab is shut, the job is
// marked closed, and a dialog says so and offers "Open anyway".

const APPLY_WAIT_MS = 8000;  // past this the form opens anyway; a late "closed" is still said
const UNCHECKED_SITES = /^https?:\/\/([\w-]+\.)*(linkedin|indeed)\.com\//i;  // jobwatch never reads them
const APPLY_LOOKING = new Set();  // keys being looked at: a second press opens nothing more

// The click on an Apply link (`e`). `link` is the card's Apply, which says it is waiting; `then` runs once the form
// opens. Where there is nothing to look at, or no tab can be opened by script, the link does what a link does.
function applyChecked(job, e, link, then) {
  const href = safeUrl(job.apply_url || job.url);
  if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || href === "#" || UNCHECKED_SITES.test(href)) return then?.();
  if (APPLY_LOOKING.has(job.key)) return e.preventDefault();
  const tab = window.open("", "_blank");
  if (!tab) return then?.();
  e.preventDefault();
  lookThenOpen(job, tab, href, link, then);
}

async function lookThenOpen(job, tab, href, link, then) {
  APPLY_LOOKING.add(job.key);
  waitingPage(tab, job);
  const kids = [...link.childNodes], stop = buttonBusy(link, "Checking…", { say: "Checking the job is still open" });
  const look = api("/api/prepare/open", { key: job.key }).catch(() => null);
  let timer = 0;
  const got = await Promise.race([look, new Promise(done => { timer = setTimeout(done, APPLY_WAIT_MS, "slow"); })]);
  clearTimeout(timer);
  stop(false);
  link.replaceChildren(...kids);
  APPLY_LOOKING.delete(job.key);
  if (got?.state === "closed") {
    tab.close();
    foundShut(job);
    return showShut(got, href, then);
  }
  if (tab.closed) return;  // you shut the waiting tab: nothing was opened
  tab.opener = null;
  tab.location.replace(href);
  then?.();
  if (got === "slow") look.then(late => { if (late?.state === "closed") { foundShut(job); showShut(late); } });
}

// What the new tab shows while the look runs, styled as this page is. Its clock runs in the tab itself: this page is
// hidden behind it, where timers stand still.
function waitingPage(tab, job) {
  const doc = tab.document, since = Date.now(), clock = h("b", { class: "aw-clock" }, "0s");
  doc.title = "Opening the form…";
  for (const a of document.documentElement.attributes) doc.documentElement.setAttribute(a.name, a.value);
  for (const sheet of document.querySelectorAll('link[rel="stylesheet"], style')) {
    const copy = sheet.cloneNode(true);
    if (sheet.href) copy.href = sheet.href;  // the full address: the new tab has none of its own
    doc.head.append(copy);
  }
  doc.body.append(h("div", { class: "apply-wait", role: "status" },
    pipArt("curious", 96),
    h("h2", {}, "One look before you apply"),
    h("p", {}, `Is ${job.title} still open? `, clock),
    h("p", { class: "muted small" }, "The form opens here by itself.")));
  tab.setInterval(() => { clock.textContent = elapsedWords(Math.floor((Date.now() - since) / 1000)); }, 1000);
}

// The job just found closed (the server has marked it): the cards and any open view show it so.
function foundShut(job) {
  Object.assign(job, { closed_state: "closed", closed: job.closed || new Date().toISOString() });
  document.dispatchEvent(new CustomEvent("jw-posting-closed", { detail: { key: job.key } }));
  if (!leaveIfShut(job)) redrawInPlace();
}

// `href`: the form, not opened yet ("Open anyway"). Without it the look came late and the form is already open.
function showShut(got, href, then) {
  const ok = h("button", { class: "btn primary", type: "button", onclick: () => close() }, href ? "Leave it" : "Got it");
  const anyway = href ? h("a", { class: "btn", href, target: "_blank", rel: "noopener",
    title: "The check is wrong, or you want to see the form all the same", onclick: () => { close(); then?.(); } },
    "Open anyway") : null;
  const box = h("div", { class: "dialog shut-dialog", role: "alertdialog", "aria-modal": "true", "aria-label": "This job looks closed" },
    h("div", { class: "sh-art", "aria-hidden": "true" }, pipArt("waiting", 84)),
    h("div", { class: "sh-say" }, h("h2", {}, "🚫 This job looks closed"),
      h("p", {}, got.say, href ? " The form was not opened." : " The form had already opened: check before filling it in."),
      h("div", { class: "row sh-acts" }, anyway, ok)));
  const close = askOver(box, ok);
}
