"use strict";
async function openVoice(key, m, among = null) {
  const dialog = document.getElementById("dialog");
  dialog.classList.remove("with-chat");
  const transcript = [];   // {question, answer, seconds}: a skipped question has no answer
  const synth = window.speechSynthesis;
  const canRecord = !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder);
  let current = null, rec = null, pending = null, working = true, voiceOn = remembered("mock.voice", "on") === "on", total = 0, over = false;
  const log = h("div", { class: "vm-log", "aria-live": "polite" });
  const mic = h("button", { class: "mic", type: "button", "aria-label": "Start answering", title: "Start and stop answering (space)" }, icon("mic", 28));
  const time = h("div", { class: "vm-time" }, "0:00");
  const levels = Array.from({ length: 28 }, () => h("i"));
  const hint = h("div", { class: "vm-hint" });
  const count = h("div", { class: "small muted" });
  const replay = h("button", { class: "btn", type: "button" }, "Hear it again");
  const typed = h("button", { class: "btn", type: "button" }, "Type instead");
  const skip = h("button", { class: "btn", type: "button" }, "Skip");
  const speaker = h("button", { class: "btn", type: "button" });
  const finish = h("button", { class: "btn primary", type: "button" }, "Finish");
  const alive = () => log.isConnected;
  const bubble = (cls, ...kids) => { const b = h("div", { class: "vb " + cls }, ...kids); log.append(b); log.scrollTop = log.scrollHeight; return b; };
  const note = (text, cls = "") => bubble("sys " + cls, text);
  // read aloud only by a voice that runs on this computer (whenLocalVoice): the default one may send the words away
  let saying = 0, toldNoVoice = false;
  const hush = () => { saying++; if (synth) synth.cancel(); };
  async function say(text) {
    if (!voiceOn || !synth || !text) return;
    hush();
    const mine = saying, voice = await whenLocalVoice();
    if (mine !== saying || !alive()) return;
    if (voice) return synth.speak(localUtterance(text, voice));
    if (!toldNoVoice) { toldNoVoice = true; note("No voice runs on this computer in this browser (only online ones, which would send the questions away, or none), so they aren't read aloud."); }
  }
  function paint() {
    const on = !!rec;
    mic.classList.toggle("rec", on);
    mic.disabled = !on && (!current || working);
    mic.setAttribute("aria-label", on ? "Stop answering" : "Start answering");
    for (const b of [replay, typed, skip]) b.disabled = !current || working || on;
    finish.disabled = on;
    fill(speaker, icon(voiceOn ? "volume" : "mute", 14), voiceOn ? " Voice on" : " Voice off");
    hint.textContent = on ? "Recording. Press the mic again (or space) to stop." : working ? "Working…"
      : current ? "Press the mic (or space) and answer out loud. Aim for 1:00 to 1:30." : over ? "That was the last question. Press Finish." : "";
    count.textContent = total ? `Question ${Math.min(transcript.length + (current ? 1 : 0), total)} of ${total}` : "";
  }
  async function next() {
    working = true; current = null; paint();
    try {
      const r = await api("/api/mock/next", { key, asked: transcript, among });
      total = r.total;
      if (!r.question) { over = true; working = false; note("That was the last question."); return paint(); }
      current = r.question; working = false;
      bubble("them", h("span", { class: "who" }, "Interviewer"), current.question);
      say(current.question);
    } catch (e) { working = false; note(e.message, "err"); }
    paint();
  }
  function answerBubble(text, seconds, why) {
    if (pending) pending.remove();
    const box = h("textarea", { "aria-label": "Your answer: edit it if speech-to-text misheard", placeholder: "Type your answer" });
    box.value = text;
    const send = h("button", { class: "btn", type: "button" }, "Send answer");
    const again = h("button", { class: "btn", type: "button" }, canRecord ? "Record again" : "Clear");
    const words = text.trim() ? text.trim().split(/\s+/).length : 0;
    const meta = h("div", { class: "meta" }, why || `${mmss(seconds)} · ${words} words · edit anything speech-to-text misheard`);
    const b = pending = bubble("me", h("span", { class: "who" }, "You"), box, meta, h("div", { class: "row", style: "margin-top:8px" }, send, again));
    again.onclick = () => { b.remove(); pending = null; if (!canRecord) typeAnswer(""); };
    send.onclick = () => {
      const answer = box.value.trim();
      if (!answer) return toast("Say or type an answer first");
      transcript.push({ question: current.question, answer, seconds });
      b.replaceChildren(h("span", { class: "who" }, "You"), h("div", { style: "white-space:pre-wrap" }, answer), h("div", { class: "meta" }, seconds ? mmss(seconds) : "typed"));
      pending = null;
      next();
    };
    box.focus();
  }
  const typeAnswer = why => { if (current) answerBubble("", 0, why || "Typed, so it isn't timed."); };
  async function startRec() {
    if (!current || working || rec) return;
    if (!canRecord) return typeAnswer("This browser can't record. Type your answer.");
    hush();
    if (pending) { pending.remove(); pending = null; }
    let stream;
    working = true; paint();  // the browser may be asking for the microphone
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
    catch { working = false; paint(); return typeAnswer("The microphone isn't available (allow it for this page), so type your answer."); }
    working = false;
    const chunks = [], mr = new MediaRecorder(stream), started = performance.now();
    let ctx = null, analyser = null, buf = null;
    rec = { stop: () => { if (mr.state !== "inactive") mr.stop(); }, discard: false };
    try {
      ctx = new (window.AudioContext || window.webkitAudioContext)();
      analyser = ctx.createAnalyser(); analyser.fftSize = 512; buf = new Uint8Array(analyser.fftSize);
      ctx.createMediaStreamSource(stream).connect(analyser);
    } catch { analyser = null; }  // no level meter: the recording still works
    const history = levels.map(() => 0);
    const tick = setInterval(() => {
      if (!alive()) { rec && (rec.discard = true); return rec && rec.stop(); }
      const s = (performance.now() - started) / 1000;
      time.textContent = mmss(s); time.classList.toggle("over", s > 90);
      if (analyser) {
        analyser.getByteTimeDomainData(buf);
        let sum = 0; for (const v of buf) sum += ((v - 128) / 128) ** 2;
        history.push(Math.min(1, Math.sqrt(sum / buf.length) * 4)); history.shift();
        levels.forEach((el, i) => { el.style.height = (3 + history[i] * 30) + "px"; el.style.opacity = .45 + history[i] * .55; });
      }
    }, 70);
    mr.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
    mr.onstop = () => {
      clearInterval(tick);
      stream.getTracks().forEach(t => t.stop());
      if (ctx) ctx.close().catch(() => {});
      const discard = rec && rec.discard, seconds = (performance.now() - started) / 1000;
      rec = null;
      levels.forEach(el => { el.style.height = ""; el.style.opacity = ""; });
      time.classList.remove("over");
      if (!discard && alive()) sendAudio(new Blob(chunks, { type: mr.mimeType || "audio/webm" }), seconds);
      else if (alive()) paint();
    };
    mr.start();
    paint();
  }
  async function sendAudio(blob, spoken) {
    working = true; paint();
    const wait = note(busyNote("Transcribing on this computer…"));
    try {
      const r = await api("/api/mock/transcribe?name=answer.webm", undefined, blob);
      wait.remove(); working = false;
      if (!alive()) return;
      if (!r.text) typeAnswer("Nothing was picked up. Try again, or type your answer.");
      else answerBubble(r.text, r.duration > 0 ? r.duration : spoken);
    } catch (e) {
      wait.remove(); working = false;
      if (alive()) { note(e.message, "err"); typeAnswer("Typed, so it isn't timed."); }
    }
    paint();
  }
  const toggleMic = () => rec ? rec.stop() : startRec();
  mic.onclick = toggleMic;
  const onKey = e => {
    if (!alive()) return document.removeEventListener("keydown", onKey);
    if (e.code !== "Space" || e.repeat || e.ctrlKey || e.metaKey || e.altKey || /^(TEXTAREA|INPUT|BUTTON|SELECT|A)$/.test(e.target.tagName)) return;
    e.preventDefault();
    toggleMic();
  };
  document.addEventListener("keydown", onKey);
  replay.onclick = () => current && say(current.question);
  typed.onclick = () => typeAnswer("");
  skip.onclick = () => {
    if (!current) return;
    hush();
    if (pending) { pending.remove(); pending = null; }
    transcript.push({ question: current.question, answer: "", seconds: 0 });
    next();
  };
  speaker.onclick = () => { voiceOn = !voiceOn; remember("mock.voice", voiceOn ? "on" : "off"); if (!voiceOn) hush(); paint(); };
  const leave = () => { if (rec) { rec.discard = true; rec.stop(); } hush(); };
  finish.onclick = () => {
    const answers = transcript.filter(a => a.answer);
    if (!answers.length) return toast("Answer at least one question first");
    leave();
    voiceReport(key, m, answers);
  };
  const back = h("button", { class: "btn ghost", onclick: () => { leave(); openPrep(key); } }, "← Prep sheet");
  const typedMode = h("button", { class: "btn", onclick: () => { leave(); openMock(key); }, title: "Answer by typing, with feedback on each answer" }, "Typed mode");
  fill(dialog, h("div", { class: "prep vm" },
    h("div", { class: "row no-print" }, back, h("span", { style: "flex:1" }), typedMode, speaker, finish),
    h("h2", {}, "Voice interview"),
    h("div", { class: "small muted" }, (m.sheet ? `Questions from your prep sheet ${m.sheet} · ` : "") +
      (m.where.local ? "private, runs on this computer"
        : isOrder(m.where) ? `speech runs on this computer; the report is written by the first of your llm.order that can: ${m.where.label}`
        : `speech runs on this computer; the report goes to ${m.where.label} (cloud)`)),
    log,
    h("div", { class: "vm-dock" }, mic, time, h("div", { class: "vm-meter", "aria-hidden": "true" }, levels), hint),
    h("div", { class: "row", style: "margin-top:10px" }, replay, typed, skip, h("span", { style: "flex:1" }), count)));
  note("I'll ask each question out loud. Answer out loud too: press the mic (or space) to start and again to stop. " +
    "You can correct the text before sending it, or type instead.");
  paint();
  next();
}
// The voice interview's report. Delivery (length, pace, filler words) is counted in code and shown at once; what you
// said, against the posting and your reference answers, is the chat model's, vetted for invented numbers, and arrives
// after. Saving it with the job is a choice.
async function voiceReport(key, m, answers) {
  const dialog = document.getElementById("dialog");
  let d = null, content = null, wrote = null, why = "", failed = "", saved = false;
  const out = h("div", {});
  const top = (...more) => h("div", { class: "row no-print" }, h("button", { class: "btn ghost", onclick: () => openPrep(key) }, "← Prep sheet"),
    h("span", { style: "flex:1" }), ...more, closeButton(closeDetails));
  const list = items => h("ul", {}, items.map(t => h("li", {}, t)));
  function row(r, i) {
    const scale = Math.max(120, Math.ceil(r.seconds / 30) * 30), c = content && content.answers[i] || {};
    return h("div", { class: "vr-card", style: `animation-delay:${i * 50}ms` },
      h("div", { class: "q" }, `${i + 1}. ${r.question}`),
      r.length === "untimed" ? null : h("div", { class: "vr-track", title: `Aim for ${d.target[0]} to ${d.target[1]} seconds` },
        h("div", { class: "vr-zone", style: `left:${d.target[0] / scale * 100}%;width:${(d.target[1] - d.target[0]) / scale * 100}%` }),
        h("div", { class: "vr-dot", style: `left:${Math.min(100, r.seconds / scale * 100)}%` })),
      h("div", { class: "vr-chips" },
        r.length === "untimed" ? h("span", { class: "chip" }, "typed, not timed")
          : h("span", { class: "chip " + (r.length === "ok" ? "vr-ok" : "vr-flag") }, `${mmss(r.seconds)} · ${r.length === "ok" ? "on target" : r.length === "short" ? "too short" : "too long"}`),
        r.wpm ? h("span", { class: "chip" }, `${r.wpm} words a minute`) : null,
        h("span", { class: "chip" }, `${r.words} words`),
        h("span", { class: "chip " + (r.filler_count ? "vr-flag" : "vr-ok") },
          r.filler_count ? "fillers: " + Object.entries(r.fillers).map(([w, n]) => `${w} ×${n}`).join(", ") : "no filler words")),
      c.strong ? h("div", { class: "vr-line" }, h("b", {}, "Strong: "), c.strong) : null,
      c.missing ? h("div", { class: "vr-line" }, h("b", {}, "Missing: "), c.missing) : null);
  }
  function draw() {
    if (!d) return fill(out, loadingNote("Counting how you spoke…", { key: "vr-count" }));
    const waiting = !content && !failed;
    const again = d.practise.map(i => d.answers[i]);
    const save = h("button", { class: "btn primary", disabled: !content || saved }, saved ? "Saved" : "Save transcripts and report to this job");
    save.onclick = async () => {
      try {
        await api("/api/mock/report/save", { key, answers, report: { delivery: d, content, note: why } });
        saved = true; toast("Saved with the job"); draw();
      } catch (e) { toast(e.message); }
    };
    fill(out,
      h("div", { class: "vr-tiles" },
        h("div", { class: "vr-tile" }, h("b", {}, d.answers.length), h("small", {}, "answers given")),
        h("div", { class: "vr-tile t2" }, h("b", {}, mmss(d.seconds)), h("small", {}, "speaking time")),
        h("div", { class: "vr-tile t3" }, h("b", {}, d.wpm || "–"), h("small", {}, "words a minute (about 110 to 180 sounds natural)")),
        h("div", { class: "vr-tile t4" }, h("b", {}, d.filler_count), h("small", {}, "filler words"))),
      content ? [
        h("div", { class: "vr-glow" }, h("h3", { style: "margin-top:0" }, "What landed"), list(content.landed.length ? content.landed : ["–"])),
        h("h3", {}, "Gaps"), list(content.gaps.length ? content.gaps : ["–"]),
        h("h3", {}, "Top opportunities to improve"),
        h("ol", { class: "vr-ops" }, content.opportunities.map((t, i) => h("li", { style: `animation-delay:${i * 60}ms` }, t))),
        why ? h("div", { class: "small muted" }, why) : null, answeredBy(wrote, true)]
        : h("div", { class: "vr-glow" }, waiting ? [h("span", { class: "vb" }, h("span", { class: "dots" }, h("span"), h("span"), h("span"))), " ", busyNote(`Reading your answers (${m.where.label}: ${m.where.model})…`, { key: "vr-feedback" })]
          : `The written feedback isn't available: ${failed}. The delivery numbers below are still yours.`),
      h("h3", {}, "How you delivered each answer"), d.answers.map(row),
      h("h3", {}, "What to rehearse next"),
      again.length ? [h("ul", {}, again.map(r => h("li", {}, h("b", {}, r.question), r.flag ? ` · ${r.flag}` : ""))),
        h("button", { class: "btn primary", onclick: () => openVoice(key, m, again.map(r => r.question)) }, icon("mic", 14), " Practice these again")]
        : h("p", { class: "muted" }, "Nothing stands out in how you delivered these. Read the opportunities above."),
      h("div", { class: "row", style: "margin-top:16px" }, save, h("span", { class: "small muted" }, "Only the text is kept, never the audio.")));
  }
  fill(dialog, h("div", { class: "prep vm" }, top(), h("h2", {}, "Voice interview report"), out));
  draw();
  try {
    const r = await fetch("/api/mock/report", { method: "POST", body: JSON.stringify({ key, answers }),
      headers: { "X-Jobwatch-Token": TOKEN, "Content-Type": "application/json" } });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || `HTTP ${r.status}`);
    const reader = r.body.getReader(), dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const { value, done: end } = await reader.read();
      if (end) break;
      buf += dec.decode(value, { stream: true });
      let nl;
      while ((nl = buf.indexOf("\n")) >= 0) {
        const msg = JSON.parse(buf.slice(0, nl));
        buf = buf.slice(nl + 1);
        if (msg.info && msg.info.delivery) { d = msg.info.delivery; draw(); }
        if (msg.stats && msg.stats.report) { content = msg.stats.report; why = msg.stats.note || ""; wrote = msg.stats; }
        if (msg.error) failed = msg.error;
      }
    }
  } catch (e) { failed = e.message; }
  if (!d) return fill(out, h("div", { class: "msg bot err" }, failed || "No report."));
  if (!content && !failed) failed = "the model sent nothing";
  draw();
}
// A reply as the model writes it, without the ```story block it proposes (that becomes the card to check and save).
function storyShown(text) {
  return text.replace(/```story[ \t]*\n[\s\S]*?(\n[ \t]*```|$)/gi, "").trim();
}
// The story card's fields back into a story: skills split on commas, the details to avoid one per line.
function storyFromForm(f) {
  const lines = (t, by) => t.split(by).map(s => s.trim()).filter(Boolean);
  return { id: f.id.trim(), title: f.title.trim(), did: f.did.trim(), hard: f.hard.trim(), result: f.result.trim(),
    skills: lines(f.skills, ","), avoid: lines(f.avoid, "\n") };
}
// Find a story for one job: pick a gap from its prep sheet (or name your own), answer the chat model's questions
// one at a time, then check the story it writes up (every field editable) and save it to your story file. Nothing
// is saved until you press Save.
async function openStoryFind(key, gap = null) {
  const dialog = document.getElementById("dialog");
  dialog.classList.remove("with-chat");
  let s;
  try { s = await dialogLoad(dialog, "Getting the story questions ready", () => api("/api/storyfind?key=" + encodeURIComponent(key)), { kind: "storyfind" }); }
  catch (e) { return showError(dialog, e); }
  const top = (...more) => h("div", { class: "row no-print" }, h("button", { class: "btn ghost", onclick: () => openPrep(key) }, "← Prep sheet"),
    h("span", { style: "flex:1" }), ...more, closeButton(closeDetails));
  const where = s.where.local ? "private, runs on this computer"
    : isOrder(s.where) ? `what you type goes to the first of your llm.order that can answer (${s.where.label}), ${ORDER_KEPT}`
    : `${s.where.label} (cloud): what you type goes to Anthropic`;
  if (!gap) {
    const own = h("input", { type: "text", placeholder: "Or in your own words: e.g. running a migration", "aria-label": "What the story should show" });
    const start = () => own.value.trim() ? openStoryFind(key, own.value.trim()) : toast("Type what the story should show");
    own.onkeydown = e => { if (e.key === "Enter") start(); };
    return fill(dialog, h("div", { class: "prep" }, top(),
      h("h2", {}, "Find a story"),
      h("div", { class: "small muted" }, `${s.company}: ${s.title} · ${where}`),
      h("p", {}, "Pick something this job asks for. You'll get a few questions, one at a time, and a story written from your answers only, to check before it's saved."),
      s.gaps.length ? h("div", {}, ...s.gaps.map(g => h("div", { class: "ask" }, h("div", { class: "kind" }, g.why),
        h("a", { href: "#", onclick: e => { e.preventDefault(); openStoryFind(key, g.ask); } }, g.ask))))
        : h("p", { class: "muted" }, s.nothing),
      h("div", { class: "row", style: "margin-top:10px" }, own, h("button", { class: "btn primary", onclick: start }, "Start"))));
  }
  const messages = [], log = h("div", { class: "story-log" }), out = h("div", {});
  const box = h("textarea", { class: "mock-a", placeholder: "Your answer: only what you actually remember", "aria-label": "Your answer" });
  const send = h("button", { class: "btn primary" }, "Send");
  const writeUp = h("button", { class: "btn", title: "Ask for the story now, from what you've said so far" }, "Write it up");
  let busy = null;
  const show = () => fill(log, ...messages.map(m => m.role === "user" ? h("div", { class: "msg user", style: "white-space:pre-wrap" }, m.content)
    : h("div", { class: "msg bot" }, md(storyShown(m.content)))));
  function card(story) {
    const field = (name, label, value, rows = 3) => h("label", { class: "small", style: "display:block;margin-top:8px" }, h("b", {}, label),
      rows ? h("textarea", { name, rows, style: "width:100%;box-sizing:border-box" }, value) : h("input", { name, type: "text", value, style: "width:100%;box-sizing:border-box" }));
    const form = h("form", { class: "ask", style: "margin-top:12px" }, h("div", { class: "kind" }, "Check every line: it's what you'll say on a call"),
      field("title", "Title", story.title, 0), field("did", "What you did", story.did), field("hard", "The hard part", story.hard),
      field("result", "How it ended", story.result), field("skills", "Skills (commas)", (story.skills || []).join(", "), 0),
      field("avoid", "Don't say: details you're not sure of, one per line", (story.avoid || []).join("\n"), 2),
      field("id", "Short name", story.id, 0));
    const save = h("button", { class: "btn primary", type: "submit" }, "Save to my stories");
    form.append(h("div", { class: "row", style: "margin-top:8px" }, save, h("span", { class: "small muted" }, "Saved to " + s.file)));
    form.onsubmit = async e => {
      e.preventDefault();
      const f = Object.fromEntries(new FormData(form));
      try {
        const r = await api("/api/stories/add", { story: storyFromForm(f) });
        save.disabled = true; save.textContent = "Saved";
        toast(`📖 Saved “${r.story.title}”: drafted answers can use it now`, null, "win");
        confetti(save, { count: 60, power: .8 });
      } catch (err) { toast(err.message); }
    };
    return form;
  }
  async function turn(text) {
    if (text) messages.push({ role: "user", content: text });
    show();
    busy = new AbortController();
    send.disabled = writeUp.disabled = box.disabled = true;
    const bot = { role: "assistant", content: "" };
    const live = h("div", { class: "msg bot" }, h("span", { class: "muted" }, busyNote(`Thinking… (${s.where.label}: ${s.where.model})`)));
    log.append(live);
    let stats = {}, failed = null;
    try {
      const r = await fetch("/api/storyfind", { method: "POST", signal: busy.signal,
        body: JSON.stringify({ key, gap, messages }), headers: { "X-Jobwatch-Token": TOKEN, "Content-Type": "application/json" } });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || `HTTP ${r.status}`);
      const reader = r.body.getReader(), dec = new TextDecoder();
      let buf = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        let nl;
        while ((nl = buf.indexOf("\n")) >= 0) {
          const msg = JSON.parse(buf.slice(0, nl));
          buf = buf.slice(nl + 1);
          if (msg.status && !bot.content) fill(live, h("span", { class: "muted" }, msg.status + "…"));
          if (msg.text) { bot.content += msg.text; fill(live, md(storyShown(bot.content))); }
          if (msg.stats) stats = msg.stats;
          if (msg.error) failed = msg.error;
        }
      }
    } catch (e) { failed = e.name === "AbortError" ? "stopped" : e.message; }
    busy = null;
    send.disabled = writeUp.disabled = box.disabled = false;
    if (!bot.content) {
      if (text) { messages.pop(); box.value = text; }
      return fill(out, h("div", { class: "msg bot err" }, failed || "No reply. Try again."));
    }
    messages.push(bot);
    show();
    fill(out, answeredBy(stats, true), failed ? h("p", { class: "stopped" }, `Cut off: ${failed}`) : null,
      stats.note ? h("div", { class: "small muted", style: "margin-top:6px" }, stats.note) : null,
      stats.story ? card(stats.story) : null);
    box.focus();
  }
  send.onclick = () => { const t = box.value.trim(); if (!t) return toast("Type an answer first"); box.value = ""; turn(t); };
  box.onkeydown = e => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) send.click(); };
  writeUp.onclick = () => turn("Please write up the story now, from what I've told you so far.");
  fill(dialog, h("div", { class: "prep" }, top(h("button", { class: "btn", onclick: () => openStoryFind(key) }, "Pick another")),
    h("h2", {}, "Find a story"),
    h("div", { class: "small muted" }, `${s.company}: ${s.title} · ${where} · your story file has ${s.stories}`),
    h("div", { class: "kind", style: "margin-top:10px" }, "For: " + gap),
    h("div", { class: "small muted" }, "Say only what you remember. Typical details it offers are common patterns, not your case: confirm one only if it's true."),
    log, out, box, h("div", { class: "row", style: "margin-top:8px" }, send, writeUp)));
  turn("");
}
// Skills this posting asks for that the resume doesn't show; solid = a must-have a fit score found missing.
function gapChips(skills) {
  if (!skills || !skills.length) return null;
  return h("div", {},
    h("div", { class: "small muted", style: "margin-top:10px" }, "Asks for, not on your resume",
      " · ", h("a", { href: "#coaching/skills", onclick: e => { e.preventDefault(); closeDetails(); coachGo("skills"); } },
        "where to learn them")),
    h("div", { class: "chips" }, ...skills.map(s => h("span", {
      class: "chip gap" + (s.must_have ? " must" : ""),
      title: s.must_have ? "A must-have the fit score found missing" + (s.years ? " (asks for years of it)" : "")
        : "Mentioned in the posting",
    }, s.name))));
}
let sentChanged = false;  // the Applications cards show counts from the package
let detailsDirty = false;  // a stage changed in the job details: the page behind redraws on close
function closeDetails() {
  const overlay = document.getElementById("overlay");
  overlay.style.display = "none";
  delete overlay.dataset.job;
  if ((sentChanged && tab === "applied") || detailsDirty) render();
  sentChanged = false; detailsDirty = false;
  sheetFocusBack();
  detailSiblings.end();
}
document.getElementById("overlay").addEventListener("click", e => { if (e.target.id === "overlay") closeDetails(); });
