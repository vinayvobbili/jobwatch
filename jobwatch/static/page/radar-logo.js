"use strict";
// The header logo is a radar: its sweep turns while the boards are being checked for new jobs. Nothing is asked of
// the server here; whoever on the page already knows a check is running says so (radarChecking): the page's own
// run (startCheck), and Today's and Activity's status of the background checks.
const RADAR_WORDS = "Checking for new jobs";
const RADAR_STALE_MS = 12000;  // a background status is read every 5s while running: unheard this long, it is unknown
const radarUntil = new Map();  // who says a check is running -> until when that is believed
let radarTimer = null;
function radarChecking(who, running, ttl = 0) {
  if (running) radarUntil.set(who, ttl ? Date.now() + ttl : Infinity);
  else radarUntil.delete(who);
  drawRadar();
}
function drawRadar() {
  clearTimeout(radarTimer);
  const now = Date.now();
  for (const [who, until] of radarUntil) if (until <= now) radarUntil.delete(who);
  const svg = document.querySelector(".radar-logo"), brand = svg?.closest(".brand");
  if (!brand) return;
  const on = radarUntil.size > 0;
  svg.classList.toggle("checking", on);
  if (on) {
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", RADAR_WORDS);
    svg.removeAttribute("aria-hidden");
    brand.title = RADAR_WORDS;
  } else {
    svg.removeAttribute("role");
    svg.removeAttribute("aria-label");
    svg.setAttribute("aria-hidden", "true");
    brand.removeAttribute("title");
  }
  const soonest = Math.min(...radarUntil.values());
  if (Number.isFinite(soonest)) radarTimer = setTimeout(drawRadar, soonest - now);
}
