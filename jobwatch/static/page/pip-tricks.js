"use strict";
// -- Pip does tricks. Wherever Pip is on the page it is a button (pipButton): a click plays a trick, never the one just
// played, and says a cheerful line in a bubble. Clicks in quick succession go from a giggle to dizzy to "back to work",
// and now and then there is a party hat. The button's box never changes: the drawing moves inside it by transforms, the
// bubble and the loose bits (feathers, confetti, notes) are drawn on a layer over the page that takes no clicks, and all
// of it is gone after PIP_STAY_MS, on Esc, or with its Pip. Under prefers-reduced-motion a trick is a change of face and
// the line, nothing moving. Nothing is sent, saved or logged.
const PIP_STAY_MS = 4200, PIP_QUICK_MS = 900, PIP_PARTY_ODDS = 1 / 20;
let pipRandom = () => Math.random();  // (a test deals its own)
const PIP_LINES = [
  "One good application beats ten rushed ones!",
  "Small steps still count. Nice one!",
  "That next yes could be one email away!",
  "Your experience is real. Tell it plainly!",
  "A short follow-up can open a long door.",
  "Stretch, sip some water, then onward!",
  "A no clears the way for a better yes!",
  "You only need one great match!",
  "Future you says thanks for today's effort!",
  "Say one answer out loud. Braver already!",
  "Ask for that referral. People like to help!",
  "Progress beats perfection. Keep going!",
  "I believe in you. Chirp chirp!",
  "Sent beats perfect and still in drafts!",
  "Take the break. You've earned it!",
  "You're more ready than you feel!",
  "A curious question makes a great interview!",
  "Look how far you've come already!",
];
// the quick-click ladder and the surprise, each with its own lines
const PIP_EGG_LINES = {
  giggle: ["Hee hee! That tickles!", "Hehe, stop it, you!"],
  dizzy: ["Whoa... everything is spinning!", "So many stars! Which way is up?"],
  grumpy: ["Okay, okay... back to work!", "Hmph! Applications won't send themselves."],
  party: ["Surprise! A party for showing up today!", "Hats on! You deserve a little party!"],
};
const PIP_TRICKS = ["hop", "spin", "flip", "flap", "wave", "peekaboo", "dance", "feathers", "confetti"];
const PIP_LEDGE_TRICKS = ["hop", "flap", "wave", "peekaboo", "feathers", "confetti"];  // peeking over a ledge: no turning over
const PIP_RAISED = `<g class="px-wave"><ellipse class="m-wing" cx="130" cy="59" rx="9.5" ry="22" transform="rotate(34 130 59)"/></g>`;
const PIP_FLAPPING = [["l", 29, 76, -60], ["r", 131, 76, 60]].map(([side, x, y, turn]) =>
  `<g class="px-flap-${side}"><ellipse class="m-wing" cx="${x}" cy="${y}" rx="9" ry="21" transform="rotate(${turn} ${x} ${y})"/></g>`).join("");
const PIP_PEEKERS = [["l", 63, 24], ["r", 97, -24]].map(([side, x, turn]) =>
  `<g class="px-peek-${side}"><ellipse class="m-wing" cx="${x}" cy="67" rx="19" ry="13.5" transform="rotate(${turn} ${x} 67)"/></g>`).join("");
const PIP_SWIRL = cx => `<circle class="m-eye" cx="${cx}" cy="66" r="11"/><path class="px-swirl" d="M${Array.from({ length: 36 }, (_, i) => {
  const a = i / 35 * 4 * Math.PI, d = .5 + i / 35 * 8.5;
  return `${(cx + d * Math.cos(a)).toFixed(1)} ${(66 + d * Math.sin(a)).toFixed(1)}`;
}).join(" L")}"/>`;
const PIP_STARS = `<g transform="translate(80 24)">${[[42, 0], [-21, 10], [-21, -10]].map(([x, y], i) =>
  `<g class="px-orbit" style="animation-delay:${-i * .5}s" transform="translate(${x} ${y})"><path class="m-gold" d="M0 -9 L2.6 -2.8 L9 -2.4 L4 1.8 L5.6 8 L0 4.6 L-5.6 8 L-4 1.8 L-9 -2.4 L-2.6 -2.8Z"/></g>`).join("")}</g>`;
