"use strict";
// "Try a title" on top of the Job titles card: type a job title, or paste several (one per line), and each one says
// Shown or Left out, with the words that decided it lit up in the title: the rule that lets it through, the word that
// hides it and where that word is written, or the rule that came closest and what it still needs (ruletry.py).
// getFilters(): the titles and the words to leave out as they stand in the editors, saved or not. lists: those editors,
// to light up the rule that decides. about: {name(i), view(i), everywhere(word)} of the title rules (title-rules.js).

// A title cut into [text, lit] pieces, each of `words` (found in it ignoring case) lit.
function markPieces(title, words) {
  const low = title.toLowerCase(), lit = new Array(title.length).fill(false);
  for (const w of words || []) {
    const lw = String(w).toLowerCase();
    if (!lw) continue;
    for (let at = low.indexOf(lw); at >= 0; at = low.indexOf(lw, at + lw.length)) lit.fill(true, at, at + lw.length);
  }
  const out = [];
  for (let i = 0; i < title.length; i++) {
    if (out.length && out[out.length - 1][1] === lit[i]) out[out.length - 1][0] += title[i];
    else out.push([title[i], lit[i]]);
  }
  return out;
}

const TRY_LISTS = { exclude_titles: "Leave out titles with", exclude_text: "Leave out postings that mention" };

function tryRow(r, lists, about) {
  const ruleLink = i => h("button", { class: "tt-rule", type: "button", title: "Show this rule below",
    onclick: () => lists.titles && lists.titles.flash(i, true) }, about.name(i));
  const plainWhy = () => r.why.replace(/^(Shown|Left out): /, "");
  const lit = r.shown ? r.hits || [] : r.word ? [r.word] : r.near && r.near.word ? [r.near.word] : [];
  let why;
  if (r.shown && r.rule && r.rule.list === "titles") why = ["let through by ", ruleLink(r.rule.index)];
  else if (r.shown) why = plainWhy();
  else if (r.word && r.rule && r.rule.list === "titles") {
    why = about.everywhere(r.word) ? [`“${r.word}” is in `, h("b", {}, "Never show titles with")]
      : [`“${r.word}” is one of the words `, ruleLink(r.rule.index), " never shows"];
  } else if (r.word && r.rule && TRY_LISTS[r.rule.list]) why = [`“${r.word}” is in `, h("b", {}, TRY_LISTS[r.rule.list])];
  else if (r.near) {
    const v = about.view(r.near.index);
    const miss = (r.near.missing || []).map(k => v && v.parts && v.parts[k] ? some(v.parts[k].chips.map(c => c.text), 3) : "").filter(Boolean);
    why = ["no rule has all its words; closest is ", ruleLink(r.near.index),
      miss.length ? [", which also needs one of ", h("b", {}, miss.join("; and one of "))] : "",
      r.near.word ? [miss.length ? ", and never shows " : ", which never shows ", h("b", {}, `“${r.near.word}”`),
        about.everywhere(r.near.word) ? " (in Never show titles with)" : ""] : ""];
  } else why = plainWhy();
  return h("div", { class: "tt-row " + (r.shown ? "yes" : "no") },
    h("span", { class: "rt-v " + (r.shown ? "yes" : "no") }, icon(r.shown ? "check" : "x", 12), r.shown ? "Shown" : "Left out"),
    h("span", { class: "tt-title" }, markPieces(r.title, lit).map(([t, on]) => on ? h("mark", { class: r.shown ? "in" : "out" }, t) : t)),
    h("span", { class: "tt-why" }, why));
}

function titleTry(getFilters, lists, about) {
  const input = h("textarea", { rows: 1, class: "tt-in", spellcheck: "false", "aria-label": "Try a job title",
    placeholder: "Try a job title, e.g. Staff Data Engineer (or paste several, one per line)" });
  const out = h("div", { class: "rt-out tt-out small", role: "status", "aria-live": "polite" });
  let timer = 0, seq = 0;
  const grow = () => { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight + 2, 220) + "px"; };
  const run = async () => {
    const titles = input.value.split("\n").map(t => t.trim()).filter(Boolean), n = ++seq;
    if (!titles.length) return fill(out);
    try {
      const filters = getFilters();
      const results = titles.length === 1
        ? [{ title: titles[0], ...await api("/api/rules/try", { title: titles[0], filters }) }]
        : (await api("/api/rules/try", { titles, filters })).results;
      if (n !== seq) return;
      fill(out, results.map(r => tryRow(r, lists, about)));
      const one = results.length === 1 && results[0].rule;
      if (one && lists[one.list]) lists[one.list].flash(one.index);
    } catch (e) { if (n === seq) fill(out, h("span", { class: "error" }, e.message)); }
  };
  input.addEventListener("input", e => { e.stopPropagation(); grow(); clearTimeout(timer); timer = setTimeout(run, 350); });
  input.addEventListener("change", e => e.stopPropagation());
  input.addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.shiftKey && !input.value.includes("\n")) { e.preventDefault(); e.stopPropagation(); clearTimeout(timer); run(); }
  });
  return h("div", { class: "rtry" }, h("div", { class: "rt-in" }, icon("search", 14), input), out,
    h("div", { class: "help" }, "Checks the title alone; on Today a posting's text is checked against what it mustn't mention too."));
}
