"use strict";
// Before Prepare builds anything, a look that the job is still open (stillopen.py): openGate asks, and when the job is
// closed or jobwatch can't tell, keeps the answer as ctl.gate, which the Prepare dialog shows (openNotice) with what
// the person can do about it. Nothing is built meanwhile. `ctl` is prepareButton's.

// Whether the steps `ids` may run now. `opts.anyway`, or an earlier "Prepare anyway" on this job, skips the look.
async function openGate(ctl, ids, opts) {
  if (opts.anyway || ctl.anyway) { ctl.gate = null; return true; }
  const { job, button } = ctl, tick = h("span", {});
  ctl.gate = null;
  ctl.busy = { ids, step: "open", since: Date.now() };
  PREP_RUNNING.set(job.key, button);
  button.classList.add("spin"); button.setAttribute("aria-busy", "true");
  button.replaceChildren(icon("refresh", 14), "Checking it's open… ", tick);
  const stop = spinnerClock(tick, { say: "Checking the job is still open", owner: button });
  ctl.watch?.();
  let got;
  try { got = await api("/api/prepare/open", { key: job.key }); }
  catch (e) {
    got = { state: "unknown", url: job.url, say: `jobwatch couldn't check that this job is still open: ${e.message}` };
  }
  stop(false);
  ctl.busy = null;
  PREP_RUNNING.delete(job.key);
  button.classList.remove("spin"); button.removeAttribute("aria-busy");
  const held = got.state === "closed" || got.state === "unknown";
  if (held) ctl.gate = { ...got, url: got.url || job.url, ids, opts };
  ctl.mark();
  if (held && !ctl.watch) toast(`${got.say} Nothing was built: press ${ctl.word()} on its card to decide.`);
  ctl.watch?.();
  return !held;
}

// What the dialog shows above its actions: the look under way, or why nothing was built and the choices. null when
// there is neither. `close` shuts the dialog.
function openNotice(ctl, close) {
  const { job } = ctl;
  if (ctl.busy?.step === "open") {
    const tick = h("span", {});
    spinnerClock(tick, { since: ctl.busy.since, say: "Checking the job is still open", key: `open:${job.key}` });
    return h("div", { class: "prep-gate", "data-state": "checking", role: "status" },
      h("span", { class: "busy-spin", "aria-hidden": "true" }),
      h("span", {}, "Checking the job is still open before building anything… ", tick));
  }
  const gate = ctl.gate;
  if (!gate) return null;
  const closed = gate.state === "closed";
  const go = () => { ctl.gate = null; return ctl.run(gate.ids, { ...gate.opts, anyway: true }); };
  const choice = (name, label, cls, title, act) => h("button", { class: cls, type: "button", "data-open": `gate-${name}`,
    title, onclick: async e => {
      e.target.disabled = true;
      try { await act(); } catch (err) { e.target.disabled = false; toast(err.message); }
    } }, label);
  const skip = choice("skip", "Skip this job", "btn", "Take it off the queue (Undo is offered)", async () => {
    ctl.gate = null; close(false);
    await mark(job, "skipped", null, `Skipped ${job.title}`, "queued");
    preparedHeard?.(job.key);
  });
  const choices = closed
    ? [skip, choice("anyway", "Prepare anyway", "btn", "The check is wrong: build it all the same", () => {
      ctl.anyway = true; return go();
    })]
    : [choice("open", "I checked, prepare it", "btn primary", "You opened the posting and it takes applications", async () => {
      await api("/api/prepare/open", { key: job.key, did: "open" }); await go();
    }), skip, choice("closed", "Mark closed", "btn", "You opened the posting and it takes no more applications", async () => {
      await api("/api/prepare/open", { key: job.key, did: "closed" });
      ctl.gate = { ...gate, state: "closed", say: `Marked ${job.title} closed. Nothing was built.` };
      ctl.mark(); ctl.watch?.(); render();
    })];
  return h("div", { class: "prep-gate", "data-state": gate.state, role: "alert" },
    h("div", { class: "pg-art", "aria-hidden": "true" }, pipArt(closed ? "waiting" : "curious", 72)),
    h("div", { class: "pg-say" },
      h("h3", {}, closed ? "🚫 This job looks closed" : "🔎 Is it still open?"),
      h("p", {}, gate.say, closed ? " Nothing was built." : " Nothing was built yet."),
      gate.url ? h("p", {}, h("a", { href: gate.url, target: "_blank", rel: "noopener" }, "Open the posting ↗")) : null,
      h("div", { class: "row pg-choices" }, choices)));
}
