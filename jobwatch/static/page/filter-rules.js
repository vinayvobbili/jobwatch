"use strict";
// Where a remote job must be open (filters.remote_country): the US, anywhere, or a country /api/settings lists
// (homecountry.py). A value written another way in the file ("DE", "USA") is kept as it is, so a save never changes it.
const US_NAMES = new Set(["", "us", "usa", "u.s.", "u.s.a.", "united states", "united states of america"]);
// others: only the other countries (the first run's "Another country" has chips for the US and anywhere).
function countrySelect(value, others = false) {
  const v = String(value || "US").trim(), low = v.toLowerCase(), names = (settings && settings.countries) || [];
  const sel = h("select", { "aria-label": "Where remote jobs must be open" },
    others ? null : [h("option", { value: "US" }, "Remote jobs open in the US"), h("option", { value: "any" }, "Remote jobs anywhere")],
    names.map(n => h("option", { value: n }, `Remote jobs open in ${n}`)));
  if (others && (low === "any" || US_NAMES.has(low))) return sel;
  const own = low === "any" ? "any" : US_NAMES.has(low) ? "US" : names.find(n => n.toLowerCase() === low) || v;
  if (![...sel.options].some(o => o.value === own)) sel.append(h("option", { value: own }, `Remote jobs open in ${own}`));
  sel.value = own;
  return sel;
}
// The currency the pay filter is in, said only when it isn't the dollar: " (in EUR)".
const payIn = () => settings && settings.pay_currency && settings.pay_currency !== "USD" ? ` (in ${settings.pay_currency})` : "";

// The inputs for each filter, filled from the saved ones.
function filterInputs(f) {
  const area = (v, placeholder) => { const t = h("textarea", { placeholder }); t.value = lines(v); return t; };
  // the title and text filters as words (ruleList), read from the patterns settings.rules has for them
  const rules = settings.rules || {}, list = kind => ruleList(kind, f[kind] || [], rules[kind], { labels: f.labels || {} });
  const inp = {
    titles: titleRules(f.titles || [], rules.titles, { labels: f.labels || {} }),  // the Job titles card (title-rules.js)
    exclude: list("exclude_titles"), excludeText: list("exclude_text"),
    labels0: f.labels || {},
    excludeCompanies: area(f.exclude_companies, "Initech\nGlobex"),
    locations: area(f.locations, "remote\nNew York"),
    nearOffices: area(f.nearby_offices, "Initech\nGlobex"),
    country: countrySelect(f.remote_country),
    home: h("input", { type: "text", placeholder: "e.g. CO", maxlength: 30 }),
    minPay: h("input", { type: "number", min: 0, step: 5000, placeholder: "e.g. 150000" }),
    requirePay: h("input", { type: "checkbox" }),
    minFit: h("input", { type: "range", min: 0, max: 100, step: 5, "aria-label": "Minimum fit score" }),
    fitOut: h("output", {}),
    travel: travelChips(f.max_travel),
  };
  const age = ageLimitField(f.max_age_days);
  inp.maxAge = age.input; inp.maxAgeEl = age.el; inp.maxAgeCheck = age.check;
  const showFit =() => { inp.fitOut.textContent = Number(inp.minFit.value) ? `≥ ${inp.minFit.value}` : "off"; };
  inp.minFit.addEventListener("input", showFit);
  inp.home.value = f.home_state || "";
  inp.minPay.value = f.min_salary ?? "";
  inp.requirePay.checked = !!f.require_salary;
  inp.minFit.value = f.min_fit || 0;
  showFit();
  inp.titles.tryWith(() => ({ titles: inp.titles.values(), exclude_titles: inp.exclude.values(),
    exclude_text: inp.excludeText.values() }), { titles: inp.titles, exclude_titles: inp.exclude, exclude_text: inp.excludeText });
  return inp;
}
// Words typed in a list's add box and not added yet are added before a save.
const flushRules = inp => Promise.all([inp.titles.flush(), inp.exclude.flush(), inp.excludeText.flush()]);
// The rules' names (filters.labels): the three lists' own, and any the file has for other patterns, kept.
function ruleLabels(inp) {
  const lists = [inp.titles, inp.exclude, inp.excludeText];
  const mine = new Set(lists.flatMap(l => l.values()));
  const out = Object.fromEntries(Object.entries(inp.labels0).filter(([p]) => !mine.has(p) &&
    !["titles", "exclude_titles", "exclude_text"].some(k => ((settings.filters || {})[k] || []).includes(p))));
  for (const l of lists) Object.assign(out, l.labels() || {});
  return Object.keys(out).length ? out : null;
}
// Throws (the message shows beside Save) when a filter holds something a save would refuse.
function filterValues(inp) {
  const age = ageLimitCheck(inp.maxAge.value);
  if (age.error) throw new Error(`${AGE_LIMIT_LABEL}: ${age.error}`);
  return { titles: inp.titles.values(), exclude_titles: inp.exclude.values(), labels: ruleLabels(inp),
    exclude_text: inp.excludeText.values(), exclude_companies: placeLines(inp.excludeCompanies.value),
    locations: placeLines(inp.locations.value), remote_country: inp.country.value,
    home_state: inp.home.value.trim() || null, nearby_offices: placeLines(inp.nearOffices.value),
    min_salary: inp.minPay.value ? Number(inp.minPay.value) : null, require_salary: inp.requirePay.checked || null,
    max_age_days: age.value,
    min_fit: Number(inp.minFit.value) || null,
    max_travel: inp.travel.value };  // 0 is "no travel", null is off
}
// The saved filters with these keys replaced; others (exclude_departments, flags...) are kept as they are.
function mergeFilters(f, values, keys = Object.keys(values)) {
  const out = { ...f };
  for (const k of keys) out[k] = values[k];
  for (const [k, v] of Object.entries(out)) if (v === null || v === undefined || (Array.isArray(v) && !v.length)) delete out[k];
  if (String(out.remote_country || "").toUpperCase() === "US") delete out.remote_country;
  return out;
}
function filterLabel(text, hint) { return h("label", {}, text, hint ? [" ", h("span", { class: "hint" }, hint)] : null); }
// The state you live in: leaves out remote jobs open only in other states ("remote in CA, NV, OR or WA").
function homeField(inp) {
  return h("div", {}, filterLabel("Your state", "US only: remote jobs open only in other states are left out"), inp.home);
}
// Companies with an office in your places: their jobs anywhere show, to ask the recruiter about that office.
const NEAR_OFFICES_HINT = "one per line; their jobs anywhere show, to ask the recruiter about working from that " +
  "office (`jobwatch offices` finds them)";
