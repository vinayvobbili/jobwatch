"use strict";
// Insights' second flow card, "Where jobs went": every job on file, through your filters and the fit scorer, to what
// became of it (insightsjobs.py works it out on this computer; insights-jobs-draw.js draws it). It loads on its own
// after the rest of the tab, since judging every job takes a few seconds on a big file, and keeps the last answer to
// show at once on the next visit. "Zoom into scored and later" draws the same flow from the scored jobs, so the later
// stages are not a hairline next to everything ever found. A click lists the newest jobs behind a stage or branch.
const insJobsView = { zoom: remembered("insights.jobs.zoom", "0") === "1", last: null };
const INS_JOBS_HEIGHT = 480;

function insJobs() {
  const host = h("div", { class: "ins-jobs-host" });
  const note = h("p", { class: "ins-note" });
  const zoom = h("button", { type: "button", class: "datebar-chip ins-zoom", "aria-pressed": String(insJobsView.zoom),
    title: "Draw it again starting from the scored jobs, so the later stages are wider" }, icon("search", 14), "Zoom into scored and later");
  const pip = pipHidden() ? null : h("div", { class: "sk-pip", title: "Most jobs never get past your filters: that is what they are for." },
    pipArt("curious", 64), h("span", {}, "Sorting"));
  const panel = h("div", { class: "panel ins-fpanel ins-jobs" },
    h("div", { class: "sk-head" }, h("i", { class: "sk-badge" }, icon("filter", 17)),
      h("div", {}, h("h4", {}, "Where jobs went"), h("div", { class: "sk-sub" }, "From every job found, through your filters and the fit score, to what you did with it")),
      h("div", { class: "ins-jobs-ctl" }, zoom), pip),
    host, note);
  let data = null, halt = null;
  const draw = () => {
    halt?.();
    const g = insJobsView.zoom ? data.zoom : data.full;
    zoom.setAttribute("aria-pressed", String(insJobsView.zoom));
    if (!data.full.total) return fill(host, emptyState("No jobs on file yet. They appear here after the first check of your boards."));
    fill(note, "Widths are strictly to scale; a stage with anyone in it is never thinner than 3 px, so a small one stays visible. " +
      (insJobsView.zoom ? `Zoomed: the widths start from the ${g.total} scored jobs. ` : "Zoom into scored and later to see the small stages larger. ") +
      "Filtered out: fails your filters now and was never scored or acted on; a job you queued, skipped or applied to counts as having " +
      `passed. The jobs still on file${data.first ? ` since ${fmtDay(data.first, localDay(new Date().toISOString()))}` : ""}. Hover for which jobs, click to list them.`);
    const flow = insJobsFlow(g, insJobsView.zoom);
    halt = flow.halt;
    fill(host, flow.wrap);
  };
  zoom.onclick = () => { insJobsView.zoom = !insJobsView.zoom; remember("insights.jobs.zoom", insJobsView.zoom ? "1" : "0"); if (data) draw(); };
  const load = async () => {
    const began = Date.now(), seen = insJobsView.last;
    if (seen) { data = seen; draw(); }
    else {
      const secs = h("span", {}, "0");
      fill(host, h("div", { class: "ins-jobs-wait", role: "status" }, icon("filter", 18),
        h("span", {}, "Sorting every job on file, "), secs, h("span", {}, "s")));
      const tick = setInterval(() => { if (!host.isConnected) return clearInterval(tick); secs.textContent = String(Math.round((Date.now() - began) / 1000)); }, 1000);
    }
    try { data = insJobsView.last = await api("/api/insights/jobs"); if (host.isConnected) draw(); }
    catch (e) {
      if (isAbort(e) || seen) return;
      fill(host, h("div", { class: "ins-jobs-wait err", role: "alert" }, icon("alert", 18), h("span", {}, "Couldn't work this out: " + (e.message || "try again")),
        h("button", { type: "button", class: "btn", onclick: load }, icon("refresh", 14), "Try again")));
    }
  };
  load();
  return panel;
}

// The diagram, drawn at the card's width and again after a resize.
function insJobsFlow(g, zoomed) {
  const tip = h("div", { class: "ins-flow-tip", role: "tooltip", hidden: true });
  const wrap = h("div", { class: "ins-flow ins-jobs-flow" + (main.classList.contains("quiet") ? " still" : ""), style: `height:${INS_JOBS_HEIGHT}px` }, tip);
  let drawn = "", stop = null;
  const open = (title, node) => openInsJobList(title, node, zoomed);
  const redraw = () => {
    const width = Math.round(wrap.clientWidth);
    if (!width || String(width) === drawn) return;
    drawn = String(width);
    stop?.();
    wrap.querySelector("svg")?.remove();
    const { svg, halt } = insJobsDraw(g, width, INS_JOBS_HEIGHT, tip, open);
    stop = halt;
    wrap.prepend(svg);
  };
  const seen = new ResizeObserver(() => { if (!wrap.isConnected) { seen.disconnect(); stop?.(); } else redraw(); });
  seen.observe(wrap);
  return { wrap, halt: () => { seen.disconnect(); stop?.(); } };
}

// The newest jobs behind a stage or branch, in a large dialog (the same stack and keys as the applications' list).
async function openInsJobList(title, node, zoom) {
  const opener = document.activeElement;
  const shade = h("div", { class: "overlay rank-shade ins-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog rank-dialog", role: "dialog", "aria-modal": "true", "aria-label": title, tabindex: "-1" });
  const close = () => {
    shade.remove(); document.removeEventListener("keydown", keys, true);
    if (opener?.isConnected && opener !== document.body) opener.focus();
  };
  const keys = e => {
    if (topDialog() !== shade) return;
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "Tab") trapTab(box, e);
  };
  const sub = h("div", { class: "small muted" }, "Loading…"), body = h("div", { class: "ins-dialog-body" }, skelRows(6));
  box.append(h("div", { class: "rk-head" }, icon("filter", 20), h("div", { class: "rk-title" }, h("h2", {}, title), sub), closeButton(close)), body);
  document.addEventListener("keydown", keys, true);
  shade.append(box);
  document.body.append(shade);
  box.focus();
  try {
    const got = await api(`/api/insights/jobs/list?node=${encodeURIComponent(node)}${zoom ? "&zoom=1" : ""}`);
    const today = localDay(new Date().toISOString());
    sub.textContent = got.n > got.jobs.length ? `the newest ${got.jobs.length} of ${got.n} jobs` : insPlural(got.n, "job");
    fill(body, got.jobs.length ? h("div", { class: "table-wrap" }, h("table", { class: "ins-table" },
      h("thead", {}, h("tr", {}, ["Job", "Day", "Status", "Fit"].map(c => h("th", {}, c)))),
      h("tbody", {}, got.jobs.map(j => h("tr", {},
        h("td", {}, h("button", { class: "open", type: "button", title: "Open this job", onclick: () => openDetails(j.key) }, j.company),
          h("div", { class: "small muted" }, j.title)),
        h("td", {}, j.when ? fmtDay(j.when, today) : ""), h("td", {}, j.status),
        h("td", { class: "num" }, j.score === null ? "" : String(Math.round(j.score)))))))) : emptyState("None here."));
  } catch (e) {
    if (!isAbort(e)) fill(body, h("p", { class: "ins-note" }, "Couldn't list them: " + (e.message || "try again")));
  }
}
