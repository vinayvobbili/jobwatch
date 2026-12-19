"use strict";
// Settings' frame (12/19, "disorganized and dull"): a side rail of the sub-pages (each its icon in its own colour, its
// name and a line of what is set there) with Save under it; a banner over the sub-page with its picture and what it
// covers; the cards on a grid by size (two or three columns on a wide page); long explanations behind a "How it works"
// button that opens them in a dialog; sliders that fill in the card's colour. Every card stays in the page, shown or
// hidden, so Save reads them all.

// Each sub-page's icon, hue (turns the accent's hue, like the cards' --hue) and what it covers.
const SET_GROUP_LOOK = {
  search: ["search", 0, "Where jobwatch looks, and what a job needs to show up"],
  goals: ["target", -60, "What you want next, what it should pay, and what to learn"],
  today: ["calendar", -40, "How much Today shows, and your pace"],
  ai: ["sparkle", 100, "Which model scores and writes, and what it is told"],
  people: ["users", 40, "Who you know, and who is interviewing you"],
  alerts: ["inbox", 10, "Job-alert emails and the messages jobwatch reads"],
  apply: ["send", -70, "Your details for forms, tailored resumes and the extension"],
  ui: ["sun", -90, "How the page looks and moves, and its updates"],
};
// How much of the grid each card takes: w2 two columns, w3 the whole row; tall, two rows, so two shorter cards stack
// beside it. A card not listed takes one column. With two columns w2 and w3 are the whole row; with one, all are.
const SET_SPAN = { companies: "w3", filters: "w3", keywords: "w2", goals: "w3", pay: "w2", today: "w2", resume: "w3",
  writers: "w3", providers: "w2", chat: "w2", prompts: "w3", interviewer: "w2", alerts: "w2", applicant: "w2 tall",
  autoread: "w3", ui: "w3", updates: "w3" };
// A card laid out in two columns: what comes from the first child matching the selector on goes in the second, on a
// soft panel under its own heading ([selector, icon, heading]).
// A card split in two: the side panel starts at `selector` (under a heading), and the card's .to-side fields join it
// under a second heading, so the two halves come out about as tall
const SET_SPLIT = { goals: [":scope > .fields", "dollar", "Pay and how Comps weighs a job", "flag", "Your path"] };
const ABOUT_AFTER = 200;  // a card whose lead text runs longer than this many characters moves it into "How it works"