function nearOfficesField(inp) {
  return h("div", { style: "margin-top:6px" }, filterLabel("Companies with an office near you", NEAR_OFFICES_HINT),
    inp.nearOffices);
}

// The minimum fit score: a slider in steps of 5, 0 is off. Unscored jobs aren't hidden (scoring catches up).
function fitField(inp) {
  return h("div", {}, filterLabel("Minimum fit score", "hides jobs scored below it; jobs not scored yet still show"),
    h("div", { class: "fitrange" }, inp.minFit, inp.fitOut));
}

// Under Places here and in Settings: the list also makes a button on Today (today.js's Where).
const PLACES_BUTTON_HELP = "Your first city also gets its own button under Where on Today, with every place you list.";

// What each part of the bar edits: [label, hint] and input pairs, and the filter keys it saves.
const FILTER_GROUPS = {
  titles: { keys: ["titles", "exclude_titles", "exclude_text", "labels"], fields: inp => [
    inp.titles.el,  // its own heading, the "Try a title" box and the rules (title-rules.js)
    filterLabel("Leave out titles with", "whole words; end one with … for its endings"), inp.exclude.el,
    filterLabel("Leave out postings that mention", "matched in the whole posting"), inp.excludeText.el] },
  companies: { keys: ["exclude_companies"], fields: inp => [
    filterLabel("Leave out companies", "one per line, by name: never shown, scored or in digests; delete a line to bring its jobs back"),
    inp.excludeCompanies] },
  places: { keys: ["locations", "remote_country", "home_state", "nearby_offices"], fields: inp => [
    filterLabel("Places", "“remote”, or a city or state, one per line"), inp.locations,
    h("div", { class: "help" }, PLACES_BUTTON_HELP),
    h("div", { style: "margin-top:6px" }, inp.country), homeField(inp), nearOfficesField(inp)] },
  pay: { keys: ["min_salary", "require_salary"], fields: inp => [
    filterLabel("Minimum pay per year" + payIn(), "jobs that don't list pay still show"), inp.minPay,
    h("label", { class: "row" }, inp.requirePay, h("span", { class: "hint" }, "Only show jobs that list pay")),
    floorPreview(inp.minPay, inp.requirePay)] },
  age: { keys: ["max_age_days"], fields: inp => [filterLabel(AGE_LIMIT_LABEL, AGE_LIMIT_HINT), inp.maxAgeEl,
    h("div", { class: "help" }, AGE_LIMIT_HELP)] },
  fit: { keys: ["min_fit"], fields: inp => [fitField(inp)] },
};

