"use strict";
// The demo's guided tour (demo.js says what the demo is; the steps are in tour-steps.js): a panel at the page's bottom
// left, led by Pip, listing what to try on the tab you are on. Each step ticks off (Show me points at the thing, or opens
// the tab), a button leads to the next tab, and About the demo opens the long explanation in a large dialog. The panel
// folds to a small Pip chip and can be hidden for good; what you ticked and chose is kept in this browser (localStorage,
// never required). Only the demo page has it (html[data-demo]). Nothing moves when motion is off.

const TOUR_KEY = "tour";
function tourLoad() {
  try { const m = JSON.parse(remembered(TOUR_KEY, "{}")); return m && typeof m === "object" ? m : {}; } catch { return {}; }
}
const tourMem = DEMO ? tourLoad() : {};
function tourSave() { remember(TOUR_KEY, JSON.stringify(tourMem)); }
const tourDone = name => (tourMem.done ||= {})[name] ||= [];
let tourEl = null;

// The tab the page is on, as a TOUR key ("coaching/skills" is Coaching).
const tourTab = () => (tab || "today").split("/")[0];

function tourPoint(sel) {  // scroll to what a step is about, and ring it for a moment
  const el = sel && document.querySelector(sel);
  if (!el) return false;
  el.scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "center" });
  el.classList.add("tour-ring");
  setTimeout(() => el.classList.remove("tour-ring"), 2600);
  return true;
}

async function tourShow(name, i) {
  const step = TOUR[name].steps[i];
  if (step.go) await go(step.go);
  if (step.sel) {
    if (step.go) await new Promise(r => setTimeout(r, 400));  // the tab's first cards are drawing
    tourPoint(step.sel);
  }
  tourTick(name, i, true);
}

function tourTick(name, i, on) {
  const done = tourDone(name), at = done.indexOf(i);
  if (on && at < 0) done.push(i);
  else if (!on && at >= 0) done.splice(at, 1);
  tourSave();
  tourDraw();
}

function tourSet(mode) { tourMem.mode = mode; tourSave(); tourDraw(); }

function tourStep(name, step, i) {
  const on = tourDone(name).includes(i);
  const box = h("button", { class: "tour-tick" + (on ? " on" : ""), type: "button", role: "checkbox", "aria-checked": String(on),
    "aria-label": `${step.t} Mark as ${on ? "not tried" : "tried"}.`, onclick: () => tourTick(name, i, !on) }, icon(on ? "check" : "circle", 15));
  const show = step.go || step.sel ? h("button", { class: "btn tour-show", type: "button", onclick: () => tourShow(name, i) },
    step.go ? "Take me there" : "Show me") : null;
  return h("li", { class: on ? "done" : null }, box, h("span", { class: "tour-text" }, step.t), show);
}

function tourGone() { tourEl?.remove(); tourEl = null; }

function tourDraw() {
  const name = tourTab(), entry = TOUR[name];
  if (!DEMO || tourMem.mode === "off" || !entry) return tourGone();
  tourEl ||= h("aside", { class: "tour", "aria-label": "Guided tour" });
  tourEl.dataset.tab = name;
  if (!tourEl.isConnected) document.body.append(tourEl);
  const folded = tourMem.mode === "min";
  tourEl.classList.toggle("folded", folded);
  if (folded) {
    return fill(tourEl, h("button", { class: "tour-chip", type: "button", title: "Open the tour", "aria-expanded": "false",
      onclick: () => tourSet("open") }, pipArt("waving", 40, PIP_HEAD_BOX), h("span", {}, "Tour")));
  }
  const tried = tourDone(name).length, total = entry.steps.length;
  const at = TOUR_ORDER.indexOf(name), next = TOUR_ORDER[at + 1];
  fill(tourEl,
    h("div", { class: "tour-head" },
      pipButton(entry.mood || "waving", 62, PIP_HEAD_BOX),
      h("div", { class: "tour-title" }, h("h2", {}, entry.title), h("p", { class: "muted" },
        tried >= total ? "All tried. Nicely done!" : `${tried} of ${total} tried`)),
      h("button", { class: "btn-icon", type: "button", title: "About the demo", "aria-label": "About the demo",
        onclick: () => tourAbout() }, icon("info", 16)),
      h("button", { class: "btn-icon", type: "button", title: "Fold the tour away", "aria-label": "Fold the tour away",
        onclick: () => tourSet("min") }, icon("minus", 16))),
    h("p", { class: "tour-lead" }, entry.lead),
    h("ol", { class: "tour-steps" }, entry.steps.map((s, i) => tourStep(name, s, i))),
    h("div", { class: "tour-foot" },
      next ? h("button", { class: "btn primary", type: "button", onclick: () => go(next) }, `Next: ${TOUR[next].title}`, icon("arrow", 14)) : null,
      h("button", { class: "tour-quiet", type: "button", onclick: () => tourSet("off") }, "Hide the tour for good")));
}

// About the demo: the long explanation, in a large dialog (Esc, the backdrop or Close; focus goes back).
function tourAbout() {
  if (document.querySelector(".tour-about-shade")) return;
  const opener = document.activeElement;
  const shade = h("div", { class: "overlay rank-shade tour-about-shade", style: "display:flex", onclick: e => { if (e.target === shade) close(); } });
  const box = h("div", { class: "dialog rank-dialog tabinfo-dialog tour-about", role: "dialog", "aria-modal": "true", tabindex: "-1",
    "aria-label": "About the demo" });
  const close = () => { shade.remove(); document.removeEventListener("keydown", keys, true); opener?.isConnected && opener.focus(); };
  const keys = e => {
    if (topDialog() !== shade) return;
    if (e.key === "Escape") { e.stopImmediatePropagation(); close(); }
    else if (e.key === "Tab") trapTab(box, e);
  };
  const card = (heading, ic, ...kids) => h("section", { class: "rk-card" }, h("h3", { class: "rk-h" }, icon(ic, 14), " ", heading), ...kids);
  const list = items => h("ul", { class: "ti-list" }, items.map(t => h("li", {}, t)));
  fill(box,
    h("div", { class: "rk-head" }, h("div", { class: "ti-av", "aria-hidden": "true" }, icon("sparkle", 22)),
      h("div", { class: "rk-title" }, h("h2", {}, "About the demo"), h("div", { class: "muted small" }, "Sample data, nothing of yours")),
      closeButton(close)),
    h("div", { class: "rk-body" },
      h("div", { class: "rk-col" },
        card("What you are looking at", "eye", h("p", { class: "ti-about" }, TOUR_ABOUT.what), list(TOUR_ABOUT.made)),
        card("Why it is safe", "lock", list(TOUR_ABOUT.safe))),
      h("div", { class: "rk-col" },
        card("What is switched off", "pause", list(TOUR_ABOUT.off)),
        card("Leaving", "arrow", list(TOUR_ABOUT.leave)))));
  document.addEventListener("keydown", keys, true);
  shade.append(box);
  document.body.append(shade);
  box.focus();
}

if (DEMO) {
  // the page redraws a tab by toggling the "on" class of the tab buttons: the tour follows
  new MutationObserver(() => { if (tourEl?.dataset.tab !== tourTab()) tourDraw(); })
    .observe(document.getElementById("tabs"), { subtree: true, attributes: true, attributeFilter: ["class"] });
  tourDraw();
}
