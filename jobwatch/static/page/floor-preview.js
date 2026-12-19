"use strict";
// Under the pay floor's field (Settings > Your search and the Filters dialog's Pay part): a bar for each of a few floors
// around the saved one, with how many open jobs it keeps (GET /api/floors, counted by the filters themselves). A bar
// puts its floor in the field; the field's own Save keeps it, as when typed. Counted only once it is on screen.
const FLOOR_TYPING_MS = 600;
function floorPreview(minPay, requirePay) {
  const bars = h("div", { class: "fp-bars", role: "group", "aria-label": "Jobs each pay floor keeps" });
  const note = h("p", { class: "fp-note", role: "status" });
  const box = h("div", { class: "fp" },
    h("div", { class: "fp-head" }, icon("dollar", 13), "What each floor keeps",
      h("span", { class: "muted" }, "click one to try it")), bars, note);
  let data = null, asked = 0, timer = 0, seen = false;
  const picked = () => Math.max(0, Math.round(Number(minPay.value) || 0));
  const words = n => n ? floorWords(n) : "No floor";

  const draw = () => {
    const now = data.floors.find(f => f.floor === data.current), most = Math.max(1, ...data.floors.map(f => f.kept));
    const focused = bars.contains(document.activeElement) ? document.activeElement.dataset.floor : null;
    fill(bars, data.floors.map(({ floor, kept }) => {
      const diff = kept - now.kept, saved = floor === data.current, on = floor === picked();
      const delta = saved ? "now" : diff ? `${diff > 0 ? "+" : "−"}${Math.abs(diff).toLocaleString()}` : "same";
      return h("button", { type: "button", class: "fp-row" + (saved ? " saved" : "") + (on ? " on" : ""),
        "data-floor": String(floor), "aria-pressed": String(on),
        "aria-label": `${words(floor)}: ${kept.toLocaleString()} jobs, ${saved ? "your saved floor" : delta}`,
        onclick: () => {
          minPay.value = floor || "";
          minPay.dispatchEvent(new Event("input", { bubbles: true }));
          minPay.dispatchEvent(new Event("change", { bubbles: true }));
        } },
        h("span", { class: "fp-floor" }, words(floor)),
        h("span", { class: "fp-track" }, h("i", { style: `width:${(kept / most * 100).toFixed(1)}%` })),
        h("b", { class: "fp-kept" }, kept.toLocaleString()),
        h("span", { class: "fp-delta" + (saved ? " is-now" : diff > 0 ? " up" : diff < 0 ? " down" : "") }, delta));
    }));
    if (focused !== null) bars.querySelector(`[data-floor="${focused}"]`)?.focus();
    const n = data.unposted.toLocaleString();
    note.textContent = (requirePay.checked ? "Jobs with no posted pay are left out (“Only jobs that list pay” is ticked)."
      : `Jobs with no posted pay always show: ${n} now.`) +
      (data.own ? ` ${data.own.toLocaleString()} from boards with their own floor don't move.` : "") +
      (picked() !== data.current ? " Not saved yet." : "");
  };

  const load = async () => {
    const mine = ++asked, listed = requirePay.checked ? 1 : 0;
    if (!data) fill(note, busyNote("Counting your open jobs…"));
    box.classList.add("counting");
    try {
      const got = await api(`/api/floors?listed=${listed}` + (picked() ? `&floor=${picked()}` : ""));
      if (mine !== asked) return;
      data = got;
      draw();
    } catch (e) {
      if (mine !== asked) return;
      data = null;
      fill(bars);
      fill(note, h("span", { class: "error" }, `Couldn't count the jobs: ${e.message}`));
    }
    box.classList.remove("counting");
  };

  // A floor already counted is only marked; another one, once typing stops, is counted with the rest.
  minPay.addEventListener("input", () => {
    if (!seen) return;
    clearTimeout(timer);
    if (data?.floors.some(f => f.floor === picked())) draw();
    else timer = setTimeout(load, FLOOR_TYPING_MS);
  });
  requirePay.addEventListener("change", () => { if (seen) load(); });
  const watch = new IntersectionObserver(entries => {
    if (!entries.some(e => e.isIntersecting)) return;
    watch.disconnect();
    seen = true;
    load();
  });
  watch.observe(box);
  return box;
}
