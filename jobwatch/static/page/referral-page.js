"use strict";
// One person as a slim row of three lines: avatar, name, their choice as one pill (Ask? / ★ Ask first / Skip: refPill) and a
// details button; their title (the whole of it on hover); how close you are and, in accent, their note (one line each, cut with
// an ellipsis). A click on the avatar, name, pill, note line or button opens their details (openRefPerson, the pill on the editor).
// ctx: tokens (the search words to mark), rate, people (the siblings the details step through) and company (null for someone
// left out: their pill says Skip and changes them back).
function refPerson(p, ctx) {
  const { tokens, rate } = ctx;
  const open = () => openRefPerson(ctx.people || [p], Math.max(0, (ctx.people || [p]).indexOf(p)), ctx);
  const more = h("button", { class: "btn ghost pp-notebtn" + (p.note ? " has" : ""), type: "button", "aria-label": "Open the details and note for " + p.name,
    title: p.note ? "Note: " + p.note : "Details and a note", onclick: open }, icon("note", 14));
  const act = p.from_file ? h("div", { class: "pp-act" }, h("span", { class: "small muted", title: "In your watchlist file (connections_skip): edit it there" }, "in your file"), more)
    : h("div", { class: "pp-act" }, refPill(p, rate, open), more);
  // someone added by hand has the tag beside the name, so their line says what else is known of how close you are (else when they were added)
  const ties = p.by_hand ? (p.why || "").replace(/;?\s*added by hand/, "").replace(/^;\s*/, "") : p.why;
  const why = p.by_hand ? (ties ? refWhy(ties) : refAdded(p.added_at) ? "added " + refAdded(p.added_at) : "") : p.why ? refWhy(p.why) : "no messages or endorsements";
  return h("div", { class: "ref-p" + (p.verdict === "use" ? " use" : ""), style: `--h:${nameHue(p.name)}` },
    h("button", { class: "ref-avbtn", type: "button", tabindex: "-1", "aria-hidden": "true", onclick: open }, refAvatar(p.name)),
    h("div", { class: "pp-name" }, p.thread || p.url ? contactName(p, "pp-namebtn pp-namelink", h("span", { class: "plink-text" }, marked(p.name, tokens)))
      : h("button", { class: "pp-namebtn", type: "button", title: p.name + ": details and a note", "aria-label": p.name + ": details and a note", onclick: open }, marked(p.name, tokens)),
      p.by_hand ? h("span", { class: "chip ref-hand", title: "Added by hand: not one of your LinkedIn connections" }, "added by hand") : null),
    act,
    h("div", { class: "pp-sub", title: p.position || "" }, p.position ? marked(p.position, tokens) : h("span", { class: "muted" }, "no title listed")),
    h("button", { class: "pp-sub2", type: "button", title: [why, p.note && "Note: " + p.note].filter(Boolean).join("\n"), onclick: open },
      h("span", { class: "pp-why small muted" }, why), p.note ? h("span", { class: "pp-notetxt" }, p.note) : null));
}
// The Company tab's "Careers ↗" chip, next to the company's name: its job board or careers site in a new tab (kind "search": a
// web search for its careers page). careers: { url, kind } from the server (see company.careers).
function careersChip(name, careers) {
  if (!careers) return null;
  const search = careers.kind === "search";
  const tip = search ? `Search careers: look for ${name}'s careers page on the web, in a new tab` : `Open ${name} careers in a new tab`;
  return h("a", { class: "co-careers", href: careers.url, target: "_blank", rel: "noopener noreferrer", title: tip, "aria-label": tip },
    search ? "Search careers" : "Careers", h("span", { "aria-hidden": "true" }, " ↗"));
}
// One company: logo, name and "3 people you know", the good-fits pill with the not-scored and open counts (all
// a card with no good fit has of the jobs), the best three jobs and "+ 8 more", the first three people, and the two buttons
// pinned to the foot ("See the 23 good fits", "+ 8 more people"). A card is as tall as its content needs and the cards in a
// row of the grid are as tall as the tallest of them; no room is kept for what a company doesn't have. Every text is cut with
// an ellipsis (the whole of it on hover).
function refCard(c, ctx, i) {
  const { sum } = c, { tokens, rate } = ctx, words = refLabels(sum), people = refPeopleWords(c);
  const go = start => () => { const list = ctx.navigable(), at = list.findIndex(x => x.key === c.key); if (at >= 0) openRefJobs(list, at, start, rate); };
  const reg = (start, el) => { refButtons.set(c.key + ":" + start, el); el.onclick = go(start); return el; };
  const stage = sum.stage;
  // the name and the logo take you to the Company tab, as a company on a Today card does (no dialog)
  const toCompany = { href: "#company/" + encodeURIComponent(c.name), title: `See everything at ${c.name}`, "aria-label": `${c.name}: everything tracked there`,
    onclick: e => { e.preventDefault(); e.stopPropagation(); openCompany(c.name); } };
  const jobs = h("div", { class: "ref-jobs" },
    h("div", { class: "ref-jhead" }, h("button", { class: "ref-n" + (sum.good ? "" : " none"), type: "button", onclick: go("jobs"),
      title: `A good fit is a job you queued or applied to, or one with a fit score of ${c.cut} or more (${c.cutSet ? "your Fit minimum" : "the default: you have not set a Fit minimum"}), whose title your filters do not turn down.${sum.good ? "" : " None yet: the other jobs are a click away."} Click for the list.` }, words.good),
    words.unscored ? h("span", { class: "small muted", title: "No fit score yet, so not counted as good fits: the scorer reaches them in time, or Read posting scores one" }, words.unscored) : null,
    words.of ? h("span", { class: "ref-of", title: `${sum.total} open jobs at ${c.name} in all: the rest score below ${c.cut}, are not scored yet or are not a title you look for` }, words.of) : null),
    sum.top.map(refJob),
    words.more ? h("div", { class: "ref-soft", title: "More good fits: they are in the list" }, words.more) : null,
    // the jobs no count above holds: their postings left the board once; a click lists them (nothing is left out without a word)
    words.checking ? reg("checking", h("button", { class: "ref-checking small muted", type: "button", "aria-haspopup": "dialog",
      title: `Their postings left ${c.name}'s board once and are not counted as open or as good fits until jobwatch looks again. Click to see them.` }, words.checking)) : null);
  const list = h("div", { class: "ref-people" }, c.shown.slice(0, REF_CAP).map(p => refPerson(p, { tokens, rate, people: c.people, company: c })));
  const foot = h("div", { class: "ref-foot" },
    reg("jobs", h("button", { class: "btn ref-all", type: "button", "aria-haspopup": "dialog",
      title: `The good fits at ${c.name}, with the jobs you applied to or queued, the ones not scored yet and all of them a tab away` }, words.button)),
    reg("people", h("button", { class: "btn ref-more", type: "button", "aria-haspopup": "dialog", title: `Everyone you know at ${c.name}, with search` },
      people.more || people.all)));
  return h("article", { class: "card ref " + refAccent(stage), style: `--i:${Math.min(i, 12)};--h:${nameHue(c.name)}` },
    stage ? h("span", { class: "ref-ribbon", title: `Your furthest job here: ${(REF_STAGES[stage] || STAGE_NAMES[stage] || stage).toLowerCase()}` }, REF_STAGES[stage] || STAGE_NAMES[stage] || stage) : null,
    h("div", { class: "ref-top" },
      h("a", { class: "ref-logo", ...toCompany, tabindex: "-1" }, monogram(c.name)),
      h("a", { class: "ref-name", ...toCompany }, marked(c.name, tokens)),
      // a small + to add someone here, then just the people icon and the count, at the right of the name's row; the words are the label and the tooltip
      ctx.add ? addPersonButton(c.name, "ref-addcard") : null,
      reg("overview", h("button", { class: "ref-know", type: "button", "aria-haspopup": "dialog", "aria-label": people.known,
        title: `${people.known} at ${c.name}: open the list` }, icon("users", 12), h("span", { "aria-hidden": "true" }, String(c.people.length))))),
    jobs, list, foot);
}
// What a first-time person sees with no LinkedIn data yet: what Referrals is, how to get the data in, what happens next.
function refFirstRun() {
  return h("div", { class: "empty ref-first" }, icon("users", 34),
    h("h2", {}, "See who you know at the companies you're tracking"),
    h("p", {}, "Referrals lists the people from your LinkedIn connections who work at a company with a job you are tracking, so you can ask one of them " +
      "for a referral before you apply. It starts once jobwatch has your LinkedIn data. It is read on this computer only."),
    h("ol", {},
      h("li", {}, "On LinkedIn, open Settings → Data privacy → Get a copy of your data and ask for your connections (the full archive also tells jobwatch " +
        "whom you talk to, so those people come first). LinkedIn emails you a .zip."),
      h("li", {}, "Upload that .zip (or just its Connections.csv) in ", h("a", { href: "#settings/people" }, "Settings → People & pay"), "."),
      h("li", {}, "Come back here: each company with a tracked job and someone you know gets a card, with its best-fitting jobs and those people.")),
    h("p", {}, "Someone who isn't on LinkedIn (a friend, an ex-colleague)? Add them by hand with ", h("b", {}, "Add a person"), " above: it works without any LinkedIn data."),
    h("p", { class: "small muted" }, "Companies and their jobs come from the boards you watch (",
      h("a", { href: "#settings/search" }, "Settings → Your search"), ")."));
}
// What shows when you have connections but none works at a company with a tracked job.
function refNoCompany() {
  return h("div", { class: "empty ref-first" }, icon("inbox", 30),
    h("p", {}, "None of the people you know works at a company with a job you are tracking yet."),
    h("p", { class: "small muted" }, "Add the companies you are interested in (",
      h("a", { href: "#settings/search" }, "Settings → Your search"), "), then check for new jobs. Their cards appear here as soon as a tracked job is at a company where you know someone."),
    h("div", { class: "row", style: "justify-content:center" }, checkNowButton()));
}
const REF_HEAD = state => pipHead("referrals", pagehead("Referrals", "People you know (your LinkedIn connections, and anyone you add by hand) at the companies you're tracking: a referral gets read before " +
  "an application does. Set each person to Ask first or Skip with the pill beside their name."), state);

