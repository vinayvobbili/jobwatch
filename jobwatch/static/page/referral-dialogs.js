"use strict";
// The shell of every Referrals dialog: a large dialog (rank-dialog's frame) over the page for one of n siblings; at: which it
// opens on. Esc and a click outside close it, the arrow keys go to the previous or next sibling (not while typing in a box),
// Tab stays inside, and focus goes back to o.back(i), the button it was opened from. o.noun names the siblings ("company").
// o.draw(i, put, head, close) builds one: head(lead, title, sub) is its header (with "3 of 12" and the arrows) and
// put(label, ...kids) puts the header and the rest in the dialog. A job's details open above it, and a dialog opened from
// another one takes the keys while it is on top. o.count() (when given) says how many siblings there are now, for a list that
// changes while the dialog is open. Returns { close, redraw, show(i) }.
function refFrame(n, at, o) {
  const shade = h("div", { class: "overlay rank-shade ref-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog rank-dialog ref-dialog", role: "dialog", "aria-modal": "true", tabindex: "-1" });
  let cur = at;
  const size = () => (o.count ? o.count() : n);
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true); refClosers.delete(close);
    const back = o.back && o.back(cur);
    if (back && back.isConnected) back.focus();
  };
  refClosers.add(close);
  const step = (label, to, text) => h("button", { class: "btn ghost rk-arrow", type: "button", "aria-label": label,
    title: label + " (arrow key)", disabled: to < 0 || to >= size(), onclick: () => show(to) }, text);
  const head = (lead, title, sub) => h("div", { class: "rk-head" }, lead,
    h("div", { class: "rk-title" }, h("h2", {}, title), h("div", { class: "muted small" }, sub)),
    h("div", { class: "rk-step" }, step(`Previous ${o.noun}`, cur - 1, "‹"),
      h("span", { class: "rk-count", "aria-live": "polite" }, `${size() ? cur + 1 : 0} of ${size()}`), step(`Next ${o.noun}`, cur + 1, "›")),
    closeButton(close));
  const show = i => {
    cur = Math.max(0, Math.min(i, size() - 1));
    o.draw(cur, (label, ...kids) => { fill(box, ...kids); box.setAttribute("aria-label", label); }, head, close);
    box.focus();
  };
  const keys = e => {
    if (topDialog() !== shade) return;  // a job's details, or another of these, is open on top: it takes the keys
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "/" && !e.target.closest?.("input, textarea, select")) {
      const box2 = [...box.querySelectorAll(".ref-jq")].find(i => !i.hidden);
      if (box2) { e.preventDefault(); e.stopImmediatePropagation(); box2.focus(); }
    } else if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && !e.target.closest?.("input, textarea, select, .ref-seg")) {  // the choice's own keys
      const to = rankStep(cur, size(), e.key);
      if (to !== cur) { e.preventDefault(); show(to); }
    } else if (e.key === "Tab") trapTab(box, e);
  };
  document.addEventListener("keydown", keys, true);
  shade.append(box);
  document.body.append(shade);
  show(at);
  return { close, redraw: () => show(cur), show };
}
// -- people added by hand: someone who isn't a LinkedIn connection (a friend, an ex-colleague, someone met in person). They are kept
// in jobwatch's own state (never in the LinkedIn file, which a fresh export overwrites) and listed like any connection: the same
// Ask? / Ask first / Skip pill, the same "You know" lines, matched to a company by its name however it is spelled. One large dialog
// adds or edits one (openPersonForm); an added person's dialog has Edit and Delete (a connection can only be skipped).
const REACH_PICK = [["whatsapp", "WhatsApp"], ["text", "Text"], ["email", "Email"], ["phone", "Phone"], ["in person", "In person"]];
const REACH_LABEL = Object.fromEntries(REACH_PICK);
// The company names the autocomplete offers before anything is typed: the cards on the page (set by renderReferrals).
let refNames = [];
// "Added Nov 2026", from an ISO time ("" when there is none).
const refAdded = at => { const m = /^(\d{4})-(\d{2})/.exec(at || ""); return m ? `${MONTHS[m[2] - 1]} ${m[1]}` : ""; };
// Every Referrals dialog still open, so one that is changed under them (a person removed) can close them all.
const refClosers = new Set();
const closeRefDialogs = () => [...refClosers].forEach(close => close());
// The large dialog that adds a person (o.person: null) or changes one added by hand (o.person: them). o.company fills the company in,
// o.names are company names to suggest (more are looked up as you type; any text is allowed), and o.done(saved) runs once saved. Esc and a
// click outside close it, Tab stays inside, and focus goes back to the button that opened it. Name and company are required; someone already
// listed with that name at that company is flagged as you type ("Already in your connections") and not saved.
function openPersonForm(o = {}) {
  const editing = o.person || null, opener = document.activeElement, v = editing || {};
  const shade = h("div", { class: "overlay rank-shade ref-shade person-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog rank-dialog ref-dialog person-dialog", role: "dialog", "aria-modal": "true", tabindex: "-1",
    "aria-label": editing ? `Change ${editing.name}` : "Add a person" });
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true); refClosers.delete(close);
    if (opener && opener.isConnected) opener.focus();
  };
  const keys = e => {
    if (topDialog() !== shade) return;  // a toast or another dialog on top takes the keys
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "Tab") trapTab(box, e);
  };
  const names = h("datalist", { id: "addp-companies" }, refNames.map(n => h("option", { value: n })));
  const text = (key, ph, extra = {}) => { const i = h("input", { type: "text", name: key, placeholder: ph, autocomplete: "off", spellcheck: "false", ...extra }); i.value = v[key] || ""; return i; };
  const f = { name: text("name", "Jane Doe", { maxlength: 120, "aria-required": "true" }),
    company: text("company", "Globex", { maxlength: 120, list: "addp-companies", "aria-required": "true" }),
    title: text("title", "Staff Engineer (optional)", { maxlength: 120 }),
    url: text("url", "linkedin.com/in/jane-doe (optional)", { inputmode: "url" }),
    email: text("email", "jane@example.com (optional)", { inputmode: "email" }), phone: text("phone", "(optional)", { inputmode: "tel" }) };
  f.title.value = v.position || "";
  f.company.value = v.company || o.company || "";
  const note = h("textarea", { class: "ref-note", name: "note", rows: 3, maxlength: 200, placeholder: "e.g. not on LinkedIn; met at a meetup; worked together at Initech" });
  note.value = v.about || "";
  let reach = v.reach || "";
  const picks = h("div", { class: "addp-reach", role: "radiogroup", "aria-label": "How you reach them" }, REACH_PICK.map(([k, label]) =>
    h("button", { class: "chip toggle" + (k === reach ? " on" : ""), type: "button", role: "radio", "data-reach": k, "aria-checked": String(k === reach),
      title: k === reach ? "Click again to clear" : `You reach them by ${label.toLowerCase()}`,
      onclick: () => { reach = reach === k ? "" : k; for (const b of picks.children) { const on = b.dataset.reach === reach; b.classList.toggle("on", on); b.setAttribute("aria-checked", String(on)); } } }, label)));
  const err = Object.fromEntries(["name", "company"].map(k => [k, h("div", { class: "addp-err small error", role: "alert", hidden: true })]));
  const dupBox = h("div", { class: "addp-dup", role: "status", hidden: true });
  const formErr = h("div", { class: "addp-err small error", role: "alert", hidden: true });
  const save = h("button", { class: "btn primary", type: "submit" }, editing ? "Save" : "Add person");
  let dup = null, asked = 0, timer = 0;
  // asks the server whether this name is already listed at this company; the newest answer wins
  const looksDuplicate = () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const name = f.name.value.trim(), co = f.company.value.trim(), n = ++asked;
      let found = null;
      if (name && co) { try { found = (await api(`/api/referrals/duplicate?name=${encodeURIComponent(name)}&company=${encodeURIComponent(co)}`)).duplicate; } catch { found = null; } }
      if (n !== asked) return;
      dup = found && !(editing && found.name.toLowerCase() === editing.name.toLowerCase()) ? found : null;
      dupBox.hidden = !dup;
      dupBox.textContent = dup ? `Already ${dup.by_hand ? "added by hand" : "in your connections"}: ${dup.name} at ${dup.company}.` : "";
      f.name.setAttribute("aria-invalid", String(!!dup));
      save.disabled = !!dup;
    }, 250);
  };
  // more company names as you type: the tracked ones that match
  let looked = 0;
  f.company.addEventListener("input", async () => {
    looksDuplicate();
    const q = f.company.value.trim(), n = ++looked;
    if (q.length < 2) return;
    try {
      const found = await api(`/api/companies?q=${encodeURIComponent(q)}`);
      if (n === looked) fill(names, [...new Set([...found.map(c => c.name), ...refNames])].map(c => h("option", { value: c })));
    } catch { /* the page's own names stay */ }
  });
  f.name.addEventListener("input", looksDuplicate);
  const check = () => {
    let first = null;
    for (const k of ["name", "company"]) {
      const bad = !f[k].value.trim();
      err[k].hidden = !bad;
      err[k].textContent = bad ? (k === "name" ? "Their name is needed." : "Where they work is needed.") : "";
      f[k].setAttribute("aria-invalid", String(bad));
      if (bad && !first) first = f[k];
    }
    if (first) first.focus();
    return !first;
  };
  const submit = async e => {
    e.preventDefault();
    formErr.hidden = true;
    if (!check() || dup) return;
    save.disabled = true;
    buttonBusy(save, "Saving…");  // the label goes back below on a failure; on success the dialog closes
    const body = { name: f.name.value, company: f.company.value, title: f.title.value, note: note.value, reach, url: f.url.value, email: f.email.value, phone: f.phone.value };
    try {
      const saved = editing ? await api("/api/referrals/person", { who: editing.key, ...body }) : await api("/api/referrals/add", body);
      close();
      await o.done(saved, editing);
    } catch (x) {
      formErr.textContent = x.message; formErr.hidden = false; save.disabled = !!dup; save.textContent = editing ? "Save" : "Add person";
      if (/^Already /.test(x.message)) { dupBox.hidden = false; dupBox.textContent = x.message; }
    }
  };
  const row = (label, input, help, ...extra) => h("label", { class: "addp-f" }, h("span", { class: "addp-l" }, label), input, ...extra, help ? h("span", { class: "small muted" }, help) : null);
  document.addEventListener("keydown", keys, true);
  refClosers.add(close);
  fill(box,
    h("div", { class: "rk-head" }, h("div", { class: "ref-av addp-av", "aria-hidden": "true" }, icon("users", 22)),
      h("div", { class: "rk-title" }, h("h2", {}, editing ? `Change ${editing.name}` : "Add a person"),
        h("div", { class: "muted small" }, editing ? "Added by hand: not from LinkedIn." : "Someone you know who isn't a LinkedIn connection: a friend, an ex-colleague, someone you met.")),
      closeButton(close)),
    h("form", { class: "ref-list over", novalidate: true, onsubmit: submit }, h("div", { class: "ref-over" },
      h("section", { class: "ref-sec" }, h("h3", {}, "Who"),
        h("div", { class: "addp-grid" },
          row("Name *", f.name, null, err.name), row("Company *", f.company, "Any spelling of a tracked company's name matches (Globex, Globex Corporation).", names, err.company),
          row("Title", f.title)),
        dupBox),
      h("section", { class: "ref-sec" }, h("h3", {}, "How you reach them"),
        picks, h("div", { class: "small muted" }, "Shown beside their name on the cards. Pick one, or leave it and say how in the note.")),
      h("section", { class: "ref-sec" }, h("h3", {}, "How you know them"),
        note, h("div", { class: "small muted" }, "A few words, shown on the card and beside their name (up to 200 characters).")),
      h("section", { class: "ref-sec" }, h("h3", {}, "Contact details (optional)"),
        h("div", { class: "addp-grid" }, row("LinkedIn link", f.url), row("Email", f.email), row("Phone", f.phone))),
      formErr,
      h("div", { class: "row addp-actions" }, save, h("button", { class: "btn", type: "button", onclick: close }, "Cancel"),
        h("span", { class: "small muted" }, "Kept in jobwatch on this computer, apart from your LinkedIn file."))
    )));
  shade.append(box);
  document.body.append(shade);
  f.name.focus();
}
// Add a person from anywhere (the Referrals toolbar, a company card, the Company tab); company fills the company field in.
function openAddPerson(company = "") {
  openPersonForm({ company, names: refNames, done: personAdded });
}
// After a person is added: "Added NAME at COMPANY. Undo" for 8 seconds, and a word when no job you track is at that company yet (so
// they have no card yet); the page behind is drawn again.
async function personAdded(got) {
  const where = got.tracked ? "" : ` No job you track is at ${got.company} yet: they show on its card once one is.`;
  toast(`Added ${got.name} at ${got.company}.${where}`, async () => {
    try { await api("/api/referrals/remove", { who: got.key }); } catch (e) { toast(e.message); return; }
    await render();
  }, "win", "Undo", 8000);
  await render();
}
// "+ Add" for a company: opens the add dialog with it filled in.
function addPersonButton(company, cls = "") {
  return h("button", { class: `btn ghost ref-addbtn ${cls}`.trim(), type: "button", "aria-haspopup": "dialog", title: `Add someone you know at ${company}, even if they aren't on LinkedIn`,
    "aria-label": `Add a person at ${company}`, onclick: () => openAddPerson(company) }, icon("plus", 12), cls === "ref-addcard" ? null : "Add");
}
// Change a person added by hand, from their dialog. Saved, they are updated in place (redraw: the dialog again; the lists behind share the
// object); one moved to another company closes the Referrals dialogs instead (close), since the company they were listed under is out of date.
function changeAdded(p, redraw, close) {
  openPersonForm({ person: p, names: refNames, done: async saved => {
    const moved = saved.company !== p.company;
    Object.assign(p, saved);
    toast("Saved");
    if (moved) close(); else redraw();
    await render();
  } });
}
// Delete a person added by hand: they go at once with "Removed NAME. Undo" for 8 seconds (Undo puts them back as they were, on the day
// they were added, with their choice). The Referrals dialogs close, since the lists in them are out of date.
async function removeAdded(p) {
  let gone;
  try { gone = await api("/api/referrals/remove", { who: p.key }); } catch (e) { toast(e.message); return; }
  closeRefDialogs();
  toast(`Removed ${gone.name}.`, async () => {
    try {
      const back = await api("/api/referrals/add", { name: gone.name, company: gone.company, title: gone.position, note: gone.about, reach: gone.reach,
        url: gone.url, email: gone.email, phone: gone.phone, added_at: gone.added_at });
      if (gone.verdict) await rateContact(back.key, gone.verdict, "");
    } catch (e) { toast(e.message); return; }
    await render();
  }, "onward", "Undo", 8000);
  await render();
}
// A company's overview (the dialog's first tab): the counts, what you are working there, the best good fits, the people you
// know, what is kept of its health, and the way to its page. go(tab) switches tab; close shuts the dialog.
const REF_HEALTH = { listing: "Listing", stage: "Stage", raised: "Raised", revenue: "Revenue", headcount: "Headcount", layoffs: "Layoffs",
  rating: "Rating", risk: "Risk", as_of: "As of" };
