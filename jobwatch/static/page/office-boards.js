"use strict";
// Companies newly counted as having an office near you: their boards are looked for behind the page (officewatch.py),
// and this card says what was found for each, or why not, as it comes. It stays until closed.

const OFFICE_ICONS = { added: "✅", covered: "✅", found: "✅", doubtful: "🤔", unsupported: "🧩", "not found": "🔍",
  refused: "✋", skipped: "⏭️" };
let officeCard = null;  // { box, list, head, clock, timer, waiting }

function officeBoardsCard() {
  if (officeCard && officeCard.box.isConnected) return officeCard;
  const head = h("b", { class: "ob-title" }), clock = h("span", { class: "ob-clock" });
  const list = h("ul", { class: "ob-list", "aria-live": "polite" });
  const close = h("button", { type: "button", class: "ob-close", "aria-label": "Close",
    onclick: () => { clearInterval(officeCard.timer); officeCard.box.remove(); } }, "×");
  const box = h("aside", { class: "office-boards", "aria-label": "Job boards of companies near you" },
    h("div", { class: "ob-head" }, h("span", { class: "ob-radar", "aria-hidden": "true" }), head, clock, close), list);
  document.body.append(box);
  officeCard = { box, list, head, clock, timer: 0, waiting: new Map() };
  return officeCard;
}

function officeBoardsHeard(d) {
  const card = officeBoardsCard();
  if (d.phase === "start") {
    card.box.classList.add("going");
    card.head.textContent = "Looking for their job boards";
    for (const name of d.names) {
      const row = h("li", {}, h("span", { class: "ob-icon" }, "⏳"), h("span", {}, name));
      card.waiting.set(name, row);
      card.list.append(row);
    }
    const from = Date.now(), tick = () => { card.clock.textContent = `${Math.round((Date.now() - from) / 1000)} s`; };
    clearInterval(card.timer);
    tick();
    card.timer = setInterval(tick, 1000);
  } else if (d.phase === "result") {
    const row = h("li", { class: `ob-${d.status.replace(" ", "-")}` },
      h("span", { class: "ob-icon" }, OFFICE_ICONS[d.status] || "•"), h("span", {}, d.line));
    const was = card.waiting.get(d.name);
    card.waiting.delete(d.name);
    if (was) was.replaceWith(row); else card.list.append(row);
  } else if (d.phase === "end") {
    clearInterval(card.timer);
    card.box.classList.remove("going");
    card.head.textContent = d.error ? d.error : "Their job boards";
    for (const row of card.waiting.values()) row.remove();
    card.waiting.clear();
    // a board added changes the watchlist: read it again so a later save isn't refused as out of date
    if (tab !== "settings") api("/api/settings").then(s => { settings = s; });
  }
}
