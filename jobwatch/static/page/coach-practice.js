"use strict";
// -- Coaching > Skills: a practice project for each skill gap (practice.py). One small, concrete thing to build that
// leaves real evidence of the skill, with a done tick that stays on this computer. A model writes the projects when one
// is set up (once, kept); without one a plain starter idea shows. Ticking one never changes the resume: the gap closes
// only when the resume itself shows the skill. The skill cards ask for theirs together after they're drawn; an "other
// gap" asks for its own when its button is pressed.
const practiceView = { got: new Map(), asking: new Set() };  // gap id -> project as last answered; ids being asked for

// The slot on a skill card: filled when the projects come.
function practiceSlot(id, name) {
  const slot = h("div", { class: "practice", "data-gap": id });
  const known = practiceView.got.get(id);
  known ? drawPractice(slot, id, name, known) : slot.append(h("div", { class: "small muted" }, busyNote("Thinking up a practice project…")));
  return slot;
}

// Asks for every slot on the page still waiting, PRACTICE_BATCH gaps a call (the most one model call writes); each
// batch's slots fill in as its answer lands.
const PRACTICE_BATCH = 12;
async function fillPractice(gaps) {
  // one asked for already (the page drawn again from fresh data while it's out) fills the new slot when it lands
  const todo = gaps.filter(g => !practiceView.got.has(g.id) && !practiceView.asking.has(g.id));
  todo.forEach(g => practiceView.asking.add(g.id));
  try { await askPractice(todo); } finally { todo.forEach(g => practiceView.asking.delete(g.id)); }
}
async function askPractice(todo) {
  for (let i = 0; i < todo.length; i += PRACTICE_BATCH) {
    const batch = todo.slice(i, i + PRACTICE_BATCH);
    const slots = g => document.querySelectorAll(`.practice[data-gap="${CSS.escape(g.id)}"]`);
    try {
      const got = await api("/api/coaching/practice", { gaps: batch });
      for (const g of batch) if (got.projects[g.id]) practiceView.got.set(g.id, got.projects[g.id]);
    } catch (e) {
      if (isAbort(e)) return;
      for (const g of todo.slice(i)) slots(g).forEach(s =>
        fill(s, h("div", { class: "small error", role: "alert" }, `Couldn't think up a project just now: ${e.message}`)));
      return;
    }
    for (const g of batch) slots(g).forEach(s => { const p = practiceView.got.get(g.id); if (p) drawPractice(s, g.id, g.name, p); });
  }
}

function drawPractice(slot, id, name, p) {
  const tick = practiceTick(id, p, () => practiceRedraw(id, name));
  fill(slot,
    h("div", { class: "pr-head" }, h("span", { class: "pr-ico" }, icon("code", 15)), h("span", { class: "pr-label" }, "Practice project"),
      h("span", { class: "pr-by" + (p.kind === "ai" ? " ai" : ""), title: p.kind === "ai" ? `Written by ${p.by || "your AI"} for this gap; kept until you ask for a new idea`
        : "A starter idea. Set up AI in Settings for one written for this skill." }, p.kind === "ai" ? icon("sparkle", 11) : null, p.kind === "ai" ? "AI idea" : "Starter idea")),
    h("div", { class: "pr-body" }, tick,
      h("div", { class: "pr-text" }, h("b", {}, p.title),
        h("span", { class: "small muted" }, p.time ? h("span", { class: "pr-time" }, icon("clock", 11), p.time) : null,
          p.done ? ` · Done ${fmtDay(p.done, localDay(new Date().toISOString()))}` : null)),
      h("button", { class: "btn ghost cc-more", type: "button", "aria-label": `Steps: ${p.title}`, onclick: () => openPractice(id, name) },
        icon("bulb", 13), "Steps")));
}

// The round tick: done or not, kept on this computer. The resume is never touched.
function practiceTick(id, p, redraw) {
  const box = h("button", { class: "coach-tick", type: "button", role: "checkbox", "aria-checked": String(!!p.done), "aria-label": `Done: ${p.title}`,
    title: p.done ? "Done. Click to untick." : "Tick when you've done it. Your resume isn't changed." }, icon("check", 16));
  box.onclick = async () => {
    const want = !p.done;
    box.setAttribute("aria-checked", String(want));
    box.disabled = true;
    try {
      const got = await api("/api/coaching/practice/done", { id, done: want });
      practiceView.got.set(id, { ...p, done: got.done });
      if (want && !REDUCED) confetti(box, { count: 24, power: .4 });
      if (want) toast(plain("Nice work! 🎉 Add it to your resume yourself once it shows the skill."), null, "win");
      redraw();
      document.querySelector(`.practice[data-gap="${CSS.escape(id)}"] .coach-tick`)?.focus();
    } catch (e) {
      box.setAttribute("aria-checked", String(!want));
      box.disabled = false;
      box.closest(".practice")?.append(h("div", { class: "small error", role: "alert" }, e.message));
    }
  };
  return box;
}

