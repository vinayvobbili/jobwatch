"use strict";
// Why a job was hidden, as rejection() in filters.py names it, and which part of the bar changes that filter.
const HIDDEN = {
  company: { label: "company", part: "companies", why: "From a company you leave out." },
  client: { label: "client not named", part: null,
    why: "From a staffing or list source (Ladders) that doesn't name its client. Name the client, or run jobwatch resolve to match each to the named company's copy. The company page and search still list them." },
  title: { label: "title", part: "titles", why: "Their titles contain none of your job titles." },
  excluded: { label: "excluded", part: "exclude",
    why: "Their titles or postings contain something you leave out." },
  department: { label: "department", part: null,
    why: "Their department is one you leave out (exclude_departments in the watchlist file)." },
  place: { label: "place", part: "places",
    why: "Not in one of your places, or remote somewhere else (or only in states other than yours, or paid only in another country's currency)." },
  pay: { label: "pay", part: "pay",
    why: "Their listed pay tops out below your minimum, or they don't list pay and you want ones that do." },
  age: { label: "age", part: "age", why: "Posted longer ago than you want." },
  fit: { label: "fit", part: "fit", why: "Their fit score is below your minimum. Jobs not scored yet still show." },
};

// The places as the bar and the dialog say them: "remote" with its country and your state.
function placeWords(f) {
  const country = String(f.remote_country || "US").trim(), low = country.toLowerCase();
  const remote = (low === "any" ? "Remote (anywhere" : US_NAMES.has(low) ? "Remote (US" : `Remote (${country}`) +
    (f.home_state ? `, open to ${f.home_state})` : ")");
  return (f.locations || []).map(p => p.toLowerCase() === "remote" ? remote : p);
}
// A pay floor in the currency the filter is in: "$180K", or "120K EUR" for another.
function floorWords(n) {
  const cur = (settings && settings.pay_currency) || "USD";
  return cur === "USD" ? money(n) : `${n >= 1e6 ? +(n / 1e6).toFixed(2) + "M" : Math.round(n / 1000) + "K"} ${cur}`;
}
function payWords(f) {
  return [f.min_salary ? `≥ ${floorWords(f.min_salary)}` : f.require_salary ? "" : "any", f.require_salary ? "listed only" : ""]
    .filter(Boolean).join(", ");
}
// How many of the filters are doing something: the number on the Filters button.
function activeFilters(f) {
  return [f.titles, f.exclude_titles, f.exclude_text, f.exclude_companies, f.locations].filter(l => (l || []).length).length +
    [f.min_salary || f.require_salary, f.max_age_days, f.min_fit].filter(Boolean).length;
}
const SUMMARY_KEY = "today.filterSummary";  // this browser's choice to show the long summary strip on Today (off by default)
const showSummary = () => remembered(SUMMARY_KEY, "") === "1";
let fbarBar = null, fbarHidden = null;  // the bar on the page now, and what its last draw said was hidden

