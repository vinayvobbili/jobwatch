"use strict";
// Previous / next arrows and a "3 of 12" counter in the job dialog: they step through the jobs of the list it was opened
// from (the cards of Today, the rows of Applications...), in the order shown. The list is read from the page each time,
// so a card that left it (skipped, queued) is gone from the count; if the open job's own card is gone, the last list seen
// is kept. Left and Right do the same when focus is not in a field. Closing hands focus back to what opened the dialog.
const detailSiblings = (() => {
  let opener = null, openerKey = "", last = [];

  const cardOf = key => document.getElementById("job-" + key)
    || [...document.querySelectorAll(".card.app")].find(c => c.dataset.key === key) || null;
  const keyOf = el => el.dataset.key || (el.id.startsWith("job-") ? el.id.slice(4) : "");
  const cardAbove = el => el && el.closest("[id^='job-'], .card.app[data-key]");

  // The keys beside this job's card, in page order; the remembered list when its card is no longer on the page.
  function keys(key) {
    const card = cardOf(key);
    if (card?.parentElement) {
      const found = [...card.parentElement.children].map(keyOf).filter(Boolean);
      if (found.length) last = found;
    }
    return last;
  }

  // Called as the dialog opens: what the click came from, unless the dialog is already open (a reopen from inside it).
  function begin(key, wasOpen) {
    if (wasOpen && opener) return;
    const from = document.activeElement;
    opener = from && from !== document.body && !from.closest("#overlay") ? from : null;
    const card = cardAbove(opener) || cardOf(key);
    openerKey = card ? keyOf(card) : key;
    last = [];
    keys(card ? openerKey : key);
  }

  const step = (key, by) => {
    const list = keys(key), at = list.indexOf(key), to = list[at + by];
    if (at >= 0 && to) openDetails(to);
  };

  // The arrows and the counter for the dialog's header; null when the job has no neighbours.
  function nav(key) {
    const list = keys(key), at = list.indexOf(key);
    if (list.length < 2 || at < 0) return null;
    const arrow = (by, label) => h("button", { class: "btn jd-step", type: "button", title: label + " (" + (by < 0 ? "←" : "→") + ")",
      "aria-label": label, disabled: !list[at + by], onclick: () => step(key, by) }, icon("chevron", 16));
    return h("div", { class: "jd-sibs", role: "group", "aria-label": "Jobs in this list" },
      arrow(-1, "Previous job"), h("span", { class: "jd-count" }, `${at + 1} of ${list.length}`), arrow(1, "Next job"));
  }

  // Focus back to the opener; its card may have been redrawn while the dialog was open, so the same job's card is the fallback.
  function end() {
    const from = opener, key = openerKey;
    opener = null; openerKey = ""; last = [];
    const focus = () => {
      const target = from?.isConnected ? from : cardOf(key)?.querySelector("button, a[href], [tabindex]");
      target?.focus({ preventScroll: true });
    };
    focus();
    requestAnimationFrame(() => { if (!document.activeElement || document.activeElement === document.body) focus(); });
  }

  document.addEventListener("keydown", e => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    if (e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
    const overlay = document.getElementById("overlay");
    if (overlay.style.display !== "flex" || topDialog() !== overlay) return;
    const t = e.target;
    if (t instanceof Element && t.closest("input, textarea, select, [contenteditable]:not([contenteditable=false])")) return;
    const key = overlay.dataset.job;
    if (!key) return;
    e.preventDefault();
    step(key, e.key === "ArrowLeft" ? -1 : 1);
  });

  return { begin, nav, end };
})();