function refOverview(c, ctx, go, close) {
  const live = c.jobs.filter(j => REF_LIVE.includes(j.status)).sort(byFit), health = c.health || {};
  const tile = (n, label) => h("div", { class: "ref-tile" }, h("b", {}, n), h("span", {}, label));
  const sec = (title, ...kids) => h("section", { class: "ref-sec" }, h("h3", {}, title), ...kids);
  const more = (label, tab) => h("button", { class: "btn ref-all", type: "button", onclick: () => go(tab) }, label);
  const rows = Object.entries(REF_HEALTH).filter(([k]) => health[k]).map(([k, label]) => h("div", { class: "ref-fact" }, h("span", {}, label), h("b", {}, health[k])));
  return [
    h("div", { class: "ref-tiles" }, tile(c.people.length, c.people.length === 1 ? "person you know" : "people you know"),
      tile(c.sum.good, c.sum.good === 1 ? "good fit" : "good fits"), tile(live.length, "applied or queued"), tile(c.sum.total, "open jobs"),
      c.sum.checking ? tile(c.sum.checking, "may have closed") : null),
    sec("Applications and interviews here", live.length ? live.map(j => refRow(j, [])) : h("div", { class: "muted small" }, "Nothing queued or applied to here yet.")),
    sec("The best good fits", c.sum.top.length ? [c.sum.top.map(j => refRow(j, [])), c.sum.good > c.sum.top.length ? more(`All ${c.sum.good} good fits`, "good") : null]
      : h("div", { class: "muted small" }, "No good fit yet: the not-scored jobs are a tab away."), null),
    sec("People you know", c.people.slice(0, 6).map(p => refPerson(p, ctx)), c.people.length > 6 ? more(`All ${c.people.length} people`, "people") : null),
    sec("Company health", rows.length ? h("div", { class: "ref-facts" }, rows, health.sources ? h("div", { class: "ref-fact wide" }, h("span", {}, "Sources"), sourceLinks(health.sources)) : null)
      : h("div", { class: "muted small" }, "Nothing kept yet: add it from the Comps tab.")),
    sec("Links", h("button", { class: "btn", type: "button", title: "Everything tracked at this company, whatever its status",
      onclick: () => { close(); openCompany(c.name); } }, `Everything tracked at ${c.name} ›`)),
  ];
}
// A person's details: name, title and company, how close you are, your choice (Use / Don't use / Clear) and a note to save, their
// LinkedIn link, the jobs there you are working or the best fits, and a way to draft a referral request (the job's "Who to
// contact"). people: the siblings the arrows step through; ctx: { rate, company } (company is null for someone left out).
function openRefPerson(people, at, ctx) {
  const opener = document.activeElement;
  const frame = refFrame(people.length, at, { noun: "person", back: () => opener, draw: (i, put, head) => {
    const p = people[i], c = ctx.company, live = c ? c.jobs.filter(j => REF_LIVE.includes(j.status)).sort(byFit) : [];
    const shown = live.length ? live : c ? c.sum.top : [];
    const note = h("textarea", { class: "ref-note", rows: 3, maxlength: 200, "aria-label": "Note about " + p.name, placeholder: "e.g. reach on WhatsApp" });
    note.value = p.note;
    // a choice saves at once (and the pill behind updates); the dialog is drawn again and focus stays on the choice
    const choose = async state => {
      await ctx.rate(p, REF_VERDICT[state], note.value);
      frame.redraw();
      refSegFocus();
    };
    const save = () => p.verdict ? ctx.rate(p, p.verdict, note.value, true).then(() => { toast("Saved"); frame.redraw(); })
      : toast("Choose Ask first or Don't use first, then the note is kept");
    const sec = (title, ...kids) => h("section", { class: "ref-sec" }, h("h3", {}, title), ...kids);
    const fact = (label, ...kids) => h("div", { class: "ref-fact" }, h("span", {}, label), h("b", {}, ...kids));
    const best = live[0] || (c && (c.sum.top[0] || c.jobs[0]));
    const [who, whoPanel] = best ? whoToContact({ key: best.key }) : [null, null];
    put(`${p.name}, ${i + 1} of ${people.length}`,
      head(refAvatar(p.name), contactName(p), [p.position, p.company].filter(Boolean).join(" · ")),
      h("div", { class: "ref-list over" }, h("div", { class: "ref-over" },
        sec("Your choice", p.from_file ? h("div", { class: "small muted" }, "In your watchlist file (connections_skip): edit it there to bring them back.")
          : [refSegments(p, choose),
            p.verdict ? h("button", { class: "btn ghost ref-clearchoice", type: "button", title: "Back to no preference: the default order",
              onclick: () => choose("none") }, "Clear") : null,
            p.by_hand ? h("div", { class: "small muted" }, "Their note is kept with their details, under Added by hand below.")  // (a note box would only echo it)
              : [note, h("div", { class: "row" }, h("button", { class: "btn primary", type: "button", onclick: save }, "Save note"),
                h("span", { class: "small muted" }, "Kept with their name, and shown on the cards."))]]),
        p.by_hand ? sec("Added by hand", h("div", { class: "small muted" }, "Not from LinkedIn: kept in jobwatch, so a new LinkedIn export never drops them."),
          h("div", { class: "ref-facts" }, fact("Added", refAdded(p.added_at) || "by hand"), fact("How you reach them", REACH_LABEL[p.reach] || "not said"),
            fact("Note", p.about || "none"), p.email ? fact("Email", p.email) : null, p.phone ? fact("Phone", p.phone) : null),
          h("div", { class: "row" }, h("button", { class: "btn", type: "button", onclick: () => changeAdded(p, () => frame.redraw(), closeRefDialogs) }, icon("pencil", 13), " Edit"),
            h("button", { class: "btn ghost ref-delete", type: "button", title: "Remove them from jobwatch (Undo right after)", onclick: () => removeAdded(p) }, icon("trash", 13), " Delete"))) : null,
        sec("About", h("div", { class: "ref-facts" }, fact("Name", p.name), fact("Title", p.position || "not listed"), fact("Company", c ? c.name : p.company),
          fact("How close", refWhy(p.why)), fact("Last messaged", refLast(p) ? refWhy(refLast(p)) : "never in your data"))),
        sec("Links", p.thread ? link(p.thread, "LinkedIn conversation ↗", "btn") : null, p.url ? link(p.url, "LinkedIn profile ↗", "btn")
          : link(`https://www.linkedin.com/search/results/people/?keywords=${encodeURIComponent(p.name + " " + p.company)}`, "Search LinkedIn for them ↗", "btn")),
        c ? sec(live.length ? `Jobs at ${c.name} you are working` : `The best fits at ${c.name}`,
          shown.length ? shown.map(j => refRow(j, [])) : h("div", { class: "muted small" }, "No good fit yet: the company's other jobs are in its dialog.")) : null,
        best ? sec("Draft a referral request", h("div", { class: "small muted" }, `For ${best.title}: Who to contact lists them among the people you know, with a note to write.`),
          h("div", { class: "who-host" }, who, whoPanel)) : null)));
  } });
}
// The large dialog for one company: tabs Overview, Good fits, Applied and queued, Not scored, All and People (everyone you know
// there, with Use / Don't use; a name opens their details). list: the companies the arrows step through; at: which it opens on;
// start: "overview", "people" or (the default) the Good fits to open on (and stay on when stepping); rate: what Use / Don't use call.
function openRefJobs(list, at, start, rate) {
  const st = { q: "", pq: start === "people" ? refView.q : "", sort: "fit", tab: "good", cut: 60, n: REF_ROWS };
  refFrame(list.length, at, { noun: "company", back: i => refButtons.get(list[i].key + ":" + (start || "jobs")) || refButtons.get(list[i].key + ":jobs"),
    draw: (i, put, head, close) => {
    const c = list[i], { jobs, cut } = c, list2 = h("div", { class: "ref-list", tabindex: "0", "aria-label": `Jobs at ${c.name}` });
    const total = h("span", { class: "ref-total small muted", "aria-live": "polite" });
    st.cut = cut; st.n = REF_ROWS;
    // each company opens on its Good fits (or the first tab with a job when there are none); "checking" (the card's "may have
    // closed" line) on that tab when the company has some
    st.tab = start === "people" || start === "overview" ? start : start === "checking" && c.sum.checking ? "checking" : refFirstTab(jobs, cut);
    const go = k => { st.tab = k; st.n = REF_ROWS; for (const b of tabsEl.children) { const on = b.dataset.tab === k; b.classList.toggle("on", on); b.setAttribute("aria-selected", String(on)); } draw(); };
    const tabs = [["overview", "Overview"], ...Object.entries(REF_TAB_NAMES).filter(([k]) => k !== "checking" || c.sum.checking)
      .map(([k, name]) => [k, `${name} (${jobs.filter(j => REF_TABS[k](j, cut)).length})`]),
      ["people", `People (${c.people.length})`]].map(([k, label]) =>
      h("button", { class: "ref-tab" + (k === st.tab ? " on" : ""), type: "button", role: "tab", "data-tab": k,
        "aria-selected": String(k === st.tab), onclick: () => go(k) }, label));
    const tabsEl = h("div", { class: "ref-tabs", role: "tablist", "aria-label": "Overview, which jobs, or the people" }, tabs);
    const rateHere = async (...args) => { await rate(...args); draw(); };  // the page behind redraws too; this list keeps up
    // a long list shows REF_ROWS rows at a time (a company with hundreds of jobs or people), then a button for more
    const moreRows = n => n <= st.n ? null : h("button", { class: "btn ref-showmore", type: "button",
      onclick: () => { st.n += REF_ROWS; draw(); } }, `Show ${Math.min(REF_ROWS, n - st.n)} more (${n - st.n} not shown)`);
    const draw = () => {
      const people = st.tab === "people", over = st.tab === "overview";
      q.hidden = people || over; sort.hidden = people || over; pq.hidden = !people;
      list2.classList.toggle("over", over);
      if (over) {
        fill(list2, h("div", { class: "ref-over" }, refOverview(c, { tokens: [], rate: rateHere, people: c.people, company: c }, go, close)));
        total.textContent = "";
        return;
      }
      if (people) {
        const tokens = searchTokens(st.pq), rows = c.people.filter(p => p.verdict !== "skip" && personMatches(p, tokens, c.name));
        fill(list2, rows.length ? [rows.slice(0, st.n).map(p => refPerson(p, { tokens, rate: rateHere, people: c.people, company: c })), moreRows(rows.length)]
          : h("div", { class: "empty" }, st.pq ? `No one matches '${st.pq}'` : "No one here."));
        total.textContent = plural(rows.length, "person", "people");
        return;
      }
      const tokens = searchTokens(st.q), rows = refListJobs(jobs, st);
      fill(list2,
        st.tab === "unscored" && rows.length ? h("div", { class: "ref-hint" },
          "No fit score yet, so they are not counted as good fits. The scorer reaches them in time; or open one and press Read posting to score it now.") : null,
        st.tab === "checking" && rows.length ? h("div", { class: "ref-hint" },
          "Their postings left the company's board once. jobwatch looks again: one back on the board counts as open again, one still gone is closed. Until then they are not counted as open or as good fits.") : null,
        rows.length ? [rows.slice(0, st.n).map(j => refRow(j, tokens)), moreRows(rows.length)]
          : h("div", { class: "empty" }, st.q ? `No jobs match '${st.q}'` : st.tab === "good" ? "No good fit yet: the other tabs hold the rest." : "Nothing here."));
      total.textContent = plural(rows.length, "job");
    };
    const q = h("input", { type: "text", class: "ref-jq", placeholder: "Search these jobs", "aria-label": "Search these jobs", autocomplete: "off" });
    q.value = st.q;
    q.oninput = () => { st.q = q.value; st.n = REF_ROWS; draw(); };
    const pq = h("input", { type: "text", class: "ref-jq", placeholder: "Search these people", "aria-label": "Search these people", autocomplete: "off" });
    pq.value = st.pq;
    pq.oninput = () => { st.pq = pq.value; st.n = REF_ROWS; draw(); };
    const sort = h("select", { class: "ref-sort", "aria-label": "Sort these jobs" },
      Object.entries({ fit: "Best fit", new: "Newest", title: "Title" }).map(([k, v]) => h("option", { value: k }, v)));
    sort.value = st.sort;
    sort.onchange = () => { st.sort = sort.value; st.n = REF_ROWS; draw(); };
    draw();
    put(`Jobs at ${c.name}, ${i + 1} of ${list.length}`,
      head(monogram(c.name), `Jobs at ${c.name}`, `${refPeopleWords(c).known} · ${refLabels(c.sum).good}`),
      tabsEl, h("div", { class: "ref-tools" }, q, pq, sort, total), list2);
  } });
}