// The rail: a tab for each sub-page, the save status and Save. onpick(id) shows one. rail.summaries({id: [[icon,
// text], ...]}) writes each tab's line (and keeps them for the banner).
function settingsRail(onpick, saveMsg, save) {
  const said = {};
  const tabs = SET_GROUPS.map(g => {
    const [ic, hue] = SET_GROUP_LOOK[g.id] || ["sparkle", 0];
    const sum = h("span", { class: "sr-sum", id: "set-sum-" + g.id });
    const b = h("button", { type: "button", role: "tab", id: "set-tab-" + g.id, "data-group": g.id, "aria-controls": "set-panel",
      "aria-describedby": sum.id, style: `--hue:${hue}deg`, onclick: () => onpick(g.id) },
      h("span", { class: "sr-ico" }, icon(ic, 16)), h("span", { class: "sr-txt" }, h("span", { class: "sr-name" }, g.label), sum));
    b.sum = sum;
    return b;
  });
  const list = h("div", { class: "links", role: "tablist", "aria-label": "Settings", "aria-orientation": "vertical" }, tabs);
  list.addEventListener("keydown", e => {
    const i = tabs.findIndex(t => t.tabIndex === 0);
    const to = { ArrowDown: (i + 1) % tabs.length, ArrowRight: (i + 1) % tabs.length, ArrowUp: (i - 1 + tabs.length) % tabs.length,
      ArrowLeft: (i - 1 + tabs.length) % tabs.length, Home: 0, End: tabs.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault(); onpick(SET_GROUPS[to].id); tabs[to].focus();
  });
  const rail = h("nav", { class: "snav set-rail", "aria-label": "Settings pages" }, list,
    h("div", { class: "sr-save" }, h("button", { class: "btn primary", onclick: save }, icon("check", 14), "Save settings"), saveMsg));
  rail.tabs = tabs;
  rail.mark = id => {
    for (const t of tabs) {
      const on = t.dataset.group === id;
      t.setAttribute("aria-selected", String(on)); t.tabIndex = on ? 0 : -1;
    }
  };
  rail.summaries = parts => {
    Object.assign(said, parts);
    for (const t of tabs) fill(t.sum, (said[t.dataset.group] || []).flatMap(([, text], i) => [i ? " · " : null, h("span", {}, text)]));
  };
  rail.said = id => said[id] || [];
  return rail;
}

// The banner over a sub-page: its icon, name, what it covers, what is set (as chips) and its picture.
function settingsBanner() {
  const el = h("div", { class: "set-banner" });
  el.show = (g, parts) => {
    const [ic, hue, what] = SET_GROUP_LOOK[g.id] || ["sparkle", 0, ""];
    el.style.setProperty("--hue", `${hue}deg`);
    fill(el, h("div", { class: "sb-orb" }, icon(ic, 24)),
      h("div", { class: "sb-text" }, h("h2", {}, g.label), h("p", {}, what),
        parts.length ? h("div", { class: "sb-chips" }, parts.map(([pi, text]) => h("span", { class: "sb-chip" }, icon(pi, 13), text))) : null),
      artOff() ? null : settingsArt(g.id));
  };
  return el;
}

// Each card's place on the grid, its colour (the hue of its icon), and its long lead text behind "How it works".
function settingsDecorate(cards) {
  for (const c of cards) {
    const id = c.id.replace(/^set-/, "");
    c.classList.remove("full");
    for (const k of (SET_SPAN[id] || "").split(" ").filter(Boolean)) c.classList.add(k);
    const hue = c.querySelector(".set-orb")?.style.getPropertyValue("--hue");
    if (hue) c.style.setProperty("--hue", hue);
    aboutLeads(c);
    for (const d of c.querySelectorAll("details.howto")) howtoButton(d, c);
    if (SET_SPLIT[id]) splitCard(c, ...SET_SPLIT[id]);
  }
}
function splitCard(card, selector, ic, heading, moreIc, moreHeading) {
  const from = card.querySelector(selector), head = card.querySelector(":scope > .set-head");
  if (!from) return;
  const main = [], side = [], more = [];
  for (const n of [...card.children]) {
    if (n === head) continue;
    if (n.classList.contains("to-side")) more.push(n);
    else (side.length || n === from ? side : main).push(n);
  }
  card.append(h("div", { class: "set-split" }, h("div", { class: "set-split-main" }, main),
    h("div", { class: "set-split-side set-panel" }, setGroupHead(ic, heading), side,
      more.length ? [setGroupHead(moreIc, moreHeading), h("div", { class: "fields set-more" }, more)] : null)));
}
function cardTitle(card) { return (card.querySelector(".set-head h3")?.textContent || "").trim(); }
function aboutLeads(card) {
  const leads = [...card.querySelectorAll(":scope > p.lead")];
  if (leads.reduce((n, p) => n + p.textContent.length, 0) < ABOUT_AFTER) return;
  const head = card.querySelector(".set-head");
  if (!head) return;
  for (const p of leads) { p.remove(); p.classList.remove("lead", "small", "muted"); }
  head.append(h("button", { class: "btn ghost small set-about", type: "button",
    onclick: e => openSetAbout(cardTitle(card), leads, e.currentTarget) }, icon("info", 14), "How it works"));
}
// An upload's "How does this work?" opens the dialog too, rather than unfolding in the card
function howtoButton(details, card) {
  const help = details.querySelector(".help");
  const text = help ? help.textContent : "";
  details.replaceWith(h("button", { class: "btn ghost small set-about", type: "button",
    onclick: e => openSetAbout(cardTitle(card), [h("p", {}, text)], e.currentTarget) }, icon("info", 14), "How does this work?"));
}
// The explanation in a dialog on the stack: Esc and the backdrop close it, focus goes back to the button.
function openSetAbout(title, nodes, from) {
  const shade = h("div", { class: "overlay rank-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog rank-dialog set-about-dialog", role: "dialog", "aria-modal": "true",
    "aria-label": title, tabindex: "-1" });
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true);
    if (from?.isConnected) from.focus();
  };
  const keys = e => {
    if (topDialog() !== shade) return;
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "Tab") trapTab(box, e);
  };
  box.append(h("div", { class: "rk-head" }, h("span", { class: "sa-mark" }, icon("info", 20)),
    h("div", { class: "rk-title" }, h("h2", {}, title)), closeButton(close)),
    h("div", { class: "sa-body" }, nodes));
  document.addEventListener("keydown", keys, true);
  shade.append(box);
  document.body.append(shade);
  box.focus();
}