const PIP_PARTY_HAT = `<g class="px-hat" transform="rotate(10 82 36)"><path class="m-warm" d="M62 39 L82 1 L102 39 Q82 30 62 39Z"/>
  <path class="px-stripe" d="M70 25 Q82 21 94 25 M76 14 Q82 12 88 14"/><circle class="m-gold" cx="82" cy="0" r="6.5"/></g>`;
const PIP_JOY = { eyes: true, mouth: true, art: PIP_HAPPY_EYES + PIP_GRIN };
// What each act draws over the pose (`eyes`, `mouth`, `brows`: the pose's own are put away), the loose bits it throws,
// and `still`: the drawing instead when nothing may move.
const PIP_ACTS = {
  hop: PIP_JOY,
  spin: { mouth: true, art: PIP_GRIN },
  flip: PIP_JOY,
  flap: { ...PIP_JOY, art: PIP_JOY.art + PIP_FLAPPING, still: PIP_JOY.art + PIP_RAISED, bits: ["feather", 3] },
  wave: { mouth: true, art: PIP_GRIN + PIP_RAISED },
  peekaboo: { ...PIP_JOY, art: PIP_JOY.art + PIP_PEEKERS, still: PIP_JOY.art + PIP_RAISED },
  dance: { ...PIP_JOY, bits: ["note", 5] },
  feathers: { eyes: true, art: PIP_SHUT_EYES, bits: ["feather", 10] },
  confetti: { ...PIP_JOY, bits: ["confetti", 26] },
  giggle: { ...PIP_JOY, art: PIP_JOY.art + `<ellipse class="m-cheek" cx="50" cy="83" rx="9" ry="6"/><ellipse class="m-cheek" cx="110" cy="83" rx="9" ry="6"/>` },
  dizzy: { eyes: true, mouth: true, brows: true,
    art: `${PIP_SWIRL(65)}${PIP_SWIRL(95)}<path class="m-mouth" d="M70 90 Q75 85 80 90 Q85 95 90 90"/>${PIP_STARS}` },
  grumpy: { mouth: true, brows: true,
    art: `<path class="m-brow px-frown" d="M53 48 L75 57 M107 48 L85 57"/><path class="m-mouth" d="M71 92 Q80 82 89 92"/>
      <path class="px-huff" d="M113 35 Q119 37 119 31 M127 31 Q125 37 131 39 M129 49 Q123 47 121 53 M115 49 Q117 45 111 43"/>` },
  party: { ...PIP_JOY, art: PIP_JOY.art + PIP_PARTY_HAT, bits: ["confetti", 30] },
  // a pose with a prop plays with it (its parts' --play), says one of its own lines and throws its own bits
  play: { mouth: true, art: PIP_GRIN },
};
const pipTricks = { last: null, line: "", at: -Infinity, streak: 0, live: null };  // live: the act on show
const pipStill = () => REDUCED;
// Pip as a button: mascot() inside, the same size, with a hover tilt and eyes that look at the pointer.
function pipButton(mood, width, box) {
  const b = h("button", { class: "pip-btn", type: "button", "aria-label": "Pip, the mascot: press for a trick",
    title: "Click me! I know a few tricks.", onclick: () => pipClick(b), onpointermove: e => pipLook(b, e),
    onpointerleave: () => pipLook(b) }, pipArt(mood, width, box));
  return b;
}
function pipLook(b, e) {
  const art = b.firstElementChild;
  if (!e || pipStill()) { art.style.removeProperty("--look-x"); art.style.removeProperty("--look-y"); return; }
  const r = b.getBoundingClientRect(), dx = e.clientX - (r.left + r.width / 2), dy = e.clientY - (r.top + r.height * .45);
  const far = Math.max(Math.hypot(dx, dy), r.width / 3);
  art.style.setProperty("--look-x", `${(dx / far * 2.5).toFixed(2)}px`);
  art.style.setProperty("--look-y", `${(dy / far * 2.5).toFixed(2)}px`);
}
// The act for the `streak`th click in a row on a Pip in this mood.
function pipPick(streak, mood) {
  if (streak >= 7) return "grumpy";
  if (streak >= 5) return "dizzy";
  if (streak >= 3) return "giggle";
  if (PIP_MOODS[mood]?.lines && pipTricks.last !== "play") return "play";  // a prop: it plays with it, a trick the next time
  if (pipTricks.last !== "party" && pipRandom() < PIP_PARTY_ODDS) return "party";
  const pool = (mood === "peeking" ? PIP_LEDGE_TRICKS : PIP_TRICKS).filter(t => t !== pipTricks.last);
  return pool[Math.floor(pipRandom() * pool.length) % pool.length];
}
function pipWords(act, mood) {
  const pool = ((act === "play" && PIP_MOODS[mood]?.lines) || PIP_EGG_LINES[act] || PIP_LINES).filter(l => l !== pipTricks.line);
  return pool[Math.floor(pipRandom() * pool.length) % pool.length];
}
function pipClick(b) {
  if (document.documentElement.dataset.mascot === "off") return;
  const now = Date.now();
  pipTricks.streak = now - pipTricks.at < PIP_QUICK_MS ? pipTricks.streak + 1 : 1;
  pipTricks.at = now;
  const mood = b.firstElementChild.dataset.mood, act = pipPick(pipTricks.streak, mood), line = pipWords(act, mood);
  pipClear();
  pipSound(act);
  pipTricks.last = act;
  pipTricks.line = line;
  const layer = h("div", { class: "pip-fx", "aria-hidden": "true" });
  const bubble = h("div", { class: "pip-pop", "data-act": act }, line);
  layer.append(bubble);
  document.body.append(layer);
  void b.offsetWidth;  // the same act again plays again
  b.dataset.trick = act;
  pipDress(b);
  pipPlace(bubble, b);
  const bits = act === "play" ? PIP_MOODS[mood].bits : PIP_ACTS[act].bits;
  if (!pipStill() && bits) pipThrow(layer, b, ...bits);
  const moved = () => pipPlace(bubble, b);
  addEventListener("scroll", moved, true);
  addEventListener("resize", moved);
  const timer = setTimeout(pipClear, PIP_STAY_MS);
  // its Pip can leave under it: another tab, a panel done loading, a dialog over it, Settings → Mascot: Hide
  const watch = setInterval(() => {
    const top = topDialog();
    if (!b.isConnected || !b.getClientRects().length || (top && !top.contains(b))) pipClear();
  }, 200);
  pipTricks.live = { b, end() {
    clearTimeout(timer); clearInterval(watch);
    removeEventListener("scroll", moved, true); removeEventListener("resize", moved);
    layer.remove();
  } };
  announce(line);
}
function pipClear() {
  const live = pipTricks.live;
  if (!live) return;
  pipTricks.live = null;
  pipHush();  // its sound goes with it
  live.end();
  delete live.b.dataset.trick;
  pipUndress(live.b);
}
function pipUndress(b) {
  const art = b.firstElementChild;
  art.querySelectorAll(".px").forEach(n => n.remove());
  art.classList.remove("px-no-eyes", "px-no-mouth", "px-no-brows");
  art.removeAttribute("data-play");
}
// The act's face and props, drawn into the body's own group so they bob and tilt with it (again after a change of mood).
function pipDress(b) {
  const act = PIP_ACTS[b.dataset.trick];
  if (!act) return;
  pipUndress(b);
  const art = b.firstElementChild, over = document.createElementNS("http://www.w3.org/2000/svg", "g");
  over.setAttribute("class", "px");
  over.innerHTML = (pipStill() && act.still) || act.art || "";
  for (const part of ["eyes", "mouth", "brows"]) art.classList.toggle(`px-no-${part}`, !!act[part]);
  art.toggleAttribute("data-play", b.dataset.trick === "play");
  art.querySelector(".m-body").parentNode.append(over);
}
// The bubble goes beside its Pip: the first of right, above, below and left that is inside the window and over no
// control, else the one over the least. A header's Pip, at the top right, opens its bubble to the left (where its line
// was, clear of the button under it) or below and to the left. Its faded line's speaker is no control meanwhile.
const PIP_ROW = 48;  // the height of the header's bubble row: what opens to the left stays within it
function pipPlace(bubble, b) {
  const r = b.getBoundingClientRect(), w = bubble.offsetWidth, tall = bubble.offsetHeight, gap = 12, edge = 8;
  const wide = document.documentElement.clientWidth, high = innerHeight;
  const within = (v, size, room) => Math.max(edge, Math.min(v, room - size - edge));
  const head = b.closest(".pip-head"), corner = !!head && r.left > wide / 2;
  const controls = [...document.querySelectorAll("button, a[href], input, select, textarea, summary")]
    .filter(c => c !== b && !(head && c.matches(".pip-mute") && head.contains(c)))
    .map(c => c.getBoundingClientRect()).filter(c => c.width && c.height);
  const shared = (x, y, c) => Math.max(0, Math.min(x + w, c.right) - Math.max(x, c.left))
    * Math.max(0, Math.min(y + tall, c.bottom) - Math.max(y, c.top));
  const mid = r.left + r.width / 2, face = r.top + r.height * .45;
  const sides = corner
    ? [["left", r.left - w - gap, Math.min(r.top + PIP_ROW / 2 - tall / 2, r.top + PIP_ROW - tall)],
      ["below", r.right - w, r.bottom + gap]]
    : [["right", r.right + gap, face - tall / 2], ["above", mid - w / 2, r.top - tall - gap],
      ["below", mid - w / 2, r.bottom + gap], ["left", r.left - w - gap, face - tall / 2]];
  const tries = sides.map(([side, x, y]) => {
    const left = within(x, w, wide), top = within(y, tall, high);
    const covered = controls.reduce((sum, c) => sum + shared(left, top, c), 0);
    return { side, left, top, cost: covered + 1000 * shared(left, top, r) };
  });
  const best = tries.reduce((a, t) => t.cost < a.cost ? t : a);
  const across = best.side === "above" || best.side === "below";
  Object.assign(bubble.style, { left: `${Math.round(best.left)}px`, top: `${Math.round(best.top)}px` });
  bubble.dataset.side = best.side;
  const to = corner && !across ? r.top + PIP_ROW / 2 : face;  // the corner's tail sits where its line's did
  bubble.style.setProperty("--tail", `${Math.round(within(across ? mid - best.left : to - best.top, 6, across ? w : tall))}px`);
}
// Loose bits from Pip's middle: feathers drift down, confetti pops up and falls, notes float away. A header's Pip, in the
// top right corner, throws them all leftward and mostly down. Kept inside the window.
function pipThrow(layer, b, kind, n) {
  const r = b.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
  const wide = document.documentElement.clientWidth, corner = !!b.closest(".pip-head") && r.left > wide / 2;
  for (let i = 0; i < n; i++) {
    const side = corner || !(i % 2) ? -1 : 1, reach = r.width * (corner ? .15 + Math.random() * 1.7 : .35 + Math.random() * .75);
    const dx = Math.max(10 - x, Math.min(side * reach, wide - x - 24));
    const dy = kind === "feather" ? 20 + Math.random() * 70 : kind === "note" ? (corner ? 5 + Math.random() * 65 : -30 - Math.random() * 60)
      : (corner ? -20 : -45) + Math.random() * 110;
    const bit = h("i", { class: `pip-bit pip-${kind} c${i % 4}` });
    if (kind === "note") bit.textContent = i % 3 ? "♪" : "♫";
    bit.style.cssText = `left:${x}px;top:${y}px;--dx:${dx.toFixed(0)}px;--dy:${dy.toFixed(0)}px;` +
      `--turn:${(side * (90 + Math.random() * 260)).toFixed(0)}deg;animation-delay:${(Math.random() * .25).toFixed(2)}s`;
    layer.append(bit);
  }
}
// Esc puts the bubble away first: it is the page's, not the dialog's, unless the focus has moved on to something else.
addEventListener("keydown", e => {
  if (e.key !== "Escape" || !pipTricks.live) return;
  const at = document.activeElement, ours = !at || at === document.body || at.classList.contains("pip-btn")
    || at.classList.contains("dialog");
  pipClear();
  if (ours) { e.preventDefault(); e.stopImmediatePropagation(); }
}, true);
// -- Pip's sounds: soft chirps, coos and trills, made in the browser as they play (Web Audio: no files, nothing fetched
// or sent), one for each act, only on a click or key press on Pip. Each is under a second and quiet (PIP_VOLUME),
// through a low-pass so nothing is sharp, and a new one cuts the last, so quick clicks never pile into noise. Muted by
// the speaker in Pip's bubble or Settings → Mascot sounds (remembered in this browser), and silent with the mascot
// hidden or while the morning brief is being read.
const PIP_VOLUME = .13;
// a note: starts (s), lasts (s), glides from and to (Hz), loudness (0 to 1), its wave and wobble ([times a second, Hz])
const pipChirp = (at, len, from, to, loud = 1) => ({ at, len, from, to, loud, wave: "sine" });
const pipCoo = (at, len, from, to, loud = .9) => ({ at, len, from, to, loud, wave: "triangle", wobble: [7, from * .035] });
const pipTrill = (at, len, from, to, rate, loud = .7) => ({ at, len, from, to, loud, wave: "sine", wobble: [rate, from * .09] });
const PIP_SOUNDS = {
  hop: [pipChirp(0, .09, 880, 1320), pipChirp(.12, .1, 990, 1560, .9)],
  spin: [{ ...pipChirp(0, .44, 520, 1480, .7), wobble: [12, 30] }],
  flip: [pipChirp(0, .14, 1200, 700), pipChirp(.17, .18, 720, 1400)],
  flap: [pipTrill(0, .38, 720, 840, 18)],
  wave: [pipChirp(0, .11, 1050, 1180), pipChirp(.16, .17, 880, 780, .85)],
  peekaboo: [pipCoo(0, .24, 420, 380), pipChirp(.34, .13, 900, 1500)],
  dance: [pipChirp(0, .1, 784, 800), pipChirp(.13, .1, 988, 1000), pipChirp(.26, .1, 880, 900), pipChirp(.39, .16, 1175, 1200)],
  feathers: [pipCoo(0, .38, 470, 390, .8)],
  confetti: [pipChirp(0, .08, 660, 700, .8), pipChirp(.07, .08, 880, 920, .8), pipChirp(.14, .08, 1100, 1150, .8), pipChirp(.21, .18, 1320, 1500, .8)],
  giggle: [0, 1, 2, 3].map(i => pipChirp(i * .09, .07, 1350 - i * 70, 1100 - i * 70, .75)),
  dizzy: [{ ...pipChirp(0, .62, 900, 360, .65), wobble: [9, 70] }],
  grumpy: [pipCoo(0, .17, 300, 240, .8), pipCoo(.22, .28, 270, 200, .8)],
  party: [pipChirp(0, .1, 784, 790), pipChirp(.12, .1, 784, 790), pipChirp(.24, .11, 1047, 1060), pipTrill(.38, .38, 1319, 1319, 14)],
  play: [pipChirp(0, .1, 880, 1050, .85), pipChirp(.15, .18, 1050, 1480, .85)],
};
// The act's notes set up on an audio context from `start` (its own clock): {out, sources, end}.
function pipSchedule(ctx, act, start) {
  const out = ctx.createGain(), warm = ctx.createBiquadFilter(), sources = [];
  out.gain.value = PIP_VOLUME;
  warm.type = "lowpass"; warm.frequency.value = 3200;
  out.connect(warm); warm.connect(ctx.destination);
  let end = start;
  for (const n of PIP_SOUNDS[act]) {
    const from = start + n.at, to = from + n.len, tone = ctx.createOscillator(), fade = ctx.createGain();
    tone.type = n.wave;
    tone.frequency.setValueAtTime(n.from, from);
    tone.frequency.exponentialRampToValueAtTime(n.to, to);
    fade.gain.setValueAtTime(0, from);
    fade.gain.linearRampToValueAtTime(n.loud, from + Math.min(.025, n.len / 3));  // a soft start: no click
    fade.gain.exponentialRampToValueAtTime(.001, to);
    tone.connect(fade); fade.connect(out);
    if (n.wobble) {
      const wobble = ctx.createOscillator(), depth = ctx.createGain();
      wobble.frequency.value = n.wobble[0]; depth.gain.value = n.wobble[1];
      wobble.connect(depth); depth.connect(tone.frequency);
      wobble.start(from); wobble.stop(to); sources.push(wobble);
    }
    tone.start(from); tone.stop(to); sources.push(tone);
    end = Math.max(end, to);
  }
  return { out, sources, end };
}
let soundsOn = remembered("sounds", "on") !== "off";
let pipCtx = null, pipSinging = null;  // the audio context (made at the first sound, never before) and the sound playing
function pipHush() {
  const was = pipSinging;
  pipSinging = null;
  if (!was) return;
  const now = pipCtx.currentTime;
  was.out.gain.setTargetAtTime(0, now, .012);
  for (const s of was.sources) { try { s.stop(now + .06); } catch { /* it has ended */ } }
}
function pipSound(act) {
  if (!soundsOn || !PIP_SOUNDS[act] || briefTalking()) return;
  try {
    const Context = window.AudioContext || window.webkitAudioContext;
    if (!pipCtx && !Context) return;
    pipCtx ||= new Context();
    if (pipCtx.state === "suspended") pipCtx.resume()?.catch?.(() => {});
    pipHush();
    pipSinging = pipSchedule(pipCtx, act, pipCtx.currentTime + .03);
  } catch { /* no sound here: the trick plays on without it */ }
}
function paintMute(b) {
  b.setAttribute("aria-pressed", String(soundsOn));
  b.title = soundsOn ? "Pip's sounds are on: click to mute" : "Pip is muted: click for sounds";
  fill(b, icon(soundsOn ? "volume" : "mute", 13));
}
// The small speaker in Pip's bubble.
function muteButton() {
  const b = h("button", { class: "pip-mute", type: "button", "aria-label": "Pip's sounds", onclick: () => setPipSounds(!soundsOn) });
  paintMute(b);
  return b;
}
function soundsControl(host = h("div", { class: "sounds-ctl" })) {
  fill(host, segmented([["on", "On"], ["off", "Off"]], soundsOn ? "on" : "off", v => setPipSounds(v === "on")));
  return host;
}
function paintSounds() {
  for (const b of document.querySelectorAll(".pip-mute")) paintMute(b);
  // (the control just clicked has drawn itself, and keeps the focus)
  for (const c of document.querySelectorAll(".sounds-ctl")) if (!c.contains(document.activeElement)) soundsControl(c);
}
function setPipSounds(on) {
  soundsOn = on;
  remember("sounds", on ? "on" : "off");
  if (!on) pipHush();
  paintSounds();
  announce(on ? "Pip's sounds are on" : "Pip is muted");
}
addEventListener("storage", e => { if (e.key === "jobwatch.sounds") { soundsOn = e.newValue !== "off"; paintSounds(); } });

