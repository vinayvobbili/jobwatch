"use strict";
// Demo mode (jobwatch/demo): the first run's "Try it with sample data" button on the real page, and on the demo page
// itself the Exit demo button of its strip. The demo is a second jobwatch on a throwaway folder of made-up jobs, on a
// port of its own (web.py: /api/demo/start, /api/demo/exit); this page only asks for it and goes there. The tour is
// tour.js.

const DEMO = document.documentElement.dataset.demo === "on";

// The button: the first run's welcome and its "nothing to watch yet" card offer it beside their own next steps.
function demoButton(cls = "btn") {
  const b = h("button", { class: `${cls} demo-try`, type: "button", onclick: () => startDemo(b),
    title: "Look around jobwatch with made-up jobs, interviews and pay. Nothing of yours is used or changed." },
  icon("sparkle", 15), "Try it with sample data");
  return b;
}

// Start the demo and go there. The loading panel (radar, tips, seconds) shows while it starts; a failure says why,
// right there, with Try again.
async function startDemo(opener) {
  if (document.querySelector(".demo-shade")) return;
  const shade = h("div", { class: "overlay rank-shade demo-shade", style: "display:flex" });
  const box = h("div", { class: "dialog demo-load", role: "dialog", "aria-modal": "true", tabindex: "-1",
    "aria-label": "Opening the sample data" });
  const close = () => { shade.remove(); if (opener?.isConnected) opener.focus(); };
  shade.append(box);
  document.body.append(shade);
  box.focus();
  const wait = waitScreen("demo", { title: "Opening the sample data", expected: 6, inline: true,
    note: "A small second jobwatch, with made-up jobs. Yours stays as it is." });
  box.replaceChildren(wait.node);
  try {
    const { url } = await api("/api/demo/start", {});
    await wait.settle();
    wait.finish(true);
    box.replaceChildren(h("p", { class: "demo-go", role: "status" }, icon("check", 16), "Ready. Opening it…"));
    location.assign(url);
  } catch (e) {
    wait.finish(false);
    box.replaceChildren(
      h("h2", {}, "The sample data didn't open"),
      h("p", { class: "demo-error", role: "alert" }, e.message),
      h("div", { class: "row" },
        h("button", { class: "btn primary", type: "button", onclick: () => { close(); startDemo(opener); } }, icon("refresh", 14), "Try again"),
        closeButton(close)));
  }
}

// Exit demo, on the demo page: back to the page you use, or (when none is running) a word that it is over. The demo
// stops itself and clears its folder.
async function exitDemo(btn) {
  btn.disabled = true;
  btn.textContent = "Leaving…";
  try {
    const { url } = await api("/api/demo/exit", {});
    if (url) return location.assign(url);
    demoEnded();
  } catch (e) {
    btn.disabled = false;
    btn.textContent = "Exit demo";
    btn.title = e.message;
  }
}
function demoEnded() {
  document.body.replaceChildren(h("main", { class: "demo-ended" },
    livelyEmpty("waving", "The sample data is closed", "Nothing of yours was used. You can close this tab. " +
      "To use jobwatch, run jobwatch in a terminal, or open its page again.")));
}
if (DEMO) document.getElementById("exitDemo")?.addEventListener("click", e => exitDemo(e.currentTarget));
