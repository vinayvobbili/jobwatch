"use strict";
// -- reading aloud with the browser: only a voice that runs on this computer (localService), never one that sends the
// text to a cloud service (Chrome's "Google" voices, Edge's "Online" ones), and never the browser's default, which may
// be one of those. English, the nicer voices first.
const NOVELTY_VOICE = /^(Albert|Bad News|Bahh|Bells|Boing|Bubbles|Cellos|Eddy|Flo|Fred|Good News|Grandma|Grandpa|Jester|Junior|Kathy|Organ|Ralph|Reed|Rocko|Sandy|Shelley|Superstar|Trinoids|Whisper|Wobble|Zarvox)\b/;
function localVoice(voices) {
  const rank = v => (/premium|enhanced|natural/i.test(v.name) ? 8 : 0) + (/^(Ava|Samantha|Zoe|Allison|Serena|Daniel)\b/.test(v.name) ? 4 : 0)
    + (/^en[-_]US$/i.test(v.lang) ? 2 : 0) + (v.default ? 1 : 0) - (NOVELTY_VOICE.test(v.name) ? 20 : 0);
  return [...voices].filter(v => v.localService === true && /^en([-_]|$)/i.test(v.lang)).sort((a, b) => rank(b) - rank(a))[0] || null;
}
// That voice, once the browser has listed its voices (Chrome does after a moment); null when none runs here.
function whenLocalVoice(wait = 1500) {
  const synth = window.speechSynthesis;
  if (!synth || !window.SpeechSynthesisUtterance) return Promise.resolve(null);
  if (synth.getVoices().length) return Promise.resolve(localVoice(synth.getVoices()));
  return new Promise(resolve => {
    const done = () => { clearTimeout(timer); synth.removeEventListener?.("voiceschanged", done); resolve(localVoice(synth.getVoices())); };
    const timer = setTimeout(done, wait);
    synth.addEventListener?.("voiceschanged", done);
  });
}
function localUtterance(text, voice) {
  const u = new SpeechSynthesisUtterance(text);
  u.voice = voice;
  u.lang = voice.lang;
  return u;
}

