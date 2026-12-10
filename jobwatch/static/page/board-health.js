"use strict";
// -- Boards that fail (failures.py). A board is shown in plain words ("Not found (404): this board no longer exists at
// that address") with its raw error folded away and the actions that fit: Retry now (reads just that board, with a
// ticker), Resume (a paused board), Remove (with Undo). Used by Activity's "Boards needing attention" and by the
// Companies list in Settings. `hl` is a board's status (failures.status); `after(result)` redraws the caller's view.
let healthBusy = 0;  // actions in flight: Activity doesn't redraw itself under them
const HEALTH_NOTES = new Map();  // entry -> what its last Retry now said, kept while it fails
// entry -> { hl, said, at }: a board read after its check was passed in a browser window (Solve in browser). It no
// longer needs attention, so it would vanish: its row stays, saying what was read, until OK or 10 minutes.
const HEALTH_SOLVED = new Map();
const solvedNow = () => [...HEALTH_SOLVED.values()].filter(x => Date.now() - x.at < 600000);
const healthName = hl => hl.name || hl.entry;
function healthBadge(hl) {
  const word = hl.state === "paused" ? `Paused: ${hl.label.replace(/ \(.*\)/, "").toLowerCase()}` : hl.label;
  return h("span", { class: `badge health ${hl.state} ${hl.kind}`, title: hl.plain }, word);
}
// "since Nov 25 · slow 2 of last 5 checks", or for a paused board when it is asked again
function healthMeta(hl) {
  const day = iso => new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric" });
  return [hl.state === "paused" ? `paused ${ago(hl.since)}` : hl.since ? `since ${day(hl.since)}` : null,
    hl.history || (hl.streak > 1 ? `${hl.streak} checks in a row` : null),
    hl.next_try ? `asked again about ${day(hl.next_try)}` : null].filter(Boolean).join(" · ");
}
function healthActions(hl, after, note) {
  const name = healthName(hl);
  const run = async (btn, text, fn) => {
    const label = [...btn.childNodes], all = [...btn.parentElement.querySelectorAll("button")];
    const stop = buttonBusy(btn, text);  // a ring, the word and the seconds
    all.forEach(b => { b.disabled = true; });
    healthBusy++;
    note.textContent = "";
    try { await fn(); stop(true); } catch (e) { stop(); note.textContent = e.message; }
    finally {
      healthBusy--;
      btn.replaceChildren(...label);
      all.forEach(b => { b.disabled = false; });
    }
  };
  const retry = h("button", { class: "btn", type: "button", title: "Read just this board again now",
    onclick: () => run(retry, "Retrying…", async () => {
      const r = await api("/api/board/retry", { entry: hl.entry });
      if (r.ok) {
        HEALTH_NOTES.delete(hl.entry);
        toast(`${name} answers: ${r.jobs.toLocaleString()} open job${r.jobs === 1 ? "" : "s"}.`, null, "win");
      } else HEALTH_NOTES.set(hl.entry, `Still failing: ${r.error}`);
      after(r);
    }) }, icon("refresh", 13), "Retry now");
  // A bot check ("prove you are human"): jobwatch opens the site in a window of its own, the person passes the check
  // there, and jobwatch reads the board in that window (challenge.py). The card says how it goes each second.
  const solve = h("button", { class: "btn primary", type: "button",
    title: "Opens the site in a browser window of jobwatch's own: pass its check there, then jobwatch reads the jobs and closes the window",
    onclick: () => run(solve, "In the window…", async () => {
      let s = await api("/api/board/solve", { entry: hl.entry });
      note.classList.add("wait");
      try {
        while (s.stage !== "done") {
          note.textContent = s.line;
          await new Promise(r => setTimeout(r, 1000));
          s = await api(`/api/board/solve?entry=${encodeURIComponent(hl.entry)}`);
        }
      } finally { note.classList.remove("wait"); }
      if (s.ok || !s.status) {  // read, or read nothing from a board that no longer fails: its row would vanish
        HEALTH_NOTES.delete(hl.entry);
        HEALTH_SOLVED.set(hl.entry, { hl, said: s.said, ok: s.ok, at: Date.now() });
      } else HEALTH_NOTES.set(hl.entry, s.said);
      after(s);
    }) }, icon("external", 13), "Solve in browser");
  const resume = h("button", { class: "btn primary", type: "button", title: "Read this board again from the next check on",
    onclick: () => run(resume, "Resuming…", async () => {
      await api("/api/board/resume", { entry: hl.entry });
      HEALTH_NOTES.delete(hl.entry);
      toast(`Resumed ${name}. It is read at the next check.`, async () => {
        await api("/api/board/pause", { entry: hl.entry, kind: hl.kind, raw: hl.raw });
        after({ paused: true });
      }, "win", "Undo", 8000);
      after({ resumed: true });
    }) }, icon("check", 13), "Resume");
  const remove = h("button", { class: "btn ghost", type: "button", title: `Stop watching ${name} (Undo right after)`,
    onclick: () => run(remove, "Removing…", async () => {
      const gone = await api("/api/board/remove", { entry: hl.entry });
      HEALTH_NOTES.delete(hl.entry);
      toast(`Removed ${name} from your watchlist.`, async () => {
        await api("/api/board/restore", { board: gone.board, at: gone.at, state: gone.state });
        after({ restored: true, at: gone.at });
      }, "onward", "Undo", 8000);
      after({ removed: true, entry: hl.entry });
    }) }, icon("x", 13), "Remove");
  return [hl.state === "paused" ? resume : null, hl.challenge ? solve : null, hl.kind === "unsupported" ? null : retry, remove];
}
// What Solve in browser does, under a board blocked by a bot check; and, when a check passed before stopped working, that.
function solveHint(hl) {
  if (!hl.challenge) return null;
  const lost = hl.clearance_lost ? `The check you passed in a browser window stopped working ${ago(hl.clearance_lost)}: the site asks again. ` : "";
  return h("div", { class: "hl-hint" }, lost + "Solve in browser opens the site in a window of jobwatch's own (not your browser). " +
    "Pass its check there, then jobwatch reads the jobs and closes the window; later checks reuse it while the site allows.");
}
function healthRow(hl, after) {
  const note = h("div", { class: "hl-note", role: "status" }, HEALTH_NOTES.get(hl.entry) || "");
  return h("div", { class: "health-row", "data-entry": hl.entry },
    h("div", { class: "hl-main" },
      h("div", {}, healthBadge(hl), h("span", { class: "hl-name" }, healthName(hl)), h("span", { class: "hl-id" }, hl.entry)),
      h("div", { class: "hl-plain" }, hl.plain),
      solveHint(hl),
      h("div", { class: "hl-meta" }, healthMeta(hl)),
      hl.raw ? h("details", {}, h("summary", {}, "Details"), h("code", {}, hl.raw)) : null),
    h("div", { class: "hl-acts" }, healthActions(hl, after, note)), note);
}
// A board just read through Solve in browser (HEALTH_SOLVED): what was read, or that nothing was, until OK.
function solvedRow(x, after) {
  return h("div", { class: "health-row solved" + (x.ok ? "" : " nothing"), "data-entry": x.hl.entry },
    h("div", { class: "hl-main" },
      h("div", {}, h("span", { class: "badge health" + (x.ok ? " read" : "") }, x.ok ? "Read" : "Read nothing"),
        h("span", { class: "hl-name" }, healthName(x.hl)),
        h("span", { class: "hl-id" }, x.hl.entry)),
      h("div", { class: "hl-plain", role: "status" }, x.said)),
    h("div", { class: "hl-acts" }, h("button", { class: "btn ghost", type: "button", title: "Done: take this row away",
      onclick: () => { HEALTH_SOLVED.delete(x.hl.entry); after(); } }, icon("check", 13), "OK")));
}
// Activity's group of every board that fails or is paused, shown once however many checks said so.
function boardsNeedingAttention(list) {
  const solved = solvedNow().filter(x => !(list || []).some(hl => hl.entry === x.hl.entry));
  if ((!list || !list.length) && !solved.length) return null;
  const el = h("div", { class: "panel health-panel", id: "needs-attention" },
    h("h4", {}, icon("alert", 15), "Boards needing attention", h("span", { class: "n" }, (list || []).length)),
    h("p", { class: "small muted" }, "Each is said here once, not at every check. A board that is gone is paused for you " +
      "and asked again once a week, in case the company is back."),
    (list || []).map(hl => healthRow(hl, () => render())), solved.map(x => solvedRow(x, () => render())));
  return el;
}