function money(n) { return n >= 1e6 ? `$${+(n / 1e6).toFixed(2)}M` : `$${Math.round(n / 1000)}K`; }
function some(list, most = 3) {
  return list.slice(0, most).join(", ") + (list.length > most ? ` +${list.length - most} more` : "");
}
// A list of title or text rules as one line, for the summary and tooltips, from their plain reading (settings.rules,
// plainrules.py): "engineer, architect, developer +9 more, 2 with conditions, 1 advanced". A rule with a name says it.
function readable(views, most = 3, labels = {}) {
  const vs = views || [], named = v => labels[v.pattern];
  const words = vs.filter(v => v.kind === "words" && !named(v)).flatMap(v => v.parts[0].chips.map(c => c.text));
  const cond = vs.filter(v => v.kind === "sentence" && !named(v)), adv = vs.filter(v => v.kind === "advanced" && !named(v));
  const names = vs.filter(named).map(v => `“${named(v)}”`);
  return [words.length ? some(words, most) : "", names.length ? some(names, most) : "",
    cond.length ? (cond.length === 1 ? `${some(cond[0].parts[0].chips.map(c => c.text), 2)} with conditions`
      : `${cond.length} rules with conditions`) : "",
    adv.length ? `${adv.length} advanced rule${adv.length === 1 ? "" : "s"}` : ""].filter(Boolean).join(", ");
}

// -- the title and text filters in words. The watchlist keeps them as regular expressions; plainrules.py reads each one
// for the page (settings.rules and /api/rules/*): word chips, a sentence ("Has engineer… · but none of product"), or,
// when it can't be put in words faithfully, an advanced rule shown by what it finds among the saved jobs. The patterns
// themselves show only under Advanced, and a rule no one edits is saved exactly as it was written.
const RULE_KINDS = {
  titles: { add: "Add a job title", eg: "e.g. Data Engineer",
    roles: { has: "Has", also: "and one of", not: "but none of" }, out: false,
    found: "Shows these", near: "Not these, though they share a word", none: "None of your saved jobs' titles match it yet." },
  exclude_titles: { add: "Add a word to leave out", eg: "e.g. intern, or recruit… for recruiter and recruiting",
    roles: { has: "Has", also: "and one of", not: "unless it has" }, out: true,
    found: "Leaves these out", near: "Lets these through, though they share a word", none: "None of your saved jobs' titles have it yet." },
  exclude_text: { add: "Add words to leave out", eg: "e.g. security clearance",
    roles: { has: "Mentions", also: "and one of", not: "unless it mentions" }, out: true,
    found: "Leaves these out", none: "None of your newest saved postings mention it." },
  flags: { add: "Add words to warn about", eg: "e.g. on-call rotation",
    roles: { has: "Mentions", also: "and one of", not: "unless it mentions" }, out: false, flag: true,
    found: "Warns on these", none: "None of your newest saved postings mention it." },
};
const RULE_GAPS = { any: "Anything may come between", line: "Anything may come between, on the same line",
  sentence: "In the same sentence: no full stop between" };
