"use strict";
// A job that came in by an alert email has the aggregator's link (Jobright, LinkedIn...) as its own. In Details, a small
// box takes the company's own page for it: the link becomes the job's, the old one stays as its second ("Also on"), and
// the posting's text is read from the new page (POST /api/relink, the same code as `jobwatch relink KEY URL`).
// Null for any other job: a board's job has its link set by the board, and a link on the company's own host is done.
function relinkBox(job, done) {
  const site = job.manual && jobSite(job.url);
  if (!site) return null;
  const id = `relink-${job.key.replace(/\W/g, "-")}`;
  const input = h("input", { type: "url", id, placeholder: "https://… the company's own page for this job" });
  const msg = h("div", { class: "post-msg", role: "alert", hidden: true });
  const go = h("button", { class: "btn primary", type: "button",
    title: `Make this the job's link. The ${site} link stays as its second link, and the posting's text is read from the page.` },
    icon("link", 13), "Use this link");
  const say = (text, tone) => { msg.textContent = text || ""; msg.dataset.tone = tone || ""; msg.hidden = !text; };
  const send = async () => {
    if (!input.value.trim()) return say("Paste the company's link first.", "error");
    go.disabled = true;
    const stop = buttonBusy(go, "Reading…", { usual: "posting" });
    say("");
    try {
      const r = await api("/api/relink", { key: job.key, url: input.value });
      stop(true);
      toast(r.said);
      done(r);
    } catch (e) {
      stop();
      say(e.message, "error");
      go.disabled = false;
      go.replaceChildren(icon("link", 13), "Use this link");
    }
  };
  go.onclick = send;
  input.onkeydown = e => { if (e.key === "Enter") send(); };
  return h("div", { class: "relink-box" },
    h("div", { class: "relink-head" }, h("span", { class: "relink-ico" }, icon("link", 15)),
      h("label", { for: id }, h("b", {}, `This link opens ${site}`), ", not the company's own page."),
      h("span", { class: "muted small" }, `Paste the company's link and ${site} stays as "Also on".`)),
    h("div", { class: "relink-row" }, input, go), msg);
}