// The top of Today. By default one slim line: the Filters button (with how many are in force) and what they hide, each kind a
// way to peek at those jobs. The filters themselves are edited in the Filters dialog, the same settings as Settings > Your
// search. With "Show the filter summary on Today" on (the dialog has it), the long strip returns:
// "Titles: engineer, architect · Places: Remote (US), Denver · Pay ≥ $180K · Posted within 45 days", each part opening
// the dialog at that part.
function filterBar(hidden) {
  const f = settings.filters || {};
  const strip = showSummary();
  const bar = fbarBar = h("div", { class: "fbar" + (strip ? "" : " slim"), role: "group", "aria-label": "Filters" });
  fbarHidden = hidden;
  const n = activeFilters(f);
  const button = h("button", { class: "btn ghost fbtn" + (strip ? " edit" : ""), type: "button", "aria-haspopup": "dialog",
    "aria-label": `Filters, ${n} in force`, title: "What Today leaves out and why", onclick: () => openFilters() },
    icon("filter", 14), "Filters", h("span", { class: "fcount" }, String(n)));
  if (!strip) {
    fill(bar, button, hiddenLine(hidden), brokenLine());
    return bar;
  }
  const pays = payWords(f), places = placeWords(f);
  const rules = settings.rules || {}, labels = f.labels || {};
  const part = (kind, most) => ({ v: readable(rules[kind], most, labels), full: readable(rules[kind], Infinity, labels) });
  const parts = [
    ["titles", "Titles", (f.titles || []).length ? part("titles", 3) : { v: "any title" }],
    (f.exclude_titles || []).length ? ["exclude", "Not", part("exclude_titles", 4)] : null,
    (f.exclude_text || []).length ? ["exclude_text", "Not in text", part("exclude_text", 3)] : null,
    (f.exclude_companies || []).length
      ? ["companies", "Not from", { v: some(f.exclude_companies, 3), full: f.exclude_companies.join(", ") }] : null,
    ["places", "Places", places.length ? { v: some(places, 4), full: places.join(", ") } : { v: "anywhere" }],
    ["pay", "Pay", { v: pays }],
    ["age", "Posted", { v: f.max_age_days ? `within ${f.max_age_days} days` : "any time" }],
    ["fit", "Fit", { v: f.min_fit ? `≥ ${f.min_fit}` : "any" }],
  ].filter(Boolean);
  fill(bar, icon("sparkle", 15), parts.map(([which, k, p], i) =>
    [i ? h("span", { class: "sep" }, "·") : null, h("button", { class: "fpart" + (/^any/.test(p.v) ? " off" : ""),
      title: p.full ? `${k}:\n${p.full}\n\nClick to change` : "Click to change", "aria-haspopup": "dialog",
      onclick: () => openFilters(which) }, h("span", { class: "k" }, k + (k === "Pay" || k === "Posted" || k === "Fit" ? "" : ":")),
      h("span", { class: "v" }, p.v))]), button, hiddenLine(hidden), brokenLine());
  return bar;
}
// The bar drawn again in the same place (its summary setting changed).
function redrawFilterBar() {
  if (fbarBar && fbarBar.isConnected) fbarBar.replaceWith(filterBar(fbarHidden));
}

// A title or text filter list as words, for the dialog: the same chips and cards as the editors, without their controls.
function patternView(kind) {
  const f = settings.filters || {};
  if (kind === "titles") return titleRules(f.titles || [], (settings.rules || {}).titles, { labels: f.labels || {}, readonly: true }).el;
  return ruleList(kind, f[kind] || [], (settings.rules || {})[kind], { labels: f.labels || {}, readonly: true }).el;
}
const listView = items => h("div", { class: "fs-group" }, items.map(w => h("span", { class: "chip pw" }, w)));

// What one part of the filters says, in plain words, for the dialog: [label, element] rows.
const FILTER_PARTS = [
  ["titles", "Titles", "briefcase", f => [
    ["Looks for", (f.titles || []).length ? patternView("titles") : h("span", { class: "muted" }, "any title")],
    (f.exclude_titles || []).length ? ["Leaves out titles with", patternView("exclude_titles")] : null,
    (f.exclude_text || []).length ? ["Leaves out postings that mention", patternView("exclude_text")] : null]],
  ["companies", "Companies left out", "building", f => [
    [null, (f.exclude_companies || []).length ? listView(f.exclude_companies) : h("span", { class: "muted" }, "none")]]],
  ["places", "Places", "pin", f => [
    [null, placeWords(f).length ? listView(placeWords(f)) : h("span", { class: "muted" }, "anywhere")],
    (f.nearby_offices || []).length ? ["Companies with an office near you", listView(f.nearby_offices)] : null]],
  ["pay", "Pay", "dollar", f => [[null, h("b", {}, payWords(f))]]],
  ["age", "Posted", "calendar", f => [[null, h("b", {}, f.max_age_days ? `within ${f.max_age_days} days` : "any time")]]],
  ["fit", "Fit", "target", f => [[null, h("b", {}, f.min_fit ? `≥ ${f.min_fit}` : "any")]]],
];
const FILTER_PART_OF = { exclude: "titles", exclude_text: "titles" };