// A chip's reading as spans: "recruit…" (the word may go on), "senior … engineer" (anything between), "(maybe hands-on)",
// "(front-end / frontend)" (any one of these); each odd bit says what it means on hover.
function ruleSegs(segs) {
  return segs.map(s => {
    if (s.k === "w") return s.sep ? h("span", { class: "rs-sep", title: "Spaces, dashes or dots here may differ" }, s.v) : s.v;
    if (s.k === "more") return h("span", { class: "rs-more", title: s.need ? "At least one more letter goes here"
      : "The word may go on (or start earlier) here: recruit… finds recruiter and recruiting" }, "…");
    if (s.k === "gap") return s.within === "sentence"
      ? [" ", h("span", { class: "rs-gap s", title: RULE_GAPS.sentence }, s.v), " "]
      : [s.left === "spaced" ? " " : "", h("span", { class: "rs-gap", title: RULE_GAPS[s.within] || RULE_GAPS.any }, "…"),
        s.right === "spaced" ? " " : ""];
    if (s.k === "or") return h("span", { class: "rs-or", title: "Any one of these" }, segs.length === 1 ? s.v : `(${s.v})`);
    const v = s.v;  // "opt": "(relevant )?" keeps its space outside the brackets
    return [v[0] === " " ? " " : "", h("span", { class: "rs-opt", title: "This may be there or not" }, `(maybe ${v.trim()})`),
      v[v.length - 1] === " " ? " " : ""];
  });
}
// What a chip with "…" finds, in words, for its hover: "Any word starting with recruit: recruiter, recruiting".
function chipHint(c) {
  if (c.note) return c.note;
  const t = String(c.text || ""), stem = t.replace(/^…|…$/g, "");
  if (!/…/.test(t) || /…/.test(stem)) return null;
  return t.startsWith("…") && t.endsWith("…") ? `Any word with “${stem}” in it`
    : t.endsWith("…") ? `Any word starting with “${stem}”` : `Any word ending in “${stem}”`;
}
function ruleChip(c, onDrop) {
  return h("span", { class: "rchip", title: chipHint(c) }, h("span", { class: "rc-t" }, ruleSegs(c.segments)),
    onDrop ? h("button", { class: "rc-x", type: "button", "aria-label": `Remove ${c.text}`, title: "Remove", onclick: onDrop },
      icon("x", 11)) : null);
}