// -- the morning brief: Today's Play button. GET /api/brief writes it from jobwatch's own data (daybrief.py); Kokoro on
// this computer reads it (POST /api/brief/audio, one clip a sentence), else a browser voice that runs on this computer.
// Its text is on the page with the sentence being read lit, and Pip beside it talks. It never plays by itself: only
// Play, Play again and Resume make a sound. Leaving Today or Close stops it.
const brief = { state: "off", run: 0, data: null, at: 0, player: null, abort: null, ui: null };
const briefTalking = () => brief.state === "playing";
const BRIEF_USUAL_S = 10;  // the voice, before this browser has timed one
const BRIEF_ICONS = { hello: "sparkle", interviews: "calendar", followups: "send", jobs: "briefcase", queue: "bookmark", bye: "star" };
const BRIEF_NO_VOICE = "No voice on this computer: this browser has none that runs here, only online ones (which would send your brief away) or none at all. So nothing is read out; the brief is below to read.";
function briefButton() {
  return h("button", { class: "btn brief-play", type: "button", onclick: briefPlay,
    title: "Hear today in about 45 seconds: interviews, follow-ups and the best new jobs. The voice stays on this computer." },
    icon("play", 13), "Play brief");
}
// The panel: one for the visit, kept across Today's redraws, hidden until Play.
function briefBox() {
  if (brief.ui) return brief.ui.box;
  const ui = brief.ui = {
    voice: h("span", { class: "brief-voice" }), ctl: h("div", { class: "brief-ctl" }),
    wait: h("div", { class: "brief-wait", hidden: true }), note: h("p", { class: "brief-note", role: "status", hidden: true }),
    lines: h("ol", { class: "brief-lines" }),
  };
  ui.box = h("section", { class: "card brief", hidden: true, "aria-label": "Morning brief", "data-state": "off",
      onkeydown: e => { if (e.key === "Escape" && !pipTricks.live) { e.preventDefault(); briefClose(true); } } },
    h("div", { class: "brief-pip" }, pipButton("talking", 104, PIP_HEAD_BOX)),
    h("div", { class: "brief-body" },
      h("div", { class: "brief-top" }, h("h3", {}, icon("volume", 17), "Morning brief"), ui.voice, ui.ctl),
      ui.wait, ui.note, ui.lines));
  return ui.box;
}
function briefState(state) {
  brief.state = state;
  const ui = brief.ui;
  ui.box.dataset.state = state;
  const button = (name, label, onclick, cls = "") => h("button", { class: `btn brief-${name} ${cls}`, type: "button", onclick },
    icon({ pause: "pause", resume: "play", again: "refresh", stop: "stop" }[name], 13), label);
  const had = ui.ctl.contains(document.activeElement);
  fill(ui.ctl,
    state === "playing" ? button("pause", "Pause", briefPause, "primary") : null,
    state === "paused" ? button("resume", "Resume", briefResume, "primary") : null,
    ["writing", "preparing", "playing", "paused"].includes(state) ? button("stop", "Stop", briefStop) : null,
    ["stopped", "done", "failed"].includes(state) ? button("again", "Play again", briefPlay, "primary") : null,
    closeButton(() => briefClose(true), true));
  if (had) ui.ctl.querySelector("button").focus();
  if (!["playing", "paused"].includes(state)) briefLight(-1);
}
function briefNote(text, bad = false) {
  brief.ui.note.hidden = !text;
  brief.ui.note.textContent = text || "";
  brief.ui.note.classList.toggle("error", bad);
}
// A wait with its seconds and a bar toward the usual time (past it the bar sweeps: still working).
function briefWait(words, opts = {}) {
  const box = brief.ui.wait;
  box.hidden = !words;
  if (!words) return fill(box, null);
  const done = h("i"), bar = h("div", { class: "brief-bar", "aria-hidden": "true" }, done);
  const expected = (opts.usual && usualSeconds(opts.usual)) || opts.expected || 0;
  const note = busyNote(words, { ...opts, expected: expected || null, onTick: s => {
    bar.classList.toggle("over", !!expected && s >= expected);
    done.style.width = expected ? `${Math.min(95, s / expected * 100)}%` : "";
  } });
  fill(box, h("span", { class: "busy-spin", "aria-hidden": "true" }), note, expected ? bar : null);
  return note.stop;
}
function briefLight(at) {
  [...brief.ui.lines.children].forEach((li, i) => {
    li.classList.toggle("on", i === at);
    if (i === at) li.setAttribute("aria-current", "true"); else li.removeAttribute("aria-current");
  });
}
function briefHalt() {
  brief.run++;
  brief.abort?.abort();
  brief.abort = null;
  brief.player?.stop();
  brief.player = null;
}
function briefStop() {
  briefHalt();
  briefWait("");
  briefState(brief.data ? "stopped" : "failed");
}
function briefClose(refocus = false) {
  if (!brief.ui || brief.ui.box.hidden) return;
  briefHalt();
  briefWait("");
  briefState("off");
  brief.ui.box.hidden = true;
  if (refocus) document.querySelector("button.brief-play")?.focus();
}
async function briefPlay() {
  briefBox();
  if (brief.state === "paused") return briefResume();
  if (["writing", "preparing", "playing"].includes(brief.state)) return;
  briefHalt();
  pipHush();
  const run = brief.run, ui = brief.ui, abort = brief.abort = new AbortController();
  ui.box.hidden = false;
  brief.data = null;
  fill(ui.lines, null);
  fill(ui.voice, null);
  briefNote("");
  briefState("writing");
  briefWait("Writing your brief…");
  let data;
  try { data = await api("/api/brief", undefined, undefined, abort.signal, 60); }
  catch (e) {
    if (run !== brief.run) return;
    briefWait("");
    briefState("failed");
    return briefNote(`Couldn't write the brief: ${e.message}`, true);
  }
  if (run !== brief.run) return;
  brief.data = data;
  fill(ui.lines, data.sentences.map(s => h("li", { "data-part": s.part }, icon(BRIEF_ICONS[s.part] || "sparkle", 15), h("span", {}, s.text))));
  let player = null, why = "";
  if (data.voice === "kokoro") {
    briefState("preparing");
    const stop = briefWait("Making the voice on this computer…", { usual: "brief-voice", expected: BRIEF_USUAL_S });
    try {
      const audio = await api("/api/brief/audio", { id: data.id }, undefined, abort.signal, 200);
      if (run !== brief.run) return;
      stop(true);
      player = clipPlayer(audio.clips);
      fill(ui.voice, icon("lock", 12), data.voice_name);
    } catch (e) {
      if (run !== brief.run) return;
      stop();
      why = `${e.message.replace(/\.$/, "")}. `;
    }
  }
  if (!player) {
    const voice = await whenLocalVoice();
    if (run !== brief.run) return;
    if (!voice) {
      briefWait("");
      briefState("silent");
      return briefNote(why + BRIEF_NO_VOICE, !!why);
    }
    player = browserPlayer(voice);
    fill(ui.voice, icon("lock", 12), `${voice.name}, a voice on this computer`);
    briefNote(why && `${why}Reading it with your browser's own voice instead.`, true);
  }
  briefWait("");
  brief.player = player;
  briefSay(0);
}
function briefSay(at) {
  const run = brief.run;
  if (at >= brief.data.sentences.length) { brief.player = null; return briefState("done"); }
  brief.at = at;
  briefState("playing");
  briefLight(at);
  brief.player.say(at, () => { if (run === brief.run) briefSay(at + 1); }, why => {
    if (run !== brief.run) return;
    briefState("paused");
    briefLight(at);
    briefNote(`${why} Press Resume to try again.`, true);
  });
}
function briefPause() {
  if (brief.state !== "playing") return;
  brief.player.pause();
  briefState("paused");
}
function briefResume() {
  if (brief.state !== "paused") return;
  pipHush();
  briefNote("");
  briefState("playing");
  brief.player.resume();
}
// Kokoro's clips, one after the other, in one audio element.
function clipPlayer(clips) {
  const audio = new Audio();
  let failed = () => {};
  const go = () => audio.play()?.catch?.(e => { if (e.name !== "AbortError") failed("The browser held the sound back."); });
  const quiet = () => { audio.onended = audio.onerror = null; audio.pause(); };
  return {
    say(i, done, fail) {
      failed = fail;
      audio.onended = done;
      audio.onerror = () => failed("The sound couldn't be played.");
      audio.src = `data:audio/wav;base64,${clips[i]}`;
      go();
    },
    pause: () => audio.pause(),
    resume: go,
    stop: quiet,
  };
}
// The browser's voice, one utterance a sentence. A pause drops the sentence and Resume says it again from its start
// (a browser's own pause doesn't always come back).
function browserPlayer(voice) {
  const synth = window.speechSynthesis;
  let current = null, now = null;
  const drop = () => { current = null; synth.cancel(); };
  const go = () => {
    const u = current = localUtterance(brief.data.sentences[now.at].text, voice);
    u.onend = () => { if (current === u) { current = null; now.done(); } };
    u.onerror = () => { if (current === u) { current = null; now.fail("The browser's voice stopped."); } };
    synth.speak(u);
  };
  synth.cancel();
  return { say(at, done, fail) { now = { at, done, fail }; go(); }, pause: drop, resume: go, stop: drop };
}
addEventListener("pagehide", () => briefClose());  // a browser voice would go on talking over the next page

