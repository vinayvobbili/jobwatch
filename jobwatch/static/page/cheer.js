"use strict";
let toastTimer;
// tone: "win" for good news, "onward" for a no or a skip, nothing for the rest (see .toast[data-tone]).
function toast(text, undo, tone, label = "Undo", ms = 6000) {
  const t = document.getElementById("toast");
  document.getElementById("toastText").textContent = plain(String(text));
  t.dataset.tone = tone || "";
  const b = document.getElementById("toastUndo");
  b.textContent = label;
  b.style.display = undo ? "" : "none";
  b.onclick = async () => { t.style.display = "none"; await undo(); };
  t.style.display = "flex";
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.style.display = "none"; }, ms);
}

// -- delight: small celebrations for real progress. All of it stays still under "reduce motion".

const CONFETTI = ["#5a5cf2", "#a24af0", "#10b981", "#f59e0b", "#3b82f6", "#ec4899", "#22d3ee"];

// Paper confetti from an element (or the top of the screen), drawn on a throwaway canvas.
function confetti(from, { count = 90, power = 1 } = {}) {
  if (REDUCED || artOff()) return;
  const canvas = h("canvas", { style: "position:fixed;inset:0;pointer-events:none;z-index:30" });
  const dpr = devicePixelRatio || 1, W = innerWidth, H = innerHeight;
  canvas.width = W * dpr; canvas.height = H * dpr; canvas.style.width = W + "px"; canvas.style.height = H + "px";
  document.body.append(canvas);
  const ctx = canvas.getContext("2d"); ctx.scale(dpr, dpr);
  const r = from && from.getBoundingClientRect ? from.getBoundingClientRect() : { left: W / 2, top: H * .25, width: 0, height: 0 };
  const ox = r.left + r.width / 2, oy = r.top + r.height / 2;
  const bits = Array.from({ length: count }, () => {
    const a = -Math.PI / 2 + (Math.random() - .5) * Math.PI * 1.1, v = (6 + Math.random() * 9) * power;
    return { x: ox, y: oy, vx: Math.cos(a) * v, vy: Math.sin(a) * v, w: 5 + Math.random() * 6, h: 8 + Math.random() * 8,
      rot: Math.random() * 6, vr: (Math.random() - .5) * .4, color: CONFETTI[Math.floor(Math.random() * CONFETTI.length)],
      round: Math.random() < .3 };
  });
  const start = performance.now(), life = 1800 + 400 * power;
  (function frame(now) {
    const t = now - start;
    ctx.clearRect(0, 0, W, H);
    ctx.globalAlpha = Math.max(0, 1 - Math.max(0, t - life * .6) / (life * .4));
    for (const b of bits) {
      b.vx *= .985; b.vy = b.vy * .985 + .32; b.x += b.vx; b.y += b.vy; b.rot += b.vr;
      ctx.save(); ctx.translate(b.x, b.y); ctx.rotate(b.rot); ctx.fillStyle = b.color;
      if (b.round) { ctx.beginPath(); ctx.arc(0, 0, b.w / 2, 0, 7); ctx.fill(); }
      else ctx.fillRect(-b.w / 2, -b.h / 2, b.w, b.h * Math.abs(Math.cos(b.rot * 2)) + 2);
      ctx.restore();
    }
    if (t < life) requestAnimationFrame(frame); else canvas.remove();
  })(start);
}

// Slide a card out and close the gap it leaves.
async function leave(el, dir = 1) {
  if (!el) return;
  if (REDUCED) return el.remove();
  if (el.tagName === "TR") {  // a table row only fades: its height isn't its own to close
    await el.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 220, easing: "ease-out", fill: "forwards" }).finished;
    return el.remove();
  }
  const hgt = el.offsetHeight;
  await el.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: `translateX(${dir * 48}px) scale(.98)` }],
    { duration: 260, easing: "cubic-bezier(.4,0,1,1)", fill: "forwards" }).finished;
  await el.animate([{ height: hgt + "px", marginTop: "12px", marginBottom: "12px", paddingTop: "18px", paddingBottom: "16px" },
    { height: "0px", marginTop: "0px", marginBottom: "0px", paddingTop: "0px", paddingBottom: "0px" }],
    { duration: 220, easing: "ease-out", fill: "forwards" }).finished;
  el.remove();
}