// Sliders show their value as a filled track: --fill, kept up to date as they move.
function rangeFill(root) {
  const set = r => {
    const lo = Number(r.min || 0), hi = Number(r.max || 100);
    r.style.setProperty("--fill", `${hi > lo ? (Number(r.value) - lo) / (hi - lo) * 100 : 0}%`);
  };
  root.querySelectorAll("input[type=range]").forEach(set);
  root.addEventListener("input", e => { if (e.target.matches?.("input[type=range]")) set(e.target); });
}

// What each sub-page has set, for the rail and the banner: [icon, text] pairs, from the page as it is now. ctx gives
// what only the page knows: companies (the list being edited), keywords (how many), first (the scorer tried first).
const SCORER_NAMES = { claude: "Claude API", agy: "Antigravity", local: "On this Mac" };
function settingsSummaries(s, ctx) {
  const f = s.filters || {}, d = s.display || {}, pace = s.pace || {}, D = s.defaults || {};
  const g = s.goals || {}, a = s.applicant || {}, inc = (s.incoming || {}).sources || {};
  const goalsSaid = ["about", "company_kinds", "roles", "stages", "track", "horizon"].filter(k => g[k] && (!Array.isArray(g[k]) || g[k].length)).length;
  const filled = APPLICANT_TEXT.filter(([k]) => a[k]).length;
  const sourcesOn = Object.keys((D.incoming || {}).sources || {}).filter(k => inc[k] ?? true).length;
  const cap = w => w ? w[0].toUpperCase() + w.slice(1) : w;
  const first = ctx.first();
  return {
    search: [["building", plural(ctx.companies(), "company", "companies")], ["briefcase", plural((f.titles || []).length, "title")],
      ["star", plural(ctx.keywords(), "keyword")]],
    goals: [["target", goalsSaid ? `${goalsSaid} of 6 answered` : "Not set yet"], ["dollar", s.pay && s.pay.levels ? "Levels.fyi on" : "Levels.fyi off"]],
    today: [["star", `Top ${d.today ?? (D.display || {}).today ?? "?"}`], ["send", `${pace.daily ?? (D.pace || {}).daily ?? 0} a day`]],
    ai: [["sparkle", SCORER_NAMES[first] || cap(first) || "Not set"]],
    people: [["users", s.connections ? "Connections added" : "No connections yet"]],
    alerts: [["inbox", ((s.alerts || {}).imap || {}).host ? "Mailbox on" : "Mailbox off"], ["bell", `${sourcesOn} sources`]],
    apply: [["user", `${filled} of ${APPLICANT_TEXT.length} details`], ["eye", (s.autoread || {}).enabled ? "Auto-read on" : "Auto-read off"]],
    ui: [["sun", `${cap(d.style || "vivid")} · ${cap(d.theme || "system")}`], ["shrink", cap(d.width || "standard")]],
  };
}