// Saves the filters one part of the dialog edits (the keys of its FILTER_GROUPS, nothing else), with an Undo; Today redraws
// with them. The same settings, and the same save, as Settings > Your search.
async function saveFilterPart(group, inp) {
  const before = settings.filters || {};
  if (group === "titles") await flushRules(inp);
  await api("/api/settings", { filters: mergeFilters(before, filterValues(inp), FILTER_GROUPS[group].keys) });
  settings = await api("/api/settings");
  toast("Filters saved. Today shows what they match now.", async () => {
    await api("/api/settings", { filters: before });
    settings = await api("/api/settings");
    await render();
    toast("Filters put back.");
  });
  await render();
}

// The Filters dialog: what Today leaves out, in plain words, a part at a time (Edit opens that part's editors in place).
// `which` opens that part already in edit (the hidden-jobs peek's "Change this filter"). Esc and a click outside close it,
// Tab stays inside, focus goes back to the button it came from.
function openFilters(which) {
  const opener = document.activeElement;
  const shade = h("div", { class: "overlay rank-shade filters-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog rank-dialog filters-dialog", role: "dialog", "aria-modal": "true", tabindex: "-1", "aria-label": "Filters" });
  let editing = FILTER_PART_OF[which] || which || null;
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true);
    const back = opener && opener.isConnected && opener !== document.body ? opener : document.querySelector(".fbar .fbtn");
    if (back) back.focus();
  };
  const keys = e => {
    if (topDialog() !== shade) return;  // a toast or another dialog on top takes the keys
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "Tab") trapTab(box, e);
  };
  const section = ([group, title, ico, rows]) => {
    const f = settings.filters || {};
    const card = h("section", { class: "rk-card fs-card" + (editing === group ? " editing" : ""), "data-part": group });
    const head = h("div", { class: "fs-head" }, icon(ico, 16), h("h3", {}, title));
    if (editing !== group) {
      head.append(h("button", { class: "btn ghost fs-edit", type: "button", "aria-label": `Edit ${title.toLowerCase()}`,
        onclick: () => { editing = group; draw(); const t = box.querySelector(`[data-part=${group}] [data-list] > .rl-add input`) ||
          box.querySelector(`[data-part=${group}] textarea, [data-part=${group}] input`); if (t) t.focus(); } },
        icon("pencil", 13), "Edit"));
      fill(card, head, rows(f).filter(Boolean).map(([k, v]) => h("div", { class: "fs-row" },
        k ? h("div", { class: "fs-k" }, k) : null, v)));
      return card;
    }
    const inp = filterInputs(f), msg = h("span", { class: "msg" });
    const saveBtn = h("button", { class: "btn primary", type: "submit" }, icon("check", 14), "Save");
    const cancel = () => { editing = null; draw(); const b = box.querySelector(`[data-part=${group}] .fs-edit`); if (b) b.focus(); };
    const form = h("form", { class: "fs-form", onsubmit: async e => {
      e.preventDefault();
      saveBtn.disabled = true; fill(msg, busyNote("Saving…")); msg.className = "msg muted";
      try { await saveFilterPart(group, inp); editing = null; draw(); }
      catch (x) { saveBtn.disabled = false; msg.textContent = x.message; msg.className = "msg error"; }
    } }, FILTER_GROUPS[group].fields(inp), h("div", { class: "foot" }, msg,
      h("button", { class: "btn ghost", type: "button", onclick: cancel }, "Cancel"), saveBtn));
    form.addEventListener("keydown", e => {
      if (e.key === "Enter" && e.target.tagName === "INPUT") { e.preventDefault(); form.requestSubmit(); }
      if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); form.requestSubmit(); }
    });
    fill(card, head, form);
    return card;
  };
  const draw = () => {
    const f = settings.filters || {};
    const summary = h("input", { type: "checkbox", id: "fs-summary", checked: showSummary(),
      onchange: e => { remember(SUMMARY_KEY, e.target.checked ? "1" : ""); redrawFilterBar(); } });
    fill(box,
      h("div", { class: "rk-head" }, h("div", { class: "addp-av fs-av", "aria-hidden": "true" }, icon("filter", 22)),
        h("div", { class: "rk-title" }, h("h2", {}, "Filters"),
          h("div", { class: "muted small" }, `What Today leaves out and why: ${activeFilters(f)} in force`)),
        closeButton(close)),
      h("div", { class: "fs-body" }, FILTER_PARTS.map(section)),
      h("div", { class: "fs-foot" },
        h("a", { href: "#settings/search", onclick: close }, "Same settings as Settings → Your search"),
        h("label", { class: "row fs-opt", for: "fs-summary" }, summary,
          h("span", {}, "Show the filter summary on Today"))));
  };
  document.addEventListener("keydown", keys, true);
  shade.append(box);
  document.body.append(shade);
  draw();
  const list = { exclude: "exclude_titles", exclude_text: "exclude_text" }[which] || "titles";
  const field = editing && (box.querySelector(`[data-part=${editing}] [data-list=${list}] .rl-add input`) ||
    box.querySelector(`[data-part=${editing}] textarea, [data-part=${editing}] input`));
  (field || box).focus();
}