async function renderReferrals() {
  await dataTab(loadCtx(), "/api/referrals", { what: "the people you know", kind: "referrals", head: REF_HEAD(), draw: drawReferrals,
    skeleton: [h("div", { class: "skel skel-row", "aria-hidden": "true" }), skelCards(6)] });
}

function drawReferrals(d) {
  const head = REF_HEAD({ connections: d.has_connections, companies: d.has_connections ? refCompanies(d).length : 0 });
  // "Add a person": someone who isn't a LinkedIn connection (a friend, an ex-colleague); the first button of the toolbar, with or without LinkedIn data
  const addBtn = h("button", { class: "btn primary ref-add", type: "button", "aria-haspopup": "dialog",
    title: "Add someone you know who isn't a LinkedIn connection: a friend, an ex-colleague, someone you met", onclick: () => openAddPerson() }, icon("plus", 14), "Add a person");
  if (!d.has_connections) return put(head, h("div", { class: "ref-bar" }, addBtn), refFirstRun());
  // Saves one person's choice. A new Skip says so, with Undo for 8 seconds; any other change says "Saved" (quiet: the note's own save says it too).
  const rate = async (p, verdict, note, quiet) => {
    const before = { verdict: p.verdict, note: p.note };
    try {
      await rateContact(p.key, verdict, note);
      p.verdict = verdict === "clear" ? "" : verdict;  // a dialog still open keeps this list; the page behind is redrawn from the server
      p.note = verdict === "clear" ? "" : (note || "").trim();
      if (verdict === "skip" && before.verdict !== "skip") skippedToast(p, before, async () => { p.verdict = before.verdict; p.note = before.note; await render(); });
      else if (!quiet) toast("Saved");
      await render();
    } catch (e) { toast(e.message); }
  };
  const legend = remembered("referrals.legend", "") === "1" ? null : h("div", { class: "ref-legend", role: "note" },
    h("span", { class: "ref-pill use" }, REF_STATES.use.pill), "listed first in \"You know\" lines and referral drafts",
    h("span", { class: "ref-pill skip" }, REF_STATES.skip.pill), "never suggested: they move to Not suggested, undo anytime",
    h("span", { class: "small" }, "Click a pill to change it."),
    h("button", { class: "btn ghost ref-gotit", type: "button", "aria-label": "Hide this explanation", title: "Hide this explanation (it stays hidden)",
      onclick: () => { remember("referrals.legend", "1"); legend.remove(); } }, "Got it"));
  const companies = refCompanies(d), left = d.skipped;
  refNames = [...new Set(companies.map(c => c.name))].sort((a, b) => a.localeCompare(b));
  const grid = h("div", { class: "cards ref-grid" }), moreHost = h("div", { class: "ref-morehost" }), foldHost = h("div"), noteHost = h("div");
  const total = h("span", { class: "ref-total small muted", "aria-live": "polite" });
  let shown = [], drawn = false;
  const navigable = () => shown.filter(c => c.jobs.length);
  const draw = () => {
    refButtons.clear();
    const tokens = searchTokens(refView.q);
    shown = refVisible(companies, refView);
    const ctx = { tokens, rate, navigable, add: true };
    // a long list shows REF_PAGE cards at a time (the cards are equal in height, so more is a button, not a long scroll to build)
    const hidden = refView.noGood ? refHidden(companies, refView) : [], quiet = companies.filter(refNoGoodFits).length;
    fill(grid, shown.length ? shown.slice(0, refView.limit).map((c, i) => refCard(c, ctx, i))
      : !companies.length ? refNoCompany()
      : hidden.length && !refView.q.trim() ? emptyState(`Every company here has no good fits (${hidden.length} hidden).`,
        h("button", { class: "btn ref-showmore", type: "button", onclick: () => setNoGood(false) }, "Show them"))
      : emptyState(refView.q.trim() ? (left.some(p => personMatches(p, tokens)) ? `No company card matches '${refView.q.trim()}'; the people it finds are under Not suggested below.`
        : `No one matches '${refView.q.trim()}'`) : "No one matches these filters."));
    // what the filter is doing, in words: a search that matches a company it hides says so; many quiet companies offer to hide them
    fill(noteHost,
      refView.q.trim() && hidden.length ? h("div", { class: "ref-hint ref-nofit ref-hidden" },
        `${plural(hidden.length, "match", "matches")} hidden by 'no good fits'. `,
        h("button", { class: "btn ref-showmore", type: "button", onclick: () => setNoGood(false) }, hidden.length === 1 ? "Show it" : "Show them")) : null,
      !refView.noGood && quiet && quiet / companies.length > .25 ? h("div", { class: "ref-hint ref-nofit ref-quiet" },
        `${plural(quiet, "company", "companies")} ${quiet === 1 ? "has" : "have"} no good fits: hide them? `,
        h("button", { class: "btn ref-showmore", type: "button", onclick: () => setNoGood(true) }, "Hide them")) : null);
    fill(moreHost, shown.length > refView.limit ? h("button", { class: "btn ref-showmore", type: "button",
      onclick: () => { refView.limit += REF_PAGE; draw(); } }, `Show ${Math.min(REF_PAGE, shown.length - refView.limit)} more companies (${shown.length - refView.limit} not shown)`) : null);
    grid.classList.toggle("again", drawn);
    drawn = true;
    total.textContent = refCount(shown, companies.length, hidden.length);
    // a search finds the people left out too: the section opens by itself with them, the muted Skip pill on each
    const lefts = left.filter(p => personMatches(p, tokens)).sort(refPeopleOrder), searching = tokens.length > 0;
    fill(foldHost, lefts.length ? h("details", { class: "fold ref-fold", open: refView.foldOpen || searching, ontoggle: e => { if (!searching) refView.foldOpen = e.target.open; } },
      h("summary", { title: "People you chose Skip for, or listed under connections_skip in your watchlist file. Open one to bring them back." }, `Not suggested (${lefts.length})`),
      h("div", { class: "ref-left again" }, lefts.slice(0, refView.leftLimit).map(p => refPerson(p, { tokens, rate, restore: true, people: lefts, company: null }))),
      lefts.length > refView.leftLimit ? h("button", { class: "btn ref-showmore", type: "button",
        onclick: () => { refView.leftLimit += REF_ROWS; draw(); } }, `Show ${Math.min(REF_ROWS, lefts.length - refView.leftLimit)} more (${lefts.length - refView.leftLimit} not shown)`) : null) : null);
  };
  const restart = () => { refView.limit = REF_PAGE; refView.leftLimit = REF_ROWS; };  // a new search, filter or order starts at the top
  const input = h("input", { type: "text", class: "ref-q", placeholder: "Search name, company or title", autocomplete: "off", spellcheck: "false",
    "aria-label": "Search people by name, company or title" });
  input.value = refView.q;
  const clear = h("button", { class: "ref-clear", type: "button", "aria-label": "Clear the search", title: "Clear (Esc)", hidden: !refView.q,
    onclick: () => { setQ(""); input.focus(); } }, icon("x", 13));
  const setQ = v => { refView.q = v; input.value = v; clear.hidden = !v; remember("referrals.q", v); restart(); draw(); };
  input.addEventListener("input", () => { refView.q = input.value; clear.hidden = !input.value; remember("referrals.q", input.value); restart(); draw(); });
  input.addEventListener("keydown", e => {
    if (e.key !== "Escape") return;
    if (input.value) { e.stopPropagation(); setQ(""); } else input.blur();
  });
  refSearchBox = input;
  const sort = h("select", { class: "ref-sort", "aria-label": "Sort people", title: "Sort the people" },
    Object.entries(REF_SORTS).map(([k, v]) => h("option", { value: k }, v)));
  sort.value = refView.sort;
  sort.onchange = () => { refView.sort = sort.value; remember("referrals.sort", sort.value); restart(); draw(); };
  const toggle = (key, label, title) => {
    const b = toggleChip(label, refView[key], title, on => { refView[key] = on; setToggle(b, on); restart(); draw(); });
    return b;
  };
  // "Hide companies with no good fits": remembered in this browser; a company with an application in flight or a person you set to Ask first is never hidden
  const noGoodChip = toggleChip("Hide companies with no good fits", refView.noGood,
    "Hide the companies whose card reads 'No good fit yet'. One you queued or applied to a job at, or with a person you set to Ask first, stays.",
    on => setNoGood(on), { class: "ref-nogood" });
  const setNoGood = v => {
    refView.noGood = v; remember("referrals.nogood", v ? "1" : "");
    setToggle(noGoodChip, v);
    restart(); draw();
  };
  // "Not suggested (N)": the way back to the people set to Skip (hidden when there are none): opens that section and goes to it
  const notSugChip = left.length ? h("button", { class: "chip toggle ref-notsug", type: "button", title: "People you chose Skip for: they wait here, and one click on a pill brings them back",
    onclick: () => { refView.foldOpen = true; draw(); const f = foldHost.querySelector("summary"); f?.scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" }); f?.focus(); } },
    `Not suggested (${left.length})`) : null;
  draw();
  put(head, legend,
    companies.length || left.length ? h("div", { class: "ref-bar" }, addBtn,
      h("div", { class: "ref-search" }, icon("search", 15), input, h("kbd", { title: "Press / to search" }, "/"), clear),
      sort, toggle("ask", "Ask first", "Only the people you set to Ask first"),
      toggle("working", "Working a job", "Only the companies where you queued or applied to a job"), noGoodChip, notSugChip, total)
      : h("div", { class: "ref-bar" }, addBtn),
    noteHost,
    d.min_fit_set === false && companies.length ? h("div", { class: "ref-hint ref-nofit ref-nomin" },
      `You have not set a Fit minimum, so a job counts as a good fit from a score of ${d.min_fit} (the default). Set your own in `,
      h("a", { href: "#settings/search" }, "Settings → Your search"), ".") : null,
    grid, moreHost, foldHost);
}