// Numbers roll up from zero when a page opens.
function countUp(el, n) {
  if (REDUCED || !n || main.classList.contains("quiet")) { el.textContent = Number(n).toLocaleString(); return; }
  const start = performance.now(), dur = 700 + Math.min(600, n * 4);
  (function frame(now) {
    const k = Math.min(1, (now - start) / dur), eased = 1 - Math.pow(1 - k, 3);
    el.textContent = Math.round(n * eased).toLocaleString();
    if (k < 1) requestAnimationFrame(frame);
  })(start);
}

function bump(el) { if (!el || REDUCED) return; el.classList.remove("bump"); void el.offsetWidth; el.classList.add("bump"); }

// A job search is mostly waiting and hearing no, so the page stays on the person's side: every step they take gets
// a kind word, and every no gets put in its place. One picked at random, so it doesn't read like a form letter.
const pick = list => list[Math.floor(Math.random() * list.length)];
const CHEERS = ["Nice work!", "Another one out the door.", "That's momentum. Keep going!", "Shot taken. Good luck!",
  "One step closer.", "You showed up. That's the hard part."];
const cheer = () => pick(CHEERS);
const QUEUED = ["Good pick.", "Worth a shot.", "This one could be it.", "Nice find."];
const SKIPPED = ["Onward.", "Not the one. Next!", "Saving room for a better fit.", "Good filter."];
const PASSED = ["Their loss. Onward.", "Their loss: someone else will say yes.", "Not your fit, not your fault. Next!",
  "Every no clears the way for the right yes.", "It stings, and it says nothing about what you're worth."];
// The toast for an application moved to a stage, from its card, its table row or its gone-quiet bar.
function stageWords(company, to) {
  return {
    screening: `📞 ${company} wants to talk. Nice!`, interviewing: `🎯 Interviewing at ${company}. You've got this.`,
    offer: `🥂 An offer from ${company}! Congratulations!`, rejected: `🌱 ${company} passed. ${pick(PASSED)}`,
    withdrawn: `Withdrawn from ${company}. Good call: your time is worth protecting.`,
    closed: `${company}: marked closed by the company.`,
    applied: `${company}: back to applied.` }[to] || `${company}: marked ${to}.`;
}
const TONES = { applied: "win", queued: "win", screening: "win", interviewing: "win", offer: "win",
  rejected: "onward", withdrawn: "onward", closed: "onward", skipped: "onward", snoozed: "onward" };

// The day's hello on Today, by the local hour.
// The greeting ends in an emoji, so a dash joins it to the line, not a full stop.
function todayLine(hello, companies, matching) {
  const watched = companies === 1 ? "company you watch" : `${companies} companies you watch`;
  return matching === 0 ? `${hello} — no roles waiting from the ${watched}.` : `${hello} — new roles at the ${watched}, best fit first.`;
}
function greeting(hour) {
  return hour < 5 ? "Burning the midnight oil 🌙" : hour < 12 ? "Good morning ☀️" : hour < 17 ? "Good afternoon 🌤️"
    : "Good evening 🌆";
}

function showError(where, err) {
  where.replaceChildren(h("div", { class: "card error" }, String(err.message || err)));
}

// approx: worked out from a job site's "2 weeks ago", not a date the posting gives
function age(days, approx) {
  if (days === null || days === undefined) return "";
  return days === 0 ? "posted today" : `posted ${approx ? "about " : ""}${days}d ago`;
}
// The youngest a posting can be, in days: its age, or for one with no posting date the whole days since jobwatch
// first saw it (`ingested`): it can't have been posted after that. Posted within goes by this (Job.least_age_days).
function leastAge(job) {
  if (job.age_days != null) return job.age_days;
  const at = Date.parse(job.ingested);
  return Number.isNaN(at) ? null : Math.max(0, Math.floor((Date.now() - at) / 86400000));
}
// A card's "date unknown", for a posting that gives no date (age_days null; a list that sends no age says nothing).
function undated(job) {
  if (job.age_days !== null) return null;
  const days = leastAge(job);
  return h("span", { class: "posted undated", title: "Posting date unknown: the posting gives none." +
    (days === null ? "" : ` jobwatch first saw it ${exactTime(job.ingested)}` +
      (days ? `, so it is at least ${days} day${days === 1 ? "" : "s"} old` : "") + ", and Posted within goes by that.") },
    "date unknown");
}