// A header's bubble is rolled up at rest: not seen, not clickable and not read as text of the page (its words are the Pip
// button's description). It rolls out of Pip while the pointer, or the keyboard's focus, is on Pip or on the bubble, and
// back PIP_LINGER_MS after they leave. News (pipNews) brings it out by itself for PIP_STAY_MS. Esc rolls it up.
const PIP_LINGER_MS = 350;
let pipLineIds = 0;
function pipBubble(spot, say) {
  const parts = [spot, say];
  let leaving = 0, telling = 0;  // timers: about to roll up; out by itself with news
  // The keyboard brought the focus here. (Noted as it arrives: asked later, a mouse's focus counts too once a key such
  // as Esc is pressed.)
  let keyed = false;
  const held = () => !!telling || keyed || parts.some(p => p.matches(":hover"));
  const open = () => { clearTimeout(leaving); say.dataset.open = ""; };
  const leave = () => {
    clearTimeout(leaving);
    leaving = setTimeout(() => { if (!held()) delete say.dataset.open; }, PIP_LINGER_MS);
  };
  const told = () => { clearTimeout(telling); telling = 0; };
  for (const p of parts) {
    p.addEventListener("pointerenter", open);
    p.addEventListener("pointerleave", leave);
    p.addEventListener("focusin", e => { keyed = e.target.matches(":focus-visible"); if (keyed) open(); });
    p.addEventListener("focusout", () => { keyed = false; leave(); });
  }
  say.pipShut = () => { told(); keyed = false; clearTimeout(leaving); delete say.dataset.open; };
  return {
    news() { told(); open(); telling = setTimeout(() => { telling = 0; leave(); }, PIP_STAY_MS); },
    routine() { if (telling) { told(); leave(); } },  // the news is out of date: it doesn't stay out for the next line
  };
}
addEventListener("keydown", e => {
  if (e.key === "Escape") for (const say of document.querySelectorAll(".pip-head .pip-say[data-open]")) say.pipShut();
});
// A line that answers something just done, so the bubble comes out by itself for it: a celebration, jobs a check just
// found, a save that didn't go through. `now` is what pipLine was given.
const pipNews = (said, now) => said.state === "done" || (said.state === "new" && !!now.arrived)
  || (said.state === "error" && !!now.error);