// One of the lists as words: plain words-rules as chips (× takes one out), sentences, named and advanced rules as cards,
// and a box to add words, matched as written (no escaping). Advanced opens the patterns themselves. kind: a RULE_KINDS
// key; views: plainrules' readings of the patterns, where the page has them (any missing are asked for). labels: a
// name for a rule (filters.labels), warnings: a flag's why (filters.flags). Edits report in with a bubbling "change".
// fold (the Job titles card, title-rules.js): each rule that isn't plain words is one line until opened, {name(view),
// line(view), hidden()}: its name when it has none, its one-line reading, and the "but none of" words shown once
// above the rules instead of in each. onDraw: called after every draw.
// => {el, values(), labels(), warnings(), add(text), flush(), flash(i), items(), replace(items), redraw()}
function ruleList(kind, patterns, views, { labels = {}, warnings = {}, readonly = false, code = true, fold = null,
  onDraw = null } = {}) {
  const K = RULE_KINDS[kind];
  const items = (patterns || []).map((p, i) => ({ pattern: p, view: views && views[i] && views[i].pattern === p ? views[i] : null,
    label: labels[p] || "", warning: warnings[p] || "", open: false }));
  const el = h("div", { class: "rl" + (readonly ? " ro" : ""), "data-list": kind });
  const cloud = h("div", { class: "rl-chips" }), cards = h("div", { class: "rl-cards" });
  const msg = h("div", { class: "rl-msg small", role: "status" });
  const say = (text, bad) => { msg.textContent = text || ""; msg.className = "rl-msg small" + (bad ? " error" : " muted"); };
  const told = () => el.dispatchEvent(new Event("change", { bubbles: true }));
  const quiet = node => { for (const t of ["input", "change"]) node.addEventListener(t, e => e.stopPropagation()); return node; };
  const reread = async its => {
    if (!its.length) return;
    try {
      const r = await api("/api/rules/view", { kind, patterns: its.map(it => it.pattern) });
      its.forEach((it, i) => { if (r.rules[i].pattern === it.pattern) it.view = r.rules[i]; });
    } catch (e) { say(e.message, true); }
    draw();
  };
  const edit = (it, pattern) => {  // one rule changed by a chip: its name goes with it
    if (pattern === null) items.splice(items.indexOf(it), 1);
    else { it.pattern = pattern; it.view = null; reread([it]); }
    draw(); told();
  };
  const examples = async (it, box) => {
    const ex = (head, list, out) => h("div", { class: "rx " + (out ? "out" : "in") },
      h("div", { class: "rx-h" }, icon(K.flag ? "flag" : out ? "x" : "check", 12), head),
      h("ul", {}, list.map(x => h("li", {}, h("b", {}, x.title), x.said ? h("div", { class: "muted small" }, x.said) : null))));
    fill(box, h("div", { class: "muted small" }, busyNote("Looking through your saved jobs…")));
    try {
      const r = await api("/api/rules/examples", { kind, pattern: it.pattern });
      fill(box, r.found.length ? ex(`${K.found} (${r.found_n.toLocaleString()} of ${r.scanned.toLocaleString()})`, r.found, K.out)
        : h("p", { class: "muted small" }, r.scanned ? K.none : "No saved jobs to look through yet."),
        r.near && r.near.length && K.near ? ex(K.near, r.near, !K.out) : null);
    } catch (e) { fill(box, h("p", { class: "error small" }, e.message)); }
  };
  // a word added beside a part's words ("+" on a sentence card)
  const plus = (it, part) => {
    const box = quiet(h("input", { type: "text", class: "rc-plus-in", placeholder: "a word", "aria-label": "Add a word here" }));
    const btn = h("button", { class: "rc-plus", type: "button", title: "Add a word here", "aria-label": "Add a word here",
      onclick: () => { btn.replaceWith(box); box.focus(); } }, icon("plus", 11));
    box.addEventListener("keydown", async e => {
      if (e.key === "Escape") { e.stopPropagation(); box.replaceWith(btn); btn.focus(); return; }
      if (e.key !== "Enter") return;
      e.preventDefault(); e.stopPropagation();
      try {
        const r = await api("/api/rules/add", { kind, pattern: it.pattern, at: part.add_at, text: box.value });
        it.pattern = r.pattern; it.view = r.rule; draw(); told();
      } catch (x) { say(x.message, true); }
    });
    return btn;
  };
  const removeBtn = it => h("button", { class: "rc-act", type: "button", title: "Remove this rule", "aria-label": "Remove this rule",
    onclick: () => { items.splice(items.indexOf(it), 1); draw(); told(); } }, icon("x", 13));
  const toggle = (it, i) => { it.expanded = !it.expanded; draw(); el.querySelector(`[data-rule="${i}"] .rc-open`)?.focus(); };
  // a folded rule: its name and its reading on one line; a click opens its words
  const row = (it, i) => {
    const v = it.view, auto = fold.name(v);
    return h("div", { class: "rcard rfold " + v.kind, "data-rule": i },
      h("button", { class: "rc-open", type: "button", "aria-expanded": "false", title: "Show this rule's words",
        onclick: () => toggle(it, i) }, icon("chevron", 14),
        h("b", { class: "rc-name" + (it.label ? "" : " auto"), title: it.label ? null : "Named from its words: open it to give it a name" },
          it.label || auto),
        h("span", { class: "rc-line" }, fold.line(v))),
      readonly ? null : removeBtn(it));
  };
  const card = (it, i) => {
    const v = it.view, adv = v && v.kind === "advanced";
    if (fold && v && !v.error && !it.expanded) return row(it, i);
    const c = h("div", { class: "rcard " + (v ? v.kind : "wait") + (v && v.error ? " bad" : "") + (fold ? " open" : ""), "data-rule": i });
    const name = K.flag ? "warning" : "label";
    const head = readonly && !it[name] && !adv && !fold ? null : h("div", { class: "rc-head" },
      fold && v ? h("button", { class: "rc-act rc-close", type: "button", "aria-expanded": "true", title: "Fold it to one line",
        "aria-label": "Fold this rule", onclick: () => toggle(it, i) }, icon("chevron", 14)) : null,
      icon(K.flag ? "flag" : adv ? "sliders" : v && v.kind === "sentence" ? "layers" : "note", 14),
      readonly ? h("b", { class: "rc-name" }, it[name] || (fold && v ? fold.name(v) : "An advanced rule"))
      : h("input", { class: "rc-name", type: "text", value: it[name], maxlength: 80,
        placeholder: K.flag ? "Why it matters, e.g. clearance" : fold && v ? `${fold.name(v)} (name it)`
          : adv ? "Name it, e.g. what it's for" : "Name it (optional)",
        "aria-label": K.flag ? "Why it matters" : "The rule's name", oninput: e => { it[name] = e.target.value; } }),
      readonly ? null : h("button", { class: "rc-act", type: "button", title: "Examples from your saved jobs", "aria-label": "Examples",
        "aria-pressed": String(it.open), onclick: () => { it.open = !it.open; draw(); } }, icon("eye", 13)),
      readonly ? null : removeBtn(it));
    let body;
    if (!v) body = h("div", { class: "muted small" }, busyNote("Reading…"));
    else if (v.error) body = h("p", { class: "small error" }, `This pattern doesn't work: ${v.error}. Fix it under Advanced.`);
    else if (adv) body = h("div", { class: "rc-adv" }, h("p", { class: "small" }, `More than words can say faithfully: it ${v.why}. `,
      readonly ? "" : "What it does to your saved jobs is below; change it under Advanced."),
      v.words && v.words.length ? h("div", { class: "rc-about" }, h("span", { class: "muted small" }, "Written with"),
        v.words.slice(0, 10).map(w => h("span", { class: "chip pw" }, w))) : null);
    else {
      const hidden = fold && fold.hidden ? fold.hidden() : new Set();  // shown once, above the rules
      body = v.parts.map(p => {
        const own = p.role === "not" ? p.chips.filter(ch => !hidden.has(ch.text.toLowerCase())) : p.chips;
        const off = p.chips.length - own.length;
        return h("div", { class: "rc-part " + p.role },
          v.parts.length > 1 || kind !== "titles" ? h("span", { class: "rc-role" }, K.roles[p.role]) : null,
          off ? h("span", { class: "rc-shared", title: "The words in “Never show titles with” above: every rule has them" },
            icon("eyeoff", 11), `the ${off} never-show words`, own.length ? " and" : "") : null,
          own.map(ch => ruleChip(ch, readonly ? null : () => edit(it, ch.drop))),
          !readonly && p.add_at !== null && p.add_at !== undefined ? plus(it, p) : null);
      });
    }
    const show = it.open || (adv && !readonly);
    if (show && it.exFor !== it.pattern) {  // asked once a pattern: a redraw shows the same ones
      it.exFor = it.pattern; it.ex = h("div", { class: "rc-ex" });
      examples(it, it.ex);
    }
    fill(c, head, body, show ? it.ex : null);
    return c;
  };
  const draw = () => {
    const chips = [], other = [];
    items.forEach((it, i) => (it.view && it.view.kind === "words" && !it.label && !K.flag ? chips : other).push(i));
    fill(cloud, chips.flatMap(i => items[i].view.parts[0].chips.map(ch => {
      const chip = ruleChip(ch, readonly ? null : () => edit(items[i], ch.drop));
      chip.dataset.rule = i;
      return chip;
    })), readonly && !items.length ? h("span", { class: "muted small" }, "none") : null);
    cloud.hidden = !cloud.childElementCount && !readonly;
    fill(cards, other.map(i => card(items[i], i)));
    if (onDraw) onDraw();
  };
  if (fold) el.classList.add("rfolds");
  const addBox = quiet(h("input", { type: "text", placeholder: K.eg, "aria-label": K.add }));
  const add = async text => {
    text = String(text || "").trim();
    if (!text) return false;
    try {
      const r = await api("/api/rules/add", { kind, text });
      const at = items.findIndex(x => x.pattern === r.pattern);
      if (at >= 0) { flash(at, true); say("Already in the list."); return false; }
      items.push({ pattern: r.pattern, view: r.rule, label: "", warning: K.flag ? text : "", open: false });
      draw(); told(); flash(items.length - 1, true); say("");
      return true;
    } catch (e) { say(e.message, true); return false; }
  };
  const addNow = async () => { if (await add(addBox.value)) { addBox.value = ""; addBox.focus(); } };
  addBox.addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.metaKey && !e.ctrlKey) { e.preventDefault(); e.stopPropagation(); addNow(); }
  });
  const flash = (i, scroll = false) => {  // lights a rule's chips or card for a moment
    for (const n of el.querySelectorAll(`[data-rule="${i}"]`)) {
      n.classList.remove("flash"); void n.offsetWidth; n.classList.add("flash");
      if (scroll) n.scrollIntoView({ block: "nearest" });
    }
  };
  draw();
  reread(items.filter(it => !it.view));
  fill(el, cloud, cards, readonly ? null : h("div", { class: "rl-add" }, icon("plus", 14), addBox,
    h("button", { class: "btn", type: "button", onclick: addNow }, "Add"),
    code && h("button", { class: "btn ghost rl-adv", type: "button", title: "The rules as regular expressions, for the technically minded",
      onclick: e => openRuleCode(kind, items, e.currentTarget, next => { items.splice(0, items.length, ...next); draw(); told(); }) },
      icon("sliders", 13), "Advanced")), readonly ? null : msg);
  const named = key => {
    const out = Object.fromEntries(items.filter(it => it[key].trim()).map(it => [it.pattern, it[key].trim()]));
    return Object.keys(out).length ? out : null;
  };
  return { el, values: () => items.map(it => it.pattern), labels: () => named("label"),
    warnings: () => {
      const out = Object.fromEntries(items.map(it => [it.pattern, it.warning.trim() || "check this"]));
      return Object.keys(out).length ? out : null;
    },
    add, flash, items: () => items, redraw: () => draw(),
    // the rules all at once (title-rules.js: a word taken out of every rule, and its Undo); views missing are read
    replace: next => { items.splice(0, items.length, ...next); draw(); told(); reread(items.filter(it => !it.view)); },
    // words typed in the add box but not added yet are added now (a save picks them up)
    flush: async () => { if (addBox.value.trim() && await add(addBox.value)) addBox.value = ""; } };
}