// "38 roles hidden by your filters: 20 title · 9 place · 5 pay", each a way to peek at those jobs.
function hiddenLine(hidden) {
  if (!hidden) return null;
  if (!hidden.total) return h("div", { class: "fline" }, "Your filters hide nothing right now.");
  return h("div", { class: "fline" }, h("span", {}, h("b", {}, hidden.total.toLocaleString()),
    ` role${hidden.total === 1 ? "" : "s"} hidden by your filters:`),
    Object.entries(hidden.by).map(([kind, n]) => h("button", { class: "hchip", title: `See the ${n} hidden by ${HIDDEN[kind].label}`,
      onclick: () => openHidden(kind) }, h("span", { class: "n" }, n.toLocaleString()), HIDDEN[kind].label)));
}

// Boards the running jobwatch can't read (a newer version's source): they're skipped, and Settings removes them.
function brokenLine() {
  const bad = settings.companies.filter(c => c.error);
  if (!bad.length) return null;
  return h("div", { class: "fline bad", title: bad[0].error }, h("span", {},
    h("b", {}, `${bad.length} board${bad.length === 1 ? "" : "s"} skipped: `),
    bad.map(c => `${c.name || c.board} (${c.source}:${c.board})`).join(", "),
    ` ${bad.length === 1 ? "uses a source" : "use sources"} this version of jobwatch can't read. Update jobwatch, or remove ${bad.length === 1 ? "it" : "them"} in `,
    h("a", { href: "#settings", onclick: e => { e.preventDefault(); go("settings"); } }, "Settings"), "."));
}

// A peek at the jobs one filter hides, with a way to change that filter.
async function openHidden(kind) {
  const overlay = document.getElementById("overlay"), dialog = document.getElementById("dialog");
  const info = HIDDEN[kind];
  dialog.classList.remove("with-chat");
  overlay.style.display = "flex";
  try {
    const d = await dialogLoad(dialog, "Finding the jobs your filter hides", () => api("/api/hidden?kind=" + encodeURIComponent(kind)), { kind: "hidden" });
    const n = d.by[kind] || 0;
    fill(dialog,
      h("div", { class: "row", style: "align-items:flex-start;flex-wrap:nowrap" },
        h("div", { style: "flex:1" }, h("h2", {}, `${n.toLocaleString()} hidden by ${info.label}`),
          h("p", { class: "sub small" }, info.why)),
        info.part ? h("button", { class: "btn", onclick: () => { closeDetails(); openFilters(info.part); } },
          icon("pencil", 13), "Change this filter") : null,
        closeButton(closeDetails, true)),
      h("div", { class: "hidden-list", style: "margin-top:10px" }, d.jobs.map(j => h("div", { class: "list-item" },
        h("div", { style: "flex:1;min-width:0" }, link(j.url, j.title, "title"),
          h("div", { class: "meta" }, h("b", {}, j.company),
            [j.locations.slice(0, 3).join("; "), j.pay ? h("span", { class: payClass("pay", j.pay) }, j.pay) : null, age(j.age_days, j.posted_approx)]
              .filter(Boolean).map(x => [h("span", { class: "sep" }, "·"), x]))),
        h("span", { class: "chip why" }, j.why)))),
      d.more ? h("p", { class: "small muted" }, `and ${d.more.toLocaleString()} more, newest shown first`) : null);
  } catch (e) { showError(dialog, e); }
}

