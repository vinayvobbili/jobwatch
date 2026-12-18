"use strict";
// Small original pictures for the first things a new user sees (the lively first pass): the Queue's empty state (job
// cards sliding into a tray), the first run's "Nothing to watch yet" card (job boards under a magnifier) and a tiny Pip
// cheer for the first job queued. Drawn here in the theme's colours (empty-art.css); still when motion is off.

const svgArt = (cls, label, box, body) => {
  const wrap = h("div", { class: "art " + cls, role: "img", "aria-label": label });
  wrap.innerHTML = `<svg viewBox="${box}" aria-hidden="true">${body}</svg>`;
  return wrap;
};

// Three cards on their way to a tray with a bookmark: "press Queue on Today and they land here".
const queueArt = () => svgArt("art-queue", "Job cards sliding into a tray", "0 0 300 84", `
  <g class="a-card a-c1"><rect x="8" y="14" width="64" height="44" rx="8"/><rect class="a-line" x="16" y="24" width="36" height="5" rx="2.5"/><rect class="a-line a-short" x="16" y="35" width="24" height="4" rx="2"/><circle class="a-dot a-good" cx="58" cy="46" r="5"/></g>
  <g class="a-card a-c2"><rect x="62" y="22" width="64" height="44" rx="8"/><rect class="a-line" x="70" y="32" width="38" height="5" rx="2.5"/><rect class="a-line a-short" x="70" y="43" width="26" height="4" rx="2"/><circle class="a-dot a-warn" cx="112" cy="54" r="5"/></g>
  <path class="a-flow" d="M136 44 C150 18 176 18 190 40"/><path class="a-head" d="M183 32 L192 42 L180 45"/>
  <path class="a-tray" d="M196 40 H292 L284 74 Q283 78 279 78 H209 Q205 78 204 74 Z"/>
  <path class="a-mark" d="M236 18 H258 V50 L247 42 L236 50 Z"/><path class="a-spark" d="M222 22 l3 -7 l3 7 l7 3 l-7 3 l-3 7 l-3 -7 l-7 -3 Z"/>`);

// Job boards under a magnifier, one of them pinged: "jobwatch reads these for you". Sits on the welcome card's gradient.
const watchArt = () => svgArt("art-watch", "Job boards under a magnifying glass", "0 0 160 104", `
  <g class="a-board"><rect x="6" y="38" width="74" height="22" rx="7"/><rect class="a-line" x="15" y="46" width="38" height="5" rx="2.5"/><circle class="a-dot a-ping" cx="68" cy="49" r="4"/></g>
  <g class="a-board"><rect x="22" y="66" width="74" height="22" rx="7"/><rect class="a-line" x="31" y="74" width="30" height="5" rx="2.5"/><circle class="a-dot" cx="84" cy="77" r="4"/></g>
  <g class="a-board"><rect x="40" y="10" width="74" height="22" rx="7"/><rect class="a-line" x="49" y="18" width="44" height="5" rx="2.5"/><circle class="a-dot" cx="102" cy="21" r="4"/></g>
  <g class="a-glass"><circle cx="118" cy="56" r="24"/><path d="M135 74 L152 94"/><path class="a-glint" d="M104 46 Q108 38 117 36"/></g>`);

// The Queue's empty state with its picture between the title and the line.
function queueEmpty() {
  const card = livelyEmpty("waiting", "Your queue is ready when you are",
    "Open Today, press Queue on the jobs worth a shot, and they land here in the order to apply to them.", findJobsButton());
  if (!artOff()) card.querySelector("p").before(queueArt());
  return card;
}

// The first job ever queued: Pip pops up for a moment. Whether it is the first is the server's to say (/api/mark's
// first_queued: a browser's memory can't know the history). Nothing when the mascot or art is off.
function firstQueuedCheer() {
  if (document.querySelector(".first-cheer") || artOff() || document.documentElement.dataset.mascot === "off") return;
  const pop = h("div", { class: "first-cheer", role: "status" }, pipArt("celebrating", 78),
    h("div", {}, h("b", {}, "Your first one is in the queue!"), h("span", {}, "That's the hardest step. Nice start.")));
  document.body.append(pop);
  setTimeout(() => { pop.classList.add("bye"); setTimeout(() => pop.remove(), REDUCED ? 0 : 400); }, 4200);
}
