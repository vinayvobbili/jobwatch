"use strict";
// A pay that is a rate worked out as a year's ("$40–$80/hr, about $83K–$166K a year": Job.pay in models.py) is
// an hourly contract wage, not a salary: amber, never the green of a figure that meets a target.
function isRate(s) { return /\/(?:hr|day|wk|mo), about /.test(s || ""); }
function payClass(base, s) { return isRate(s) ? `${base} rate` : base; }
// The base a recruiter told, for a job that lists no pay (comps.told_pay): a dashed "told" chip, so it never reads as a
// posted range. A posted pay always wins: null when the job has one.
function toldPay(j) {
  return !j.pay && j.told_pay ? h("span", { class: "pay told", "data-told": j.key || "",
    title: "From the recruiter, not a posted range" }, h("b", {}, "told"), j.told_pay) : null;
}
// The pay on an application's or an interview's card, the first there is: the posted range, the base a recruiter told,
// an estimate (estimate.py: marked est., its basis on hover); with none it says no pay is posted, never leaves a hole.
function cardPay(j) {
  if (j.pay) return h("span", { class: payClass("pay", j.pay) }, j.pay);
  if (j.told_pay) return toldPay(j);
  const e = j.est_pay;
  return e ? h("span", { class: "pay est", "data-est": j.key || "", title: `${e.detail} An estimate, not a posted figure.` },
    h("b", {}, "est."), e.label.replace(/^Est\. /, ""))
    : h("span", { class: "pay none", title: "The posting lists no pay, and nothing is kept to estimate it from" }, "pay not posted");
}

// A job's pay, one small chip per source in a fixed order (Posted, Levels, LCA, Recruiter, Glassdoor, Ask; see
// paysources.py). A source with nothing is a dimmed chip and its reason shows on hover, so a blank is never a mystery.
// A chip with a source address (paysources.py: Posted, Levels, LCA, Glassdoor) is the link itself: the chip's look plus a
// small external-link icon, opening the page where the figure can be checked in a new tab. The chip has no click of its
// own, so link and chip never compete. Without an address (Recruiter and Ask, from your notes; a job added by hand) it
// is a plain chip: never an empty or "#" link. Rendering a link sends nothing anywhere.
// In a job's details (`edit`: a function that opens the Pay details dialog, given the button to give focus back to) the chips
// for what you were told, Recruiter, Glassdoor and Ask, are the way to type it in: a chip that is not a link, with a value
// or dimmed without one, is a button for that dialog; a chip that is a link stays a link.
const PAY_TOLD = ["recruiter", "glassdoor", "ask"];
const PAY_ADD = "Add what the recruiter said";
function payChip(s, edit) {
  const cls = `psrc psrc-${s.key}${s.rate ? " rate" : ""}`, title = s.tip || s.detail || s.value, text = s.short || s.value;
  if (!/^https?:\/\/\S+$/i.test(s.href || "")) {
    if (edit && PAY_TOLD.includes(s.key)) return payEditChip(s, cls, `${title}. Click to change what the recruiter said`, text, edit);
    return h("span", { class: cls, title }, h("b", {}, s.label), text);
  }
  return h("a", { class: cls, href: s.href, target: "_blank", rel: "noopener noreferrer", title, "data-src": s.key,
    onclick: e => e.stopPropagation() }, h("b", {}, s.label), text, icon("external", 11));
}
function payEditChip(s, cls, title, text, edit) {
  return h("button", { class: cls, type: "button", title, "data-src": s.key, "data-edit": "1",
    onclick: e => { e.stopPropagation(); edit(e.currentTarget, s.value ? null : PAY_ADD); } },
    h("b", {}, s.label), text, icon("pencil", 11));
}
function paySources(job, edit) {
  const items = job.pay_sources;
  if (!items) return job.pay ? h("span", { class: payClass("paychip", job.pay) }, job.pay) : null;
  return h("div", { class: "psrcs", "data-pay": job.key }, [...items.map(s => s.value
    ? payChip(s, edit)
    : edit && PAY_TOLD.includes(s.key)
      ? payEditChip(s, "psrc psrc-none", `${PAY_ADD}. ${s.reason}`, s.blank, edit)
      : h("span", { class: "psrc psrc-none", title: s.reason }, h("b", {}, s.label), s.blank)),
    // A guess for a posting with no pay (estimate.py): always marked Est., with its basis on hover.
    job.est_pay ? h("span", { class: "psrc psrc-est", title: `${job.est_pay.detail} An estimate, not a posted figure.`,
      "data-est": job.key }, h("b", {}, "Est."), job.est_pay.label.replace(/^Est\. /, "")) : null,
    payTop(job) == null && !items.some(s => s.value && !s.market) && !job.est_pay ? h("span", { class: "psrc psrc-unknown",
      title: "No source has a pay figure for this job yet" }, "pay unknown") : null]);
}
// The best pay clue a job carries, as a top figure to compare with Today's pay chip: the posted top (the job's own, or
// the Posted chip's), else the Levels figure, else the H-1B (LCA) one (other employers' filings are no clue to this
// job's pay). null: no clue at all.
function payTop(job) {
  if (job.salary_max != null) return job.salary_max;
  const by = Object.fromEntries((job.pay_sources || []).map(s => [s.key, s]));
  if (by.posted && by.posted.amount != null) return by.posted.amount;
  if (by.posted ? by.posted.value : job.pay) return null;  // posted pay hides the estimates (paysources.py): never lead with a Levels or H-1B figure
  for (const k of ["levels", "lca"]) if (by[k] && by[k].amount != null && !by[k].market) return by[k].amount;
  return null;
}

