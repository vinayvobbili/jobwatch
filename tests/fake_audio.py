"""Stand-ins for the browser's sound, as page init scripts: a Web Audio context that only writes down what is set up on
it (window.__audio), speechSynthesis with made-up voices (window.__said, __cancels) and an <audio> element that never
sounds (window.__players). Headless Chromium has no ears: the tests read these instead."""

import json

CONTEXT = """(() => {
  const log = window.__audio = { contexts: 0, resumed: 0, tones: [], gains: [], filters: [] };
  class Param {
    constructor(value) { this.value = value; this.events = []; }
    setValueAtTime(v, t) { this.events.push(["set", v, t]); }
    linearRampToValueAtTime(v, t) { this.events.push(["line", v, t]); }
    exponentialRampToValueAtTime(v, t) { this.events.push(["curve", v, t]); }
    setTargetAtTime(v, t) { this.events.push(["target", v, t]); }
  }
  class Node { constructor() { this.to = []; } connect(other) { this.to.push(other); } }
  class Context {
    constructor() { log.contexts++; this.currentTime = 10; this.state = "suspended"; this.destination = new Node(); }
    resume() { log.resumed++; this.state = "running"; return Promise.resolve(); }
    createOscillator() {
      const n = Object.assign(new Node(), { type: "sine", frequency: new Param(440), starts: [], stops: [] });
      n.start = t => n.starts.push(t); n.stop = t => n.stops.push(t);
      log.tones.push(n); return n;
    }
    createGain() { const n = Object.assign(new Node(), { gain: new Param(1) }); log.gains.push(n); return n; }
    createBiquadFilter() {
      const n = Object.assign(new Node(), { frequency: new Param(350) });
      log.filters.push(n); return n;
    }
  }
  window.AudioContext = window.webkitAudioContext = Context;
})()"""

PLAYER = """(() => {
  const players = window.__players = [];
  window.Audio = class {
    constructor() { this.plays = 0; this.pauses = 0; this.sources = []; players.push(this); }
    set src(v) { this.sources.push(v); }
    get src() { return this.sources.at(-1) || ""; }
    play() {
      this.plays++;
      const no = Object.assign(new Error("no"), { name: "NotAllowedError" });
      return window.__refuse ? Promise.reject(no) : Promise.resolve();
    }
    pause() { this.pauses++; }
  };
})()"""


def voice(name: str, lang: str = "en-US", local: bool = True, default: bool = False) -> dict:
    return {"name": name, "lang": lang, "localService": local, "default": default}


# a cloud voice as the browser's default (what Chrome offers first), and two that run on this computer
CLOUD = (voice("Google US English", local=False, default=True), voice("Initech Ava Online (Natural)", local=False))
LOCAL = (voice("Zarvox"), voice("Daniel", "en-GB"), voice("Samantha"), voice("Amelie", "fr-FR"))


SPEECH = """(() => {
  const voices = VOICES;
  window.__said = []; window.__cancels = 0; window.__now = null;
  window.SpeechSynthesisUtterance = class {
    constructor(text) { this.text = text; this.voice = null; this.lang = ""; }
  };
  const synth = { getVoices: () => voices, addEventListener() {}, removeEventListener() {},
    speak: u => { window.__said.push(u); window.__now = u; },
    cancel: () => { window.__cancels++; window.__now = null; } };
  Object.defineProperty(window, "speechSynthesis", { value: synth, configurable: true });
})()"""


def speech(voices) -> str:
    return SPEECH.replace("VOICES", json.dumps(list(voices)))