// The steps in the large reading window; the arrows step between the page's projects (or just this one, for an
// other gap's).
function openPractice(id, name) {
  const onPage = [...document.querySelectorAll(".practice[data-gap]")].map(s => s.dataset.gap).filter(g => practiceView.got.has(g));
  const ids = onPage.includes(id) ? onPage : [id];
  openCoachRead(ids.map(g => practiceItem(g, g === id ? name : "")), Math.max(0, ids.indexOf(id)), {});
}
function practiceItem(id, name) {
  const p = practiceView.got.get(id), gap = p.name || name;
  return { title: p.title, icon: "code", color: "--tip-teal", state: p.done ? "pass" : "fix",
    says: [gap, p.time].filter(Boolean).join(" · "),
    why: `A small, finished project gives you real evidence${gap ? ` of ${gap}` : ""}: something to link to and talk through in an interview.\n\n`
      + p.steps.map(s => "- " + s).join("\n"), extra: practiceSide(id, p, gap) };
}
// Every place a gap's project shows (its card's slot, an other gap's button), drawn again after a change.
function practiceRedraw(id, name) {
  const p = practiceView.got.get(id);
  document.querySelectorAll(`.practice[data-gap="${CSS.escape(id)}"]`).forEach(s => drawPractice(s, id, name, p));
  document.querySelectorAll(`.pr-ask[data-gap="${CSS.escape(id)}"]`).forEach(b => b.classList.toggle("done", !!p.done));
}

function practiceSide(id, p, gap) {
  const tick = practiceTick(id, p, () => { practiceRedraw(id, gap); topDialog()?.remove(); openPractice(id, gap); });
  tick.classList.add("big");
  const again = p.kind === "ai" ? h("button", { class: "btn", type: "button", title: "Ask your AI for a different project for this gap" },
    icon("refresh", 14), "New idea") : null;
  if (again) again.onclick = async () => {
    const stop = buttonBusy(again, "Thinking…");
    try {
      const got = await api("/api/coaching/practice", { gaps: [{ id, name: gap || p.title }], fresh: id });
      stop(true);
      practiceView.got.set(id, got.projects[id]);
      practiceRedraw(id, gap);
      topDialog()?.remove();
      openPractice(id, gap);
    } catch (e) {
      stop();
      again.after(h("div", { class: "small error", role: "alert" }, e.message));
    }
  };
  return h("div", { class: "pr-side" },
    h("label", { class: "pr-done" }, tick, h("span", {}, h("b", {}, p.done ? "Done" : "Mark it done"),
      h("small", { class: "muted" }, p.done ? ` on ${fmtDay(p.done, localDay(new Date().toISOString()))}` : " when you've shipped it"))),
    h("div", { class: "pr-evidence" }, h("h4", { class: "rk-h" }, icon("award", 14), "What to show when it's done"),
      h("p", {}, p.evidence || "A repo or short write-up you can link to and talk through.")),
    h("div", { class: "coach-pip-card" }, pipButton(p.done ? "celebrating" : "studying", 96),
      h("p", {}, p.done ? "Done! When your resume shows it in your own words, this gap closes by itself."
        : "Small and finished beats big and half-done. Tick it when you've shipped it.")),
    h("p", { class: "small muted pr-note" }, icon("lock", 12),
      h("span", {}, "Ticking a project only marks it done here. jobwatch never adds it to your resume for you.")),
    again);
}

// An "other gap" (no course in the catalog): its project when asked, in the reading window.
function practiceButton(gap) {
  const id = "gap:" + gap.toLowerCase().replace(/[^a-z0-9+#.]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 70);
  const label = () => [icon(practiceView.got.get(id)?.done ? "check" : "code", 12), "Practice project"];
  const b = h("button", { class: "btn ghost cc-more pr-ask" + (practiceView.got.get(id)?.done ? " done" : ""), type: "button", "data-gap": id,
    title: "A small project that would give real evidence of this" }, label());
  b.onclick = async () => {
    if (!practiceView.got.has(id)) {
      const stop = buttonBusy(b, "Thinking…");
      try {
        const got = await api("/api/coaching/practice", { gaps: [{ id, name: gap }] });
        practiceView.got.set(id, got.projects[id]);
      } catch (e) {
        stop(); b.replaceChildren(...label()); b.after(h("span", { class: "small error", role: "alert" }, e.message)); return;
      }
      stop(true);
      b.replaceChildren(...label());
    }
    openPractice(id, gap);
  };
  return b;
}