// Advanced: a list's rules as the regular expressions the watchlist keeps, each with its reading beside it, in a large
// dialog. A row left as it was keeps the pattern exactly as written; a changed one is checked before it's taken.
function openRuleCode(kind, items, from, apply) {
  const shade = h("div", { class: "overlay story-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog story-dialog rcode-dialog", role: "dialog", "aria-modal": "true", tabindex: "-1",
    "aria-label": "Rules as patterns" });
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true);
    if (from && from.isConnected) from.focus({ preventScroll: true });
  };
  const keys = e => {
    if (topDialog() !== shade) return;
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); } else if (e.key === "Tab") trapTab(box, e);
  };
  const rows = h("div", { class: "rcode-rows" }), err = h("p", { class: "small error", role: "alert" });
  const row = it => {
    const area = h("textarea", { class: "rcode-p", rows: 1, spellcheck: "false", "aria-label": "Pattern" });
    area.value = it ? it.pattern : "";
    const said = h("div", { class: "rcode-said small muted" }, it && it.view ? it.view.text : "a new rule");
    const r = h("div", { class: "rcode-row" }, area,
      h("button", { class: "rc-act", type: "button", title: "Remove", "aria-label": "Remove this pattern",
        onclick: () => r.remove() }, icon("x", 13)), said);
    r.item = it; r.area = area; r.said = said;
    return r;
  };
  fill(rows, items.map(row));
  const done = async () => {
    const list = [...rows.children].filter(r => r.area.value.trim());
    const fresh = list.filter(r => !r.item || r.area.value !== r.item.pattern);
    fill(err);
    try {
      const r = fresh.length ? await api("/api/rules/view", { kind, patterns: fresh.map(x => x.area.value.trim()) }) : { rules: [] };
      let bad = false;
      fresh.forEach((x, i) => {
        const v = r.rules[i];
        x.said.textContent = v.error ? `Doesn't work: ${v.error}` : v.text;
        x.said.className = "rcode-said small " + (v.error ? "error" : "muted");
        x.view = v; bad = bad || !!v.error;
      });
      if (bad) { err.textContent = "Fix the patterns marked in red first."; return; }
      apply(list.map(x => fresh.includes(x)
        ? { pattern: x.area.value.trim(), view: x.view, label: x.item ? x.item.label : "", warning: x.item ? x.item.warning : "", open: false }
        : x.item));
      close();
    } catch (e) { err.textContent = e.message; }
  };
  box.append(h("div", { class: "sd-head" }, icon("sliders", 18), h("h2", {}, `Advanced: ${RULE_KINDS[kind].add.replace(/^Add (a |an )?/, "")} as patterns`),
    closeButton(close)),
    h("div", { class: "sd-body" },
      h("p", { class: "small muted" }, "Each rule is a regular expression, matched ignoring case. A row you don't touch is " +
        "kept exactly as it is written; the plain reading under each one is what the page shows."),
      rows, err,
      h("div", { class: "row rcode-foot" },
        h("button", { class: "btn", type: "button", onclick: () => { const r = row(null); rows.append(r); r.area.focus(); } },
          icon("plus", 13), "Add a pattern"),
        h("span", { style: "flex:1" }),
        h("button", { class: "btn ghost", type: "button", onclick: close }, "Cancel"),
        h("button", { class: "btn primary", type: "button", onclick: done }, icon("check", 13), "Use these"))));
  document.addEventListener("keydown", keys, true);
  shade.append(box);
  document.body.append(shade);
  box.focus();
}

