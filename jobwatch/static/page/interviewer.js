// Who's interviewing you (interviewer.py), under an application's rounds: each person a round names, what they do
// (recruiter, hiring manager, peer, executive) and where that was read, and the round change it suggests ("Morgan
// Hale looks like a recruiter, not a hiring manager: change the round?"). A round's kind is never changed unasked:
// Change makes it so with an Undo, Keep it turns the suggestion down for good. The rounds' payload brings what is
// known already (kept, or read by job words); once drawn, /api/interviewers is asked once, which has a model read the
// invite text when it hasn't yet (cached by the text), and the card is drawn again with its answer.
const WHO_KIND = { recruiter: "Recruiter", hiring_manager: "Hiring manager", peer: "Peer", executive: "Executive", unknown: "Not known yet" };
const WHO_KIND_ICON = { recruiter: "search", hiring_manager: "briefcase", peer: "users", executive: "flag", unknown: "user" };

function whoSource(p) {
  if (!p.source) return "";
  return p.guessed ? `${p.said}, guessed from its words` : p.said + (p.by ? ` (read by ${p.by})` : "");
}

function whoPerson(p) {
  const role = [p.title, p.team].filter(Boolean).join(" · ");
  return h("li", { class: "who-row" },
    h("span", { class: `who-kind k-${p.kind}`, title: WHO_KIND[p.kind] }, icon(WHO_KIND_ICON[p.kind] || "user", 12), WHO_KIND[p.kind] || p.label),
    h("span", { class: "who-name" }, h("b", {}, p.name), role ? h("span", { class: "muted" }, ` · ${role}`) : null),
    p.source ? h("span", { class: "who-src muted small" }, whoSource(p))
      : h("span", { class: "who-src muted small" }, "Paste the invite, or read their LinkedIn profile with the extension"));
}

// The invite's text, pasted in a large dialog (it can be long): read once for what each person does, not kept.
function openInvitePaste(j, done) {
  const { box, close } = roundShade("Paste the invite", "who-paste");
  const text = h("textarea", { class: "who-text", rows: 12, placeholder: "The invite or email, with its signature: “Morgan Hale, Talent Acquisition Advisor, Globex”…",
    "aria-label": "The invite's text" });
  const problem = h("p", { class: "error", role: "alert", hidden: true });
  const read = h("button", { class: "btn primary", type: "button" }, "Read it");
  read.onclick = async () => {
    if (!text.value.trim()) { problem.textContent = "Paste the invite's text first."; problem.hidden = false; return; }
    read.disabled = true;
    const stop = buttonBusy(read, "Reading…");
    try {
      const got = await api("/api/interviewers/invite", { key: j.key, text: text.value });
      stop(true); close(); done(got);
      toast("Read the invite. Only what each person does is kept, not the text.");
    } catch (e) {
      stop(); read.disabled = false; read.replaceChildren("Read it");
      problem.textContent = e.message; problem.hidden = false;
    }
  };
  fill(box, h("div", { class: "row", style: "align-items:flex-start" }, h("h2", { style: "flex:1" }, "Paste the invite"), closeButton(close)),
    h("p", { class: "muted" }, `${j.company}: ${j.title}. jobwatch reads it for what each person on the rounds does. The text itself isn't kept.`),
    text, problem, h("div", { class: "row actions" }, read, h("button", { class: "btn", type: "button", onclick: close }, "Cancel")));
  text.focus();
}

// The card for one application's rounds section, made once: roundsSection calls its refresh() each time it draws.
// ctx is roundsSection's: ctx.act edits a round and draws it all again.
function whoCard(j, ctx) {
  const box = h("section", { class: "who-card", "aria-label": "Who's interviewing you" });
  let asking = null;  // the busy note while /api/interviewers answers
  const known = () => (j.rounds && j.rounds.interviewers) || { people: [], suggestions: [] };
  const take = got => { if (j.rounds) j.rounds.interviewers = { people: got.people, suggestions: got.suggestions }; draw(); };
  const change = async s => {
    try {
      await ctx.act({ action: "edit", id: s.round_id, fields: { kind: s.to } });
      toast(`Round changed to ${(j.rounds.kinds.find(k => k.id === s.to) || {}).label || s.to}.`, async () => {
        try { await ctx.act({ action: "edit", id: s.round_id, fields: { kind: s.kind || "other" } }); } catch { /* told */ }
      }, "onward", "Undo", 8000);
    } catch { /* ctx.act told the person */ }
  };
  const keep = async s => {
    try { take(await api("/api/interviewers/keep", { key: j.key, round_id: s.round_id, to: s.to })); }
    catch (e) { toast(e.message); }
  };
  function draw() {
    const { people, suggestions } = known();
    if (!people.length) return fill(box);
    fill(box,
      h("div", { class: "who-head" }, icon("user", 14), h("b", {}, "Who's interviewing you"), asking,
        h("span", { style: "flex:1" }),
        h("button", { class: "btn ghost small", type: "button", title: "Paste the invite's text for jobwatch to read what each person does",
          onclick: () => openInvitePaste(j, take) }, icon("note", 12), "Paste the invite")),
      h("ul", { class: "who-list" }, people.map(whoPerson)),
      suggestions.map(s => h("div", { class: "who-suggest", role: "status" }, icon("alert", 13), h("span", { class: "who-say" }, s.text),
        h("button", { class: "btn primary small", type: "button", onclick: () => change(s) }, "Change"),
        h("button", { class: "btn ghost small", type: "button", title: "Keep the round as it is: this isn't suggested again", onclick: () => keep(s) }, "Keep it"))));
  }
  // Asked once: the model reads the invite text now if it hasn't (the card shows what's known meanwhile).
  let asked = false;
  box.refresh = () => {
    if (!asked && known().people.length) {
      asked = true;
      asking = busyNote("Reading the invite…");
      api("/api/interviewers?key=" + encodeURIComponent(j.key))
        .then(got => { asking?.stop(true); asking = null; take(got); },
          () => { asking?.stop(); asking = null; draw(); });  // what is shown stands
    }
    draw();
  };
  return box;
}
