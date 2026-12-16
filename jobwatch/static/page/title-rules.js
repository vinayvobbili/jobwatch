"use strict";
// The Job titles card (Settings > Your search, and the titles in the Filters dialog). A seasoned search ends up with a
// few long rules, each "has a role word, one of these levels, one of these topics, but none of these 30 words", and
// the same "but none of" words written into every rule. Shown rule by rule that was six tall cards of 40 chips each:
// no way to see what the filter does, or why a title is hidden. So the card reads them once:
// - a sentence on top with the counts, and a "Try a title" box (title-try.js) that says which rule lets a title
//   through, or which word hides it;
// - "Never show titles with": the "but none of" words every rule has, shown once. Taking one out, or adding one,
//   edits every rule (Undo puts them back); each rule then shows only its own extra words;
// - each rule folded to one line, named from its words until it is given a name, opening to its chips;
// - a box that finds a word among all the rules.
// The rules stay the patterns the watchlist keeps (ruleList edits them as it always did): nothing here rewrites a rule
// no one edited, so a save with no edits writes the file's patterns back as they were.

// -- reading the rules (plain functions: tests/test_title_rules_js.py runs them in node)

// A rule's "but none of" words, as their chips' text.
function notWords(v) {
  return v && v.parts ? v.parts.filter(p => p.role === "not").flatMap(p => p.chips.map(c => c.text)) : [];
}
// The "but none of" chips every rule that leaves words out has (two rules or more), in the first one's order.
function sharedNotWords(views) {
  const withNot = (views || []).filter(v => v && v.kind === "sentence" && notWords(v).length);
  if (withNot.length < 2) return [];
  const sets = withNot.map(v => new Set(notWords(v).map(w => w.toLowerCase())));
  const seen = new Set();
  return withNot[0].parts.filter(p => p.role === "not").flatMap(p => p.chips).filter(c => {
    const w = c.text.toLowerCase();
    if (seen.has(w) || !sets.every(s => s.has(w))) return false;
    seen.add(w);
    return true;
  });
}
// The rule's pattern without one of its "but none of" words (that chip's own edit), or as it is when it hasn't it.
function withoutNotWord(v, word) {
  const w = String(word).toLowerCase();
  for (const p of (v && v.parts) || []) {
    if (p.role !== "not") continue;
    const c = p.chips.find(ch => ch.text.toLowerCase() === w && typeof ch.drop === "string");
    if (c) return c.drop;
  }
  return v ? v.pattern : null;
}
// A name for a rule that has none, from the first word of each part it needs: "Senior data engineer".
function ruleAutoName(v) {
  if (!v || !v.parts || !v.parts.length) return v && v.error ? "A rule that doesn't work" : "An advanced rule";
  const parts = [...v.parts.filter(p => p.role === "also"), ...v.parts.filter(p => p.role === "has")];
  const s = parts.map(p => (p.chips[0] ? p.chips[0].text : "").replace(/[…“”]/g, "").trim()).filter(Boolean).join(" ");
  return s ? s[0].toUpperCase() + s.slice(1) : "A rule";
}
// A rule on one line: the words it needs, part by part, and its own "but none of" words (not the shared ones).
function ruleLineParts(v, hidden) {
  if (!v || !v.parts || !v.parts.length) return { need: [], own: [] };
  const need = [...v.parts.filter(p => p.role === "also"), ...v.parts.filter(p => p.role === "has")]
    .map(p => p.chips.map(c => c.text));
  return { need, own: notWords(v).filter(w => !hidden.has(w.toLowerCase())) };
}
// What the card's top sentence counts: rules, the words every rule leaves out, and the rules' own extra ones.
function titlesCounts(views, shared) {
  const vs = (views || []).filter(Boolean), hide = new Set(shared.map(c => c.text.toLowerCase()));
  const own = new Set(vs.flatMap(v => notWords(v)).map(w => w.toLowerCase()).filter(w => !hide.has(w)));
  return { rules: vs.length, long: vs.filter(v => v.kind === "sentence").length, shared: shared.length, own: own.size };
}

// -- the card

const TITLES_FOLDED = "settings.titlesFolded";  // this browser's choice to fold the whole card (plural: referrals.js)