// How the Levels.fyi and H-1B (U.S. DOL LCA, base only, not total compensation) figures were worked out, with
// their credit, folded away under the chips in a job's details.
function payWhy(job) {
  const own = (job.pay_sources || []).find(s => s.key === "posted");
  const posted = own ? !!own.value : !!job.pay;  // posted pay hides the estimates: no Levels or H-1B working for such a job
  const p = !posted && job.expected_pay && !job.expected_pay.pending && !job.expected_pay.refused ? job.expected_pay : null;
  const l = posted ? null : job.lca_pay;
  if (!p && !l) return h("span", { "data-paywhy": job.key });
  const srcs = (job.pay_sources || []).filter(s => s.value && /^https?:\/\/\S+$/i.test(s.href || ""));
  return h("details", { class: "whyfit", "data-paywhy": job.key }, h("summary", {}, "How the pay was worked out"),
    h("ul", {},
      // every chip that links, in one line, so a figure can be checked from here too
      srcs.length ? h("li", { class: "paysrcs" }, h("b", {}, "Sources: "),
        srcs.map((s, i) => [i ? " · " : null, link(s.href, `${s.label} ↗`)])) : null,
      p ? [p.why.map(w => h("li", {}, w)), h("li", {}, link(p.url, p.credit + " ↗"))] : null,
      l ? lcaWhy(l, (job.pay_sources || []).find(s => s.key === "lca")) : null));
}
// The H-1B (LCA) figure's working: the reasons, then the example filings by case number and the file they are in (the
// DOL has no page per filing, so the case number is what finds one in the file's CASE_NUMBER column). Links to
// h1bdata.info, an independent site that republishes the DOL's files (the LCA chip itself opens its search), are marked
// as third-party; they are only addresses: nothing is fetched until one is clicked. The DOL's own files are 100 MB+
// Excel ones no browser opens, so they are a labelled download at the end, never what a chip or a source link opens.
function lcaWhy(l, src) {
  const ok = u => /^https?:\/\/\S+$/i.test(u || ""), ex = (l.examples || []).filter(e => e.case);
  const files = (l.files || []).filter(f => ok(f.url) && !/\/foreign-labor\/performance\/?(?:[?#]|$)/i.test(f.url));
  const copy = text => h("button", { class: "btn ghost casecopy", type: "button", title: "Copy the case number", "aria-label": `Copy case number ${text}`,
    onclick: async e => { e.preventDefault(); try { await navigator.clipboard.writeText(text); toast("Copied the case number"); } catch { /* it is on the page to select */ } } },
    icon("copy", 11));
  return [h("li", {}, h("b", {}, l.line)),
    l.market && l.note ? h("li", { class: "lcamarket" }, l.note) : null,  // the chip's hover sentence (lca.py MARKET_NOTE)
    l.why.filter(w => !(ex.length && w.startsWith("Examples: "))).map(w => h("li", {}, w)),
    ex.length ? h("li", { class: "lcaex" }, h("b", {}, "Example filings: "), h("ol", { class: "lcacases" }, ex.map(e =>
      h("li", { "data-case": e.case }, h("code", {}, e.case), " ", copy(e.case), " ",
        `${e.employer} · ${e.title} · ${e.city.replace(/\w\S*/g, w => w[0].toUpperCase() + w.slice(1).toLowerCase())} ${e.state} · $${e.wage.toLocaleString("en-US")}`
          + (e.level ? ` · level ${e.level}` : "") + (e.year ? ` · starts ${e.year}` : "") + (e.file ? ` · ${e.file} file` : ""),
        ok(e.case_url) ? [" · ", link(e.case_url, "this case on h1bdata.info ↗ (third-party site)", "third")] : null)))) : null,
    h("li", {}, l.label + ". ",
      // the figure's source in words, always; the DOL's files are 100 MB+ Excel ones, so they are a labelled download below, never a link to open
      h("b", {}, "Source: "), `U.S. DOL LCA disclosure data${files.length ? " " + files.map(f => f.label).join(", ") : ""}`,
      files.length ? null : [" (no single page shows it; ", h("code", {}, "jobwatch lca update --links"), " finds the file each filing is in)"]),
    ok(l.search_url) ? h("li", {}, link(l.search_url, "Browse these filings on h1bdata.info ↗", "third"),
      " (a third-party site that republishes the DOL's data, not the DOL: it may lag the newest filings", l.search_city ? `; every employer's filings for this title in ${l.search_city}` : null,
      ")") : null,
    // the company's own page on a second third-party site, when its address was pasted into the company's health
    (src && src.also || []).filter(a => ok(a.href)).map(a => h("li", { class: "lcaalso" }, h("b", {}, "Also: "),
      link(a.href, `${a.label} ↗`, "third"), " (a third-party site that republishes the DOL's data, not the DOL)")),
    files.length ? h("li", { class: "lcadl" }, h("b", {}, "Download the DOL file: "), files.map((f, i) => [i ? " · " : null,
      h("a", { href: f.url, download: "", target: "_blank", rel: "noopener noreferrer", class: "dl" }, `${f.label} ↓ (Excel, 100 MB+)`)]),
      " too large for a browser to open: save it, then find a case number in its CASE_NUMBER column") : null];
}

// A job's pay chips and their working drawn again wherever they are on the page (its card, its details), from `j`.
// The ones in the details dialog keep their way to the Pay details dialog.
function repay(j) {
  const key = CSS.escape(j.key);
  document.querySelectorAll(`[data-pay="${key}"]`).forEach(el => el.replaceWith(paySources(j, el.closest("#dialog") ? payEditor(j) : null)));
  document.querySelectorAll(`[data-paywhy="${key}"]`).forEach(el => el.replaceWith(payWhy(j)));
}
// What the details' pay chips and button call: the Pay details dialog for this job.
const payEditor = j => (opener, title) => openPayDetails(j, opener, title);
// The details' pay row: the chips, and the "Pay details" button that opens the dialog to type in what a recruiter said.
function payRow(j) {
  return h("div", { class: "payrow" }, paySources(j, payEditor(j)),
    h("button", { class: "btn payedit", type: "button", "data-payedit": j.key,
      title: "What a recruiter said about pay: the base, bonus, equity, what you asked for and what they offered",
      onclick: e => payEditor(j)(e.currentTarget) }, icon("pencil", 13), " Pay details"));
}
// The Pay details form (the Comps tab's own: compForm) as a dialog above the details, for one job `j` (its details, with
// the `comp` kept): Esc or a click outside closes only it, and focus goes back to `opener` (the button or chip that
// opened it, else the details' button). Saving keeps it as the Comps tab's form does (/api/comp), draws the job's pay
// chips again, and offers Undo.
async function openPayDetails(j, opener, title) {
  const heading = title || `Pay details: ${j.company}`;
  const shade = h("div", { class: "overlay story-shade pay-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog story-dialog pay-dialog", role: "dialog", "aria-modal": "true", "aria-label": heading, tabindex: "-1" });
  const back = () => {
    const to = opener && opener.isConnected ? opener : document.querySelector(`#dialog [data-payedit="${CSS.escape(j.key)}"]`);
    if (to) to.focus();
  };
  const close = () => { shade.remove(); document.removeEventListener("keydown", keys, true); back(); };
  const keys = e => { if (e.key === "Escape") { e.stopImmediatePropagation(); close(); } else if (e.key === "Tab") trapTab(box, e); };
  document.addEventListener("keydown", keys, true);
  const body = h("div", { class: "sd-body" });
  let before = {};  // what was kept when the dialog opened: what Undo puts back
  box.append(h("div", { class: "sd-head" }, icon("pencil", 18), h("h2", {}, heading), closeButton(close)), body);
  shade.append(box);
  document.body.append(shade);
  box.focus();
  const form = () => compForm({ key: j.key, company: j.company, comp: j.comp }, {
    untitled: true, close,
    saved: async () => {
      close();
      try { await refreshPay(j); } catch (e) { toast(`Saved, but the chips did not refresh: ${e.message}`); return; }
      back();  // the chip that opened the dialog was drawn anew: the button takes the focus
      toast(`Kept what the recruiter said about ${j.company}`, async () => {
        try {
          await api("/api/comp", { key: j.key, ...Object.fromEntries(COMP_FORM_FIELDS.map(k => [k, before[k] || ""])), note: before.note || "" });
          await refreshPay(j);
        } catch (e) { toast(`Not undone: ${e.message}`); }
      }, null, "Undo", 8000);
    },
  });
  try {
    if (j.comp === undefined) j.comp = (await api("/api/job?key=" + encodeURIComponent(j.key))).comp;  // details drawn before the page kept it
    before = { ...(j.comp || {}) };
    fill(body, form());
  } catch (e) { fill(body, h("p", { class: "error" }, e.message)); }
  const first = box.querySelector("input");
  if (first) first.focus();
}
// The job's details read again, after its pay details changed: its pay chips and working are drawn again on the page.
async function refreshPay(j) {
  const fresh = await api("/api/job?key=" + encodeURIComponent(j.key));
  for (const k of ["comp", "pay_sources", "est_pay", "expected_pay", "lca_pay"]) j[k] = fresh[k];
  detailsDirty = true;  // closing the details draws the cards behind them again, with their advice
  repay(j);
  watchPay([j], "details");
}

// Fills in expected pay that's still being looked up in the background, until none is left. One poll per
// `scope`, so the Details dialog doesn't stop the page's.
const payTimers = {};
function watchPay(jobs, scope = "page") {
  clearTimeout(payTimers[scope]);
  let tries = 0;
  const poll = async () => {
    const waiting = jobs.filter(j => j.expected_pay && j.expected_pay.pending);
    if (!waiting.length || ++tries > 60) return;
    try {
      const r = await api("/api/pay", { keys: waiting.map(j => j.key) });
      for (const j of waiting) {
        if (!(j.key in r.pay) || (r.pay[j.key] && r.pay[j.key].pending)) continue;
        j.expected_pay = r.pay[j.key];
        if (r.sources && r.sources[j.key]) j.pay_sources = r.sources[j.key];
        repay(j);
        // the advice and the bottom line again, now that the pay is known (a job applied to is past advice)
        if (r.advice && j.key in r.advice && !APPLIED.includes(j.status)) {
          Object.assign(j, r.advice[j.key]);
          document.querySelectorAll(`[data-advice="${CSS.escape(j.key)}"]`).forEach(el =>
            el.replaceWith(whyRow(j)));
          document.querySelectorAll(`[data-verdict="${CSS.escape(j.key)}"]`).forEach(el => el.replaceWith(verdictLine(j)));
        }
      }
      if (r.running) payTimers[scope] = setTimeout(poll, 5000);
    } catch { /* the page may be restarting: the next render tries again */ }
  };
  payTimers[scope] = setTimeout(poll, 3000);
}

// -- job cards

// One short place for the meta line: the first, "+N more" after it, the whole list on hover.
function placeSummary(locations) {
  return { first: locations[0] || "", more: Math.max(0, locations.length - 1), full: locations.join("; ") };
}
function placeItem(locations) {
  const p = placeSummary(locations);
  return p.first ? h("span", { class: "place", title: p.full }, h("span", { class: "pl" }, p.first),
    p.more ? h("span", { class: "more" }, `+${p.more} more`) : null) : null;
}