// "just now", "12 min ago", "2 h ago", "3 days ago", from an ISO time.
function ago(iso) {
  const min = Math.max(0, (Date.now() - new Date(iso).getTime()) / 60000);
  if (min < 1) return "just now";
  if (min < 60) return `${Math.round(min)} min ago`;
  if (min < 48 * 60) return `${Math.round(min / 60)} h ago`;
  return `${Math.round(min / 1440)} days ago`;
}

// "8 AM", "2:30 PM": the time of day of an ISO time, on the hour without the minutes.
function clock(iso) {
  const t = new Date(iso);
  return t.toLocaleTimeString(undefined, { hour: "numeric", ...(t.getMinutes() ? { minute: "2-digit" } : {}) });
}
// "Dec 2, 2026, 9:14 AM": an ISO time as this computer's date and time; a plain day stays a day, anything else is "".
function exactTime(iso) {
  const s = String(iso || "").trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return fmtDay(s) + `, ${s.slice(0, 4)}`;
  const d = new Date(s);
  return !s || isNaN(d) ? ""
    : d.toLocaleString("en-US", { year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

// Where a job came from (the server's `sources`, every way it was seen, the first one first: see origin.py) and when
// jobwatch ingested it, which is not when it was posted. One icon and one colour per kind of source; two ways are
// named and any more counted. The tooltips have each with its exact local date and time.
const SOURCE_LOOK = { board: ["building", "--tip-green"], alert: ["bell", "--tip-orange"], list: ["layers", "--tip-sky"],
  hn: ["chat", "--tip-rose"], vc: ["trendup", "--tip-violet"], link: ["link", "--tip-indigo"],
  pasted: ["clip", "--tip-teal"], hand: ["pencil", "--tip-teal"], you: ["pencil", "--tip-teal"] };
const SOURCES_NAMED = 2;
const sourcesSaid = list => list.map(s => `${s.label}: ${exactTime(s.at) || "time not kept"}`).join("\n");
// What each kind of source means, in plain words: first in its chip's tooltip ("alert" and "list" look alike).
const SOURCE_MEANS = { board: "read from the job board itself", alert: "from a job-alert email",
  list: "read from a list page open in your browser", hn: "from a post in Hacker News' monthly \"Who is hiring?\" thread",
  vc: "from a venture fund's board of the companies it backs", link: "you added it by its link",
  pasted: "you pasted the posting in", hand: "you typed it in", you: "you added it" };
const sourceMeans = s => `${s.label}: ${SOURCE_MEANS[s.kind] || SOURCE_MEANS.you}.`;
function sourceChips(job) {
  const all = job?.sources || [];
  if (!all.length) return [];
  const tip = `Where jobwatch saw this job:\n${sourcesSaid(all)}`;
  return [all.slice(0, SOURCES_NAMED).map(s => {
    const [ico, color] = SOURCE_LOOK[s.kind] || SOURCE_LOOK.you;
    return h("span", { class: "src", "data-kind": s.kind, style: `--sc:var(${color})`, title: `${sourceMeans(s)}\n\n${tip}` },
      icon(ico, 12), h("span", { class: "src-name" }, s.label));
  }), all.length > SOURCES_NAMED ? h("span", { class: "src-more", title: tip }, `+${all.length - SOURCES_NAMED}`) : null]
    .flat().filter(Boolean);
}
function originLine(job) {
  const chips = sourceChips(job), when = exactTime(job?.ingested);
  if (!chips.length && !when) return null;
  return h("div", { class: "origin" }, chips, when ? h("span", { class: "ingested",
    title: `Ingested ${when}: when jobwatch first recorded this job. The posting's own date is separate.` },
    icon("clock", 12), `Ingested ${/^\d{4}-\d{2}-\d{2}$/.test(job.ingested) ? when : ago(job.ingested)}`) : null);
}
// "a", "a and b", "a, b and c".
function listed(items, word = "and") { return items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} ${word} ${items.at(-1)}`; }

// A job whose board's hosted job pages are offline: where to apply instead (the server's link_note).
function linkNote(job) {
  return job.link_note ? h("div", { class: "warns linknote" }, h("b", {}, "Link: "), job.link_note) : null;
}

function people(list, most = 3) {
  const names = list.slice(0, most).map(p => (p.position ? `${p.name} (${p.position})` : p.name) +
    (p.why ? ` — ${p.why}` : ""));
  return names.join("; ") + (list.length > most ? ` and ${list.length - most} more` : "");
}