// => the ruleList's {values(), labels(), add, flush, flash} for the titles, its el the whole card, and tryWith(getFilters,
// lists) to put the "Try a title" box on top (the other lists are needed to try a title).
function titleRules(patterns, views, { labels = {}, readonly = false } = {}) {
  let list = null, query = "";
  const viewsNow = () => list ? list.items().map(it => it.view) : [];
  const shared = () => sharedNotWords(viewsNow());
  const hidden = () => new Set(shared().map(c => c.text.toLowerCase()));
  const line = v => {
    if (!v.parts || !v.parts.length) return h("span", { class: "muted" }, v.error ? "doesn't work: fix it under Advanced" : `it ${v.why}`);
    const { need, own } = ruleLineParts(v, hidden());
    return [need.map((ws, i) => [i ? h("span", { class: "tr-dot" }, "·") : null,
      h("span", { class: "tr-need", title: ws.length > 1 ? "Any one of: " + ws.join(", ") : null }, some(ws, 2))]),
      own.length ? h("span", { class: "tr-own", title: "Also leaves out: " + own.join(", ") }, icon("eyeoff", 11),
        `also never ${some(own, 2)}`) : null];
  };

  const head = h("button", { class: "tr-head", type: "button", "aria-expanded": "true" });
  const sentence = h("p", { class: "tr-say" });
  const never = h("section", { class: "tr-never", "aria-label": "Never show titles with" });
  const neverChips = h("div", { class: "rl-chips" }), neverNote = h("span", { class: "muted small" });
  const msg = h("div", { class: "rl-msg small", role: "status" });
  const say = (text, bad) => { msg.textContent = text || ""; msg.className = "rl-msg small" + (bad ? " error" : " muted"); };
  const find = h("input", { type: "search", placeholder: "Find a word in your rules, e.g. scientist", "aria-label": "Find a word in your rules" });
  const found = h("span", { class: "tr-found small muted", role: "status" });
  const tryBox = h("div", { class: "tr-try" });
  const body = h("div", { class: "tr-body" });

  // every rule that has `word` among its "but none of" words loses it; Undo puts every rule back
  const takeOut = word => {
    const before = list.items().map(it => ({ ...it }));
    let n = 0;
    const next = list.items().map(it => {
      const p = it.view ? withoutNotWord(it.view, word) : it.pattern;
      if (p === it.pattern) return it;
      n++;
      return { ...it, pattern: p, view: null, exFor: null };
    });
    list.replace(next);
    toast(`“${word}” taken out of ${plural(n, "rule")}: titles with it can show now.`, () => list.replace(before), null, "Undo", 8000);
  };
  // a word added to every rule that leaves words out (where its "but none of" list takes new words)
  const addBox = h("input", { type: "text", placeholder: "Add a word no title may have, e.g. recruit… for recruiter and recruiting",
    "aria-label": "Add a word to never show" });
  const putIn = async () => {
    const text = addBox.value.trim();
    if (!text) return;
    const before = list.items().map(it => ({ ...it }));
    const lower = text.toLowerCase().replace(/\.\.\./g, "…");
    let n = 0, cant = 0;
    try {
      const next = await Promise.all(list.items().map(async it => {
        const v = it.view;
        if (!v || v.kind !== "sentence" || !notWords(v).length || notWords(v).some(w => w.toLowerCase() === lower)) return it;
        const part = v.parts.find(p => p.role === "not" && p.add_at !== null && p.add_at !== undefined);
        if (!part) { cant++; return it; }
        const r = await api("/api/rules/add", { kind: "titles", pattern: it.pattern, at: part.add_at, text });
        n++;
        return { ...it, pattern: r.pattern, view: r.rule, exFor: null };
      }));
      if (!n) { say(cant ? "These rules can't take a word here: change them under Advanced." : "Every rule leaves it out already."); return; }
      list.replace(next);
      addBox.value = "";
      say(cant ? `Added to ${plural(n, "rule")}; ${plural(cant, "rule")} can't take a word here (change ${cant === 1 ? "it" : "them"} under Advanced).` : "");
      toast(`“${text}” added to ${plural(n, "rule")}: titles with it won't show.`, () => list.replace(before), null, "Undo", 8000);
    } catch (e) { say(e.message, true); }
  };
  addBox.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); putIn(); } });
  for (const t of ["input", "change"]) addBox.addEventListener(t, e => e.stopPropagation());

  // a word looked for: the rules that have it open, its chips light up, and where it is is said
  const opened = new Set();
  const look = () => {
    query = find.value.trim().toLowerCase();
    for (const it of list.items()) {
      const has = !!query && !!it.view && (it.view.parts || []).some(p => p.chips.some(c => c.text.toLowerCase().includes(query)));
      if (has && !it.expanded) { it.expanded = true; opened.add(it); }
      if (!has && opened.has(it)) { it.expanded = false; opened.delete(it); }
    }
    list.redraw();
  };
  find.addEventListener("input", e => { e.stopPropagation(); look(); });
  find.addEventListener("change", e => e.stopPropagation());
  find.addEventListener("keydown", e => {
    if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); }  // not a save in the Filters dialog
    if (e.key === "Escape" && find.value) { e.stopPropagation(); find.value = ""; look(); }
  });

  const update = () => {
    if (!list) return;
    const vs = viewsNow(), sh = shared(), c = titlesCounts(vs, sh);
    const named = list.items().find(it => it.view && it.view.kind === "sentence");
    fill(head, icon("chevron", 15), h("span", { class: "tr-title" }, "Job titles"),
      h("span", { class: "tr-count" }, plural(c.rules, "rule")),
      c.shared ? h("span", { class: "tr-count warn" }, icon("eyeoff", 11), plural(c.shared, "never-show word")) : null);
    fill(sentence, !c.rules ? "No job titles yet: every title shows. Add one below."
      : c.long ? ["Shows a title when one of your ", h("b", {}, plural(c.rules, "rule")), " finds all its words in it",
        named ? [", like “", h("b", {}, named.label || ruleAutoName(named.view)), "”"] : "", ". ",
        c.shared ? [h("b", {}, plural(c.shared, "word")), " hide a title under every rule", c.own ? [", and the rules leave out ",
          h("b", {}, c.own.toLocaleString()), " more of their own"] : "", "."] : ""]
      : ["Shows a title that has the words of one of your ", h("b", {}, plural(c.rules, "job title")), ", in any order."]);
    never.hidden = !sh.length;
    fill(neverChips, sh.map(ch => ruleChip(ch, readonly ? null : () => takeOut(ch.text))));
    const withNot = vs.filter(v => v && v.kind === "sentence" && notWords(v).length).length;
    neverNote.textContent = withNot === c.rules ? `in all ${c.rules} rules` : `in the ${withNot} rules that leave words out`;
    for (const chip of body.querySelectorAll(".tr-never .rchip, .rl .rchip")) {
      const hit = !!query && chip.textContent.toLowerCase().includes(query);
      chip.classList.toggle("hit", hit);
    }
    const inNever = query && sh.some(ch => ch.text.toLowerCase().includes(query));
    const rules = query ? list.items().filter(it => it.view && (it.view.parts || []).some(p => p.chips.some(ch => ch.text.toLowerCase().includes(query)))) : [];
    found.textContent = !query ? "" : !inNever && !rules.length ? `No rule has “${find.value.trim()}”.`
      : [inNever ? "In “Never show”" : "", rules.length ? `${inNever ? "; " : "In "}${plural(rules.length, "rule")}` : ""].join("") + ": lit up below.";
  };

  list = ruleList("titles", patterns, views, { labels, readonly, onDraw: update,
    fold: { name: ruleAutoName, line, hidden } });
  list.redraw();  // with `list` set: the shared words come out of each rule

  fill(never, h("div", { class: "tr-sub" }, icon("eyeoff", 14), h("b", {}, "Never show titles with"), neverNote),
    neverChips, readonly ? null : h("div", { class: "rl-add" }, icon("plus", 14), addBox,
      h("button", { class: "btn", type: "button", onclick: putIn }, "Add to every rule")), msg);
  fill(body, sentence, tryBox, never,
    h("div", { class: "tr-sub" }, icon("layers", 14), h("b", {}, "Rules"),
      h("span", { class: "muted small", title: "Plain words match in any order; “quotes” keep them in order. " +
        "Advanced shows the rules as patterns." }, "a title shows when one rule finds all its words; click one to see or edit them")),
    h("div", { class: "tr-find" }, icon("search", 14), find, found),
    list.el);
  const el = h("div", { class: "tr" + (readonly ? " ro" : "") }, readonly ? null : head, body);
  const setFolded = folded => {
    body.hidden = folded; head.setAttribute("aria-expanded", String(!folded)); el.classList.toggle("folded", folded);
  };
  head.addEventListener("click", () => { const f = !body.hidden; setFolded(f); remember(TITLES_FOLDED, f ? "1" : ""); });
  setFolded(!readonly && remembered(TITLES_FOLDED, "") === "1");
  update();
  return { el, values: list.values, labels: list.labels, add: list.add, flush: list.flush, flash: list.flash, list,
    tryWith: (getFilters, lists) => fill(tryBox, titleTry(getFilters, lists, {
      name: i => { const it = list.items()[i]; return it ? it.label || ruleAutoName(it.view) : ""; },
      view: i => (list.items()[i] || {}).view,
      everywhere: word => shared().some(ch => chipFinds(ch.text, word)) })) };
}
// Whether a chip's words ("sales", "recruit…", "…robot…") are the word a title was found to have ("Recruiter").
function chipFinds(text, word) {
  const t = String(text).toLowerCase().replace(/[“”]/g, ""), w = String(word).toLowerCase();
  const stem = t.replace(/^…|…$/g, "");
  return t.startsWith("…") && t.endsWith("…") ? w.includes(stem) : t.endsWith("…") ? w.startsWith(stem)
    : t.startsWith("…") ? w.endsWith(stem) : w === t;
}
