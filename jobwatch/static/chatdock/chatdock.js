/* chatdock: one chat window for several local apps (jobwatch's "Ask Pip", taxtrace's "Ask Tuck", ...).
 *
 * The window, its header with the mascot's face, the messages, the bubble a reply waits in, the stats line under a
 * reply, moving, resizing and expanding it (place and size kept in the browser), the suggested questions, a safe
 * subset of Markdown with links that can't be planted, and the keyboard. Each app keeps its own server, endpoint,
 * models and privacy rules: it hands chatdock adapters (see box() and dock() below) and chatdock sends nothing
 * itself beyond what the app's request() sends.
 *
 * A plain script with no dependencies: <script src=".../chatdock.js"> gives window.ChatDock; node's require() gives
 * the same object, whose pure parts the tests call. Pair it with chatdock.css. Its classes all start with cd-, and
 * it reads the app's theme through CSS custom properties (--grad, --accent, --panel-solid, ...; see chatdock.css).
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.ChatDock = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";
  const VERSION = "0.2.0";

  // ---------------------------------------------------------------- pure parts (tests/js/chatdock.test.mjs)

  const MIN_W = 340, MIN_H = 380, EDGE = 8;
  // A saved place {x, y, w, h} made to fit a window of vw by vh: no smaller than usable, no larger than the window,
  // and all of it in view.
  function fitPlace({ x, y, w, h }, vw, vh) {
    w = Math.min(Math.max(w, MIN_W), vw - 2 * EDGE);
    h = Math.min(Math.max(h, MIN_H), vh - 2 * EDGE);
    return { x: Math.max(EDGE, Math.min(x, vw - w - EDGE)), y: Math.max(EDGE, Math.min(y, vh - h - EDGE)), w, h };
  }
  // A place moved by (dx, dy), or resized by dragging its top left corner that far (the bottom right one stays put).
  function movedPlace(p, dx, dy, resize, vw, vh) {
    if (!resize) return fitPlace({ ...p, x: p.x + dx, y: p.y + dy }, vw, vh);
    const right = p.x + p.w, bottom = p.y + p.h;
    const w = Math.min(Math.max(p.w - dx, MIN_W), right - EDGE), h = Math.min(Math.max(p.h - dy, MIN_H), bottom - EDGE);
    return fitPlace({ x: right - w, y: bottom - h, w, h }, vw, vh);
  }
  // A place as kept in the browser, or null (the default corner) for anything else.
  function readPlace(text) {
    try {
      const p = JSON.parse(text);
      return p && ["x", "y", "w", "h"].every(k => Number.isFinite(p[k])) ? p : null;
    } catch { return null; }
  }

  // A reply's link is clickable only when the model can't have made its address up: one the app gave it, whole
  // (`known`, the reply's info.links), or the page's own. Any other shows as text with its address in full: words in
  // a document can talk a model into a link that carries private text off in its address, hidden behind its label.
  function linkOk(url, known, origin) {
    let here = false;
    try { here = /^https?:\/\//i.test(url) && new URL(url).origin === origin; } catch { /* not an address */ }
    return here || (Array.isArray(known) && known.includes(url));
  }
  // One line's inline parts: text, **strong**, `code` and [label](http...) links; an image's "!" stays as text.
  function inlineParts(text, known, origin) {
    return text.split(/(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\(https?:[^)\s]+\))/).filter(Boolean).map(part => {
      let m;
      if (/^\*\*[^*]+\*\*$/.test(part)) return { t: "strong", v: part.slice(2, -2) };
      if (/^`[^`]+`$/.test(part)) return { t: "code", v: part.slice(1, -1) };
      if ((m = part.match(/^\[([^\]]+)\]\((https?:[^)\s]+)\)$/))) {
        if (linkOk(m[2], known, origin)) return { t: "link", v: m[1], url: m[2] };
        return { t: "text", v: m[1] === m[2] ? m[2] : `${m[1]} (${m[2]})` };
      }
      return { t: "text", v: part };
    });
  }
  // Paragraphs, bullet and numbered lists, and headings (shown as a bold paragraph). Nothing else: no images, no HTML.
  function blocks(text) {
    const out = [];
    let list = null;
    for (const line of String(text).split("\n")) {
      let m;
      if ((m = line.match(/^\s*([-*•]|\d+[.)])\s+(.*)$/))) {
        const t = /\d/.test(m[1]) ? "ol" : "ul";
        if (!list || list.t !== t) out.push(list = { t, items: [] });
        list.items.push(m[2]);
      } else {
        list = null;
        if ((m = line.match(/^#{1,6}\s+(.*)$/))) out.push({ t: "h", text: m[1] });
        else if (line.trim()) out.push({ t: "p", text: line });
      }
    }
    return out;
  }

  // Who answered, as the stats line names it: "Sonnet 5.5 · Claude API", "Qwen3-8B · local", or "local model".
  // `provider` (a label the server or the app gave) wins over the backend's name in `providers`.
  const PROVIDERS = { claude: "Claude API", agy: "agy", local: "local" };
  function modelLabel(s, providers = PROVIDERS) {
    const id = s.model || "", claude = id.match(/^claude-([a-z]+)-(\d+(?:-\d{1,2})?)(?:-\d{8})?$/);
    const name = claude ? `${claude[1][0].toUpperCase()}${claude[1].slice(1)} ${claude[2].replace("-", ".")}`
      : id.split("/").pop();
    const provider = s.provider || providers[s.backend] || s.backend || "";
    return [name, name.startsWith(provider) ? "" : provider].filter(Boolean).join(" · ");
  }
  // The reply's stats as [text, what it means]: "Sonnet 5.5 · Claude API | 19.5s | TTFT 14.2s | 3,210→412 tokens | 28 TPS"
  function statsParts(s, providers = PROVIDERS) {
    const n = x => Number(x).toLocaleString("en-US"), waited = s.waited_seconds || 0;
    return [
      s.model ? [modelLabel(s, providers), `The model that answered: ${s.model}`] : null,
      s.seconds != null ? [`${s.seconds}s`, "The whole reply, from your question to its last word"] : null,
      waited ? [`waited ${waited}s`, "Waiting for other work to finish before the model could start"] : null,
      s.first_seconds ? [`TTFT ${Math.max(0, s.first_seconds - waited).toFixed(1)}s`,
        "Time to first token: how long until the first visible word, any thinking included"] : null,
      s.output_tokens ? [(s.input_tokens ? `${n(s.input_tokens)}→` : "") + `${n(s.output_tokens)} tokens`,
        "Tokens the model read → tokens it wrote, its hidden thinking included"] : null,
      s.tokens_per_sec ? [`${s.tokens_per_sec} TPS`,
        "Tokens per second: what the model wrote over the time it spent writing it, thinking included"] : null,
      s.peak_memory_gb ? [`${s.peak_memory_gb} GB peak`, "The most memory the model used on this computer"] : null,
    ].filter(Boolean);
  }
  const statsText = (s, providers) => s ? "⚡ " + statsParts(s, providers).map(p => p[0]).join(" | ") : "";

  // A streamed reply is one JSON object per line: the whole lines in `buf`, parsed, and what is left of it.
  function splitLines(buf) {
    const out = [];
    let nl;
    while ((nl = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, nl).trim();
      buf = buf.slice(nl + 1);
      if (line) out.push(JSON.parse(line));
    }
    return [out, buf];
  }
  // The waiting bubble's timer: "12s" and " of ~30s", then "41s" and " · still working" once past the estimate.
  function waitWords(s, expected) {
    return [`${s}s`, s >= expected ? " · still working" : ` of ~${expected}s`];
  }
  // The average of the last few runs' seconds kept as a JSON list, or null.
  function usual(text) {
    try {
      const t = JSON.parse(text || "[]").filter(Number.isFinite);
      return t.length ? Math.round(t.reduce((a, b) => a + b) / t.length) : null;
    } catch { return null; }
  }
  const pushed = (text, s, keep = 5) => {
    let t = [];
    try { t = JSON.parse(text || "[]"); } catch { /* start again */ }
    return JSON.stringify([...(Array.isArray(t) ? t : []), s].slice(-keep));
  };
  // A file name for the downloaded conversation: "Ask Pip about Initech" -> "ask-pip-about-initech.md"
  const fileName = title => title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") + ".md";

  // ---------------------------------------------------------------- the page

  function el(tag, attrs = {}, ...kids) {
    const SVG = "http://www.w3.org/2000/svg";
    const e = tag === "svg" || tag === "path" ? document.createElementNS(SVG, tag) : document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k.startsWith("on") && typeof v === "function") e.addEventListener(k.slice(2), v);
      else e.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat(Infinity)) if (kid != null && kid !== false) e.append(kid.nodeType ? kid : String(kid));
    return e;
  }
  const fill = (e, ...kids) => e.replaceChildren(...kids.flat(Infinity).filter(k => k != null && k !== false));
  const ICONS = {
    send: "M12 19V5M5 12l7-7 7 7", stop: "M7 7h10v10H7z", x: "M18 6 6 18M6 6l12 12",
    copy: "M9 9h11v11H9zM5 15H4V4h11v1", check: "M20 6 9 17l-5-5", download: "M12 3v12M7 10l5 5 5-5M5 21h14",
    refresh: "M21 12a9 9 0 1 1-2.64-6.36L21 8M21 3v5h-5", expand: "M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7",
    shrink: "M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7", corner: "M7 7l10 10M17 8v9H8M3 21h18V3",
    sparkle: "M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9zM19 15v5M16.5 17.5h5M5 3v4M3 5h4",
    lock: "M6 11h12a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1v-8a1 1 0 0 1 1-1zM8 11V7a4 4 0 0 1 8 0v4",
    cloud: "M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9z",
  };
  function icon(name, size = 15) {
    return el("svg", { viewBox: "0 0 24 24", width: size, height: size, fill: "none", stroke: "currentColor",
      "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round", class: "cd-ico", "aria-hidden": "true" },
    el("path", { d: ICONS[name] || ICONS.sparkle }));
  }
  // A node from what an app hands over: a node as it is, a string of the app's own SVG markup (never model text)
  // parsed, anything else as text.
  function art(x) {
    if (x == null || x === false) return null;
    if (x.nodeType) return x;
    if (typeof x === "string" && /^\s*</.test(x)) {
      const t = document.createElement("template");
      t.innerHTML = x;
      return t.content.cloneNode(true);
    }
    return String(x);
  }

  function md(text, known, origin = typeof location !== "undefined" ? location.origin : "") {
    const line = s => inlineParts(s, known, origin).map(p =>
      p.t === "strong" ? el("strong", {}, p.v) : p.t === "code" ? el("code", {}, p.v)
        : p.t === "link" ? el("a", { href: p.url, target: "_blank", rel: "noopener noreferrer" }, p.v) : p.v);
    return blocks(text).map(b => b.t === "p" ? el("p", {}, line(b.text)) : b.t === "h" ? el("p", {}, el("strong", {}, line(b.text)))
      : el(b.t, {}, b.items.map(i => el("li", {}, line(i)))));
  }

  // Where an app keeps its settings in the browser: its own get/set, or localStorage under a prefix.
  function storeOf(o) {
    if (o.store) return o.store;
    const prefix = o.storageKey || "chatdock.";
    return {
      get(k, fallback) { try { return localStorage.getItem(prefix + k) || fallback; } catch { return fallback; } },
      set(k, v) { try { localStorage.setItem(prefix + k, v); } catch { /* not kept: fine */ } },
    };
  }
  const mascotOff = () => document.documentElement.dataset.mascot === "off";
  // The app's names: { mascot: "Pip", plain: "jobwatch" }. With the mascot hidden (html[data-mascot="off"]) the plain
  // one shows. Both are drawn and the stylesheet shows one, so the switch takes at once.
  function names(o) {
    const n = o.names || {};
    return { mascot: n.mascot || "", plain: n.plain || "this app" };
  }
  function whoOf(o) {
    const n = names(o);
    return (o.mascotHidden || mascotOff)() || !n.mascot ? n.plain : n.mascot;
  }
  function askName(o, about = "") {
    const n = names(o);
    return n.mascot ? [el("span", { class: "cd-if-face" }, `Ask ${n.mascot}${about}`), el("span", { class: "cd-no-face" }, `Ask ${n.plain}${about}`)]
      : [el("span", {}, `Ask ${n.plain}${about}`)];
  }
  // The mascot's face on a round chip, in a mood: idle, thinking or happy (o.face(mood, size) draws it); decoration
  // only, the words beside it name the thing. No o.face: none, the plain sparkle stands in.
  function faceChip(o, size, mood = "idle") {
    if (!o.face) return null;
    const chip = el("span", { class: "cd-face cd-if-face", "aria-hidden": "true" });
    chip.react = how => {
      const f = art(o.face(how, size));
      if (f && f.nodeType === 1) { f.setAttribute("aria-hidden", "true"); f.removeAttribute("role"); f.removeAttribute("aria-label"); }
      chip.dataset.face = how;
      fill(chip, f);
    };
    chip.react(mood);
    return chip;
  }
  const plainMark = (o, size) => el("span", { class: "cd-spark" + (o.face ? " cd-no-face" : "") }, icon("sparkle", size));

  // A rotating line in the waiting bubble: { icon (node or the app's SVG markup), color (CSS), label ("Tax tip"),
  // text, em (the key phrase, once in text) }.
  function tipNodes(t) {
    const at = t.em ? t.text.indexOf(t.em) : -1;
    return [el("span", { class: "cd-wait-ico", "aria-hidden": "true" }, art(t.icon)),
      t.label ? el("span", { class: "cd-wait-kind" }, t.label) : null,
      el("span", { class: "cd-wait-text" }, at < 0 ? t.text : [t.text.slice(0, at), el("strong", {}, t.em), t.text.slice(at + t.em.length)])];
  }
  const ROTATE_S = 10;
  // The bubble a reply waits in: what it waits for, the rotating tip (the focal point: one accent, in its icon and key
  // phrase), then a slim bar with the one timer ("12s of ~30s"). say(text) changes what it waits for.
  function waitBubble(o, title, expected, onTick) {
    const fillEl = el("div", { class: "cd-wait-fill" });
    const bar = el("div", { class: "cd-wait-bar", role: "progressbar", "aria-label": title, "aria-valuemin": "0",
      "aria-valuemax": String(expected) }, fillEl);
    const heading = el("p", { class: "cd-wait-title" }, title), tip = el("p", { class: "cd-wait-tip" });
    const secs = el("span", { class: "cd-wait-secs" }), of = el("span", {});
    const node = el("div", { class: "cd-wait", role: "group", "aria-label": title },
      el("div", { class: "cd-wait-head" }, el("span", { class: "cd-wait-dot", "aria-hidden": "true" }), heading),
      o.tip ? tip : null, el("div", { class: "cd-wait-foot" }, bar, el("p", { class: "cd-wait-count" }, secs, of)));
    const start = Date.now();
    let slot = -1;
    const paint = () => {
      const s = Math.floor((Date.now() - start) / 1000), [a, b] = waitWords(s, expected), slow = s >= expected;
      if (secs.textContent !== a) secs.textContent = a;
      of.textContent = b;
      node.classList.toggle("cd-indet", slow);
      if (slow) bar.removeAttribute("aria-valuenow");
      else { fillEl.style.width = `${Math.min(97, s / expected * 100)}%`; bar.setAttribute("aria-valuenow", String(s)); }
      if (o.tip && Math.floor(s / ROTATE_S) !== slot) {
        slot = Math.floor(s / ROTATE_S);
        const t = o.tip();
        if (t) {
          tip.style.setProperty("--cd-tip", t.color || "var(--cd-accent)");
          fill(tip, tipNodes(t));  // new nodes, so the slide-in plays again for each tip
        }
      }
      onTick?.(s);
    };
    paint();
    const timer = setInterval(paint, 500);
    return {
      node,
      say(text) { heading.textContent = text; node.setAttribute("aria-label", text); },
      finish() { clearInterval(timer); node.remove(); },
    };
  }

  const histories = new Map();  // a box's key -> [{role, content, ...}], kept while the page is open

  // One conversation: header, messages and the input. Options (all but request optional):
  //   request({messages, extra, signal}) -> a fetch Response streaming one JSON object per line: {text}, {status} (what
  //     it waits for), {stats}, {info: {links}}, {error}, {done}; any other object goes to onEvent.
  //   key: whose history ("home" by default; a job, a document); about: words after the name ("Ask Pip about Initech").
  //   names: {mascot, plain}; face(mood, size): the mascot's face (idle, thinking, happy); greetArt(): the big picture
  //     on the empty chat; mascotHidden(): true hides the mascot (default: html[data-mascot="off"]).
  //   hello(): {intro, suggestions} read each time the empty chat is drawn; chip(text): {icon, color} for a suggestion.
  //   tip(): the next rotating line for the waiting bubble; waitTitle(who): what the bubble says first.
  //   where(el): fill the line under the title (where the model runs); titleTip(): the title's tooltip.
  //   extra(): more fields for each request; onEvent(obj, entry, box): an app's own events (entry is the reply being
  //     written: put what above() and meta() need on it); above(entry, box) and meta(entry, box): nodes above a reply
  //     and under its stats line, drawn again whenever the conversation is.
  //   banner(): a node of the app's between the header and the messages (a notice it keeps up to date itself);
  //     afterReply(entry, box): called when each question is over, answered or not.
  //   providers: backend -> label for the stats line; buttons: more header buttons; onclose: shows a Close button.
  //   store or storageKey: where the reply times are kept; placeholder, footer, words: {writing, done, late}.
  function box(o) {
    const id = o.key || "home", about = o.about || "", store = storeOf(o);
    if (!histories.has(id)) histories.set(id, []);
    const history = histories.get(id);
    const words = { writing: "Writing…", done: "Here you go!", late: "Taking longer than expected: the model may be busy…", ...o.words };
    const log = el("div", { class: "cd-log", "aria-live": "polite" });
    const where = el("span", { class: "cd-where" }, "");
    o.where?.(where);
    const input = el("textarea", { rows: 1, placeholder: o.placeholder || "Ask anything…", "aria-label": "Your question" });
    const send = el("button", { class: "cd-send", type: "submit", title: "Send (Enter)", "aria-label": "Send" }, icon("send", 17));
    const tool = (name, title, onclick) => el("button", { class: "cd-btn", type: "button", title, "aria-label": title, onclick }, icon(name, 15));
    const save = tool("download", "Download the conversation", () => {
      const title = `Ask ${whoOf(o)}${about}`;
      const text = `# ${title}\n\n` + history.map(m => (m.role === "user" ? "**You:** " : `**${names(o).plain}:** `) + m.content +
        (m.stats ? `\n\n_${statsText(m.stats, o.providers)}_` : "")).join("\n\n---\n\n") + "\n";
      const a = el("a", { href: URL.createObjectURL(new Blob([text], { type: "text/markdown" })), download: fileName(title) });
      a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    });
    const fresh = tool("refresh", "Start over", () => { if (busy) busy.abort(); history.length = 0; draw(); input.focus(); });
    let busy = null;  // an AbortController while a reply streams
    const face = faceChip(o, 34), now = el("span", { class: "cd-now", role: "status" });
    // The mascot's mood in the header: thinking (the reply's bubble has what it waits for and the one timer),
    // "Writing…" as the words come, then happy for a moment.
    let calm = 0;
    const mood = (how, say = null) => {
      clearTimeout(calm);
      face?.react(how);
      fill(now, how === "happy" ? words.done : say);
      if (how === "happy") calm = setTimeout(() => mood("idle"), 4000);
    };
    // A reply's row: the small face beside the bubble (the plain mark where the mascot is hidden), then its lines.
    const replyTurn = (pip, ...kids) => el("div", { class: "cd-turn" },
      el("span", { class: "cd-turn-face", "aria-hidden": "true" }, pip, plainMark(o, 13)), kids);
    const copy = text => {
      const b = tool("copy", "Copy the reply", null);
      b.title = "Copy";
      b.onclick = async () => {
        try {
          await navigator.clipboard.writeText(text);
          fill(b, icon("check", 13)); b.classList.add("cd-copied");
          setTimeout(() => { fill(b, icon("copy", 13)); b.classList.remove("cd-copied"); }, 1500);
        } catch { b.title = "Couldn't copy: the browser blocked it"; }
      };
      fill(b, icon("copy", 13));
      return b;
    };
    const replyMeta = m => [el("div", { class: "cd-meta" }, copy(m.content),
      m.stats ? el("span", { class: "cd-stats" }, "⚡ ",
        statsParts(m.stats, o.providers).map(([text, tip], i) => [i ? " | " : null, el("span", { title: tip }, text)])) : null),
    o.meta?.(m, api)];
    const above = m => { const k = [o.above?.(m, api)].flat(Infinity).filter(Boolean); return k.length ? el("div", { class: "cd-above" }, k) : null; };

    const grow = () => { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight + 2, 160) + "px"; };
    const scroll = () => { log.scrollTop = log.scrollHeight; };
    const setBusy = on => {
      fill(send, icon(on ? "stop" : "send", on ? 14 : 17));
      send.classList.toggle("cd-stop", on);
      send.title = on ? "Stop" : "Send (Enter)";
      send.setAttribute("aria-label", on ? "Stop" : "Send");
      send.disabled = !on && !input.value.trim();
      fresh.style.visibility = save.style.visibility = history.length ? "" : "hidden";
    };
    const greet = ({ intro, suggestions = [] }) => el("div", { class: "cd-hello" },
      o.greetArt ? el("div", { class: "cd-hello-art cd-if-face" }, art(o.greetArt())) : null,
      el("div", { class: "cd-hello-mark" + (o.greetArt ? " cd-no-face" : "") }, icon("sparkle", 24)),
      el("div", { class: "cd-intro" }, intro),
      el("div", { class: "cd-suggest" }, suggestions.map((s, i) => {
        const look = o.chip?.(s) || {};
        return el("button", { type: "button", style: `--cd-tone: ${look.color || "var(--cd-accent)"}; --i: ${i}`, onclick: () => ask(s) },
          el("span", { class: "cd-sg-ico" }, look.icon ? art(look.icon) : icon("sparkle", 15)), el("span", {}, s));
      })));
    const draw = () => {
      fill(log, history.length ? history.map(m => m.role === "user" ? el("div", { class: "cd-msg cd-user" }, m.content)
        : [above(m), replyTurn(faceChip(o, 24), el("div", { class: "cd-msg cd-bot" }, md(m.content, m.links)), replyMeta(m))])
        : greet((o.hello || (() => ({})))()));
      scroll();
      setBusy(!!busy);
    };

    // extra: more fields for this one question's request (an app's "ask again with ..." button)
    async function ask(text, extra = null) {
      text = String(text).trim();
      if (!text || busy) return;
      history.push({ role: "user", content: text });
      input.value = ""; grow();
      busy = new AbortController();
      draw();
      mood("thinking");
      // Until the first words: the bubble, its bar against how long the first words took lately.
      const expect = usual(store.get("chat-first-seconds", "[]"));
      let told = false, wait = null;  // told: the server said what it waits for
      wait = waitBubble(o, o.waitTitle ? o.waitTitle(whoOf(o)) : `${whoOf(o)} is thinking…`, expect || 30, s => {
        // well past the estimate with no word from the server: the model is likely busy with something else
        if (expect && !told && s > 2 * expect) wait?.say(words.late);
      });
      const entry = { role: "assistant", content: "", stats: null, links: [], question: text };
      const out = el("div", { class: "cd-msg cd-bot cd-waiting" }, wait.node), pip = faceChip(o, 24, "thinking");
      const turn = replyTurn(pip, out), top = el("div", { class: "cd-live-above" });
      const paintAbove = () => fill(top, above(entry));
      let waiting = true;
      const waited = () => {
        if (!waiting) return;
        waiting = false; wait.finish(); out.classList.remove("cd-waiting");
        if (busy) mood("thinking", words.writing);
      };
      log.append(top, turn); scroll();
      let reply = "", failed = null, queued = false, finished = false;
      const paint = () => {  // the reply so far, with a caret while it's still being written
        queued = false;
        fill(out, md(reply, entry.links));
        let last = out.lastElementChild;
        if (last && /^(UL|OL)$/.test(last.tagName)) last = last.lastElementChild;
        if (!finished) (last || out).append(el("span", { class: "cd-caret" }, "▋"));
        scroll();
      };
      try {
        const r = await o.request({ messages: history.map(({ role, content }) => ({ role, content })),
          extra: { ...o.extra?.(), ...extra }, signal: busy.signal });
        if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || `HTTP ${r.status}`);
        const reader = r.body.getReader(), dec = new TextDecoder();
        let buf = "";
        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          let msgs;
          [msgs, buf] = splitLines(buf + dec.decode(value, { stream: true }));
          for (const msg of msgs) {
            if (msg.info) entry.links = msg.info.links || [];
            if (msg.text) { if (!reply) waited(); reply += msg.text; if (!queued) { queued = true; requestAnimationFrame(paint); } }
            if (msg.stats) entry.stats = { ...entry.stats, ...msg.stats };
            if (msg.status) { told = true; wait.say(msg.status + "…"); }
            if (msg.error) failed = msg.error;
            if (o.onEvent && !("text" in msg && Object.keys(msg).length === 1)) { o.onEvent(msg, entry, api); paintAbove(); }
          }
        }
      } catch (e) { failed = e.name === "AbortError" ? "stopped" : e.message; }
      busy = null;
      waited();
      mood(reply && !failed ? "happy" : "idle");
      pip?.react("idle");
      if (reply) {
        entry.content = reply;
        history.push(entry);
        finished = true;
        paint();
        if (failed) out.append(el("p", { class: "cd-stopped" }, failed === "stopped" ? "Stopped." : `Cut off: ${failed}`));
        turn.append(...[replyMeta(entry)].flat(Infinity).filter(Boolean));
        const s = entry.stats;
        if (s?.seconds && !failed) store.set("chat-seconds", pushed(store.get("chat-seconds", "[]"), Math.round(s.seconds - (s.waited_seconds || 0))));
        if (s?.first_seconds && !failed) store.set("chat-first-seconds", pushed(store.get("chat-first-seconds", "[]"), Math.round(s.first_seconds)));
      } else {
        history.pop();  // nothing came back: give the question back to edit or resend
        if (failed !== "stopped") { input.value = text; grow(); }
        draw();
        if (failed !== "stopped") log.append(el("div", { class: "cd-msg cd-bot cd-err", role: "alert" }, failed || "No answer came back. Try again."));
        scroll();
      }
      setBusy(false);
      o.afterReply?.(entry, api);
    }

    input.oninput = () => { grow(); setBusy(!!busy); };
    input.onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); ask(input.value); } };
    const form = el("form", { class: "cd-input", onsubmit: e => { e.preventDefault(); busy ? busy.abort() : ask(input.value); } }, input, send);
    const title = el("div", { class: "cd-title" }, el("b", { title: o.titleTip?.() || "" }, askName(o, about)),
      el("span", { class: "cd-sub" }, where, now));
    const root = el("div", { class: "cd-chat" },
      el("div", { class: "cd-head" }, face, plainMark(o, 17), title,
        save, fresh, o.buttons || [],  // (the first two are blank until there is a conversation: their room is at the title's end)
        o.onclose ? tool("x", "Close", o.onclose) : null),
      o.banner ? art(o.banner()) : null, log, form, o.footer ? el("div", { class: "cd-foot" }, o.footer) : null);
    const api = Object.assign(root, {
      ask, history, input, title,
      rehello() { if (!history.length) draw(); },
      latest: scroll,
      reset() { if (busy) busy.abort(); history.length = 0; draw(); },
      setWhere(...kids) { fill(where, kids); },
      focus() { input.focus(); },
    });
    draw();
    return api;
  }

  // The floating button on every screen and the panel it opens, made once and then only hidden, so the conversation
  // and what's typed stay. The panel can be dragged by its header, resized from its top left corner (arrow keys on
  // the title move it, on the grip resize it; Home goes back to the corner) and expanded into a large dialog; place,
  // size and large or small are kept in the browser, and it is always on screen. Options: box()'s, plus
  //   fabTip(): the button's tooltip; zoomClass: more classes for the large view's backdrop (an app's dialog stack);
  //   escape: false when the app's own Escape handler calls zoom(false) and close() (default: chatdock's).
  // Returns { fab, box, open(), close(), zoom(on), zoomed, isOpen, show(on) }.
  function dock(o) {
    const store = storeOf(o);
    // At rest only the face (or the plain mark) shows; on hover or keyboard focus the stylesheet rolls the label out
    // to its left. The label stays in the page all along, so it is always the button's name.
    const fab = el("button", { class: "cd-fab", type: "button" },
      el("span", { class: "cd-fab-label" }, el("span", {}, askName(o))), faceChip(o, 34), plainMark(o, 22));
    if (o.fabTip) {  // a tooltip only when the app has more to say than the label
      const tip = () => { fab.title = o.fabTip() || ""; };
      fab.onpointerenter = fab.onfocus = tip;
      tip();
    }
    fab.onclick = () => api.open();
    document.body.append(fab);
    let pop = null, zoom = null, place = readPlace(store.get("chat.place", "null"));
    const view = () => [document.documentElement.clientWidth, innerHeight];
    const placeNow = () => ({ x: pop.offsetLeft, y: pop.offsetTop, w: pop.offsetWidth, h: pop.offsetHeight });
    function placeIt() {
      if (!pop) return;
      const p = place && fitPlace(place, ...view());
      Object.assign(pop.style, p ? { left: p.x + "px", top: p.y + "px", width: p.w + "px", height: p.h + "px", right: "auto", bottom: "auto" }
        : { left: "", top: "", width: "", height: "", right: "", bottom: "" });
      pop.corner.hidden = !p || !!zoom;
    }
    addEventListener("resize", placeIt);  // (the saved place itself is kept for a wider window)
    function setPlace(p) { place = p; store.set("chat.place", JSON.stringify(p)); placeIt(); }
    function nudge(e) {
      if (zoom) return;
      const by = e.shiftKey ? 100 : 25;
      const d = { ArrowLeft: [-by, 0], ArrowRight: [by, 0], ArrowUp: [0, -by], ArrowDown: [0, by] }[e.key];
      if (!d && e.key !== "Home") return;
      e.preventDefault();
      setPlace(d ? movedPlace(placeNow(), ...d, e.currentTarget.classList.contains("cd-grip"), ...view()) : null);
    }
    function drag(handle, resize) {
      handle.addEventListener("pointerdown", e => {
        if (zoom || e.button || (!resize && e.target.closest("button, input, textarea, a"))) return;
        e.preventDefault();
        const from = placeNow(), x = e.clientX, y = e.clientY;
        let moved = false;
        const move = m => {
          moved ||= Math.abs(m.clientX - x) + Math.abs(m.clientY - y) > 3;
          if (!moved) return;
          place = movedPlace(from, m.clientX - x, m.clientY - y, resize, ...view());
          placeIt();
        };
        const done = () => {
          for (const [type, fn] of [["pointermove", move], ["pointerup", done], ["pointercancel", done]]) removeEventListener(type, fn);
          if (moved) setPlace(place);
        };
        addEventListener("pointermove", move); addEventListener("pointerup", done); addEventListener("pointercancel", done);
      });
    }
    // `keep`: your own choice of small or large, which the next opening goes by; closing the panel isn't one.
    function zoomTo(on, keep = true) {
      if (!pop || on === !!zoom) return;
      if (keep) store.set("chat.big", on ? "1" : "0");
      const { box: b, grow } = pop;
      fill(grow, icon(on ? "shrink" : "expand", 15));
      grow.title = on ? "Back to the small panel" : "Expand to a large view";
      grow.setAttribute("aria-label", grow.title);
      if (on) {
        zoom = el("div", { class: `cd-zoom ${o.zoomClass || ""}`.trim(), style: "display:flex",
          onclick: e => { if (e.target === zoom) zoomTo(false); } },
        el("div", { class: "cd-big", role: "dialog", "aria-modal": "true", "aria-label": `Ask ${whoOf(o)}` }, b));
        pop.style.display = "none";
        document.body.append(zoom);
        document.documentElement.classList.add("cd-locked");
        b.input.focus();
      } else {
        pop.append(b);
        zoom.remove(); zoom = null;
        document.documentElement.classList.remove("cd-locked");
        pop.style.display = "";
        grow.focus();
      }
      placeIt();
      b.latest();
    }
    function make() {
      const tool = (name, title, onclick) => el("button", { class: "cd-btn", type: "button", title, "aria-label": title, onclick }, icon(name, 15));
      const corner = tool("corner", "Back to the corner", () => setPlace(null));
      const grow = tool("expand", "Expand to a large view", () => zoomTo(!zoom));
      const b = box({ ...o, onclose: () => api.close(), buttons: [...(o.buttons || []), corner, grow] });
      const grip = el("button", { class: "cd-grip", type: "button", title: "Drag to resize (or use the arrow keys)",
        "aria-label": "Resize the chat: arrow keys", onkeydown: nudge });
      const p = el("div", { class: "cd-pop", role: "region", "aria-label": `Ask ${whoOf(o)}` }, grip, b);
      Object.assign(p, { box: b, grow, corner });
      Object.assign(b.title, { tabIndex: 0, onkeydown: nudge, title: "Drag to move (or use the arrow keys here; Home goes back to the corner)" });
      drag(b.querySelector(".cd-head"), false);
      drag(grip, true);
      return p;
    }
    const api = {
      fab, VERSION,
      get box() { return pop?.box || null; },
      get zoomed() { return !!zoom; },
      get isOpen() { return !!pop && !pop.hidden; },
      open() {
        if (!pop) document.body.append(pop = make());
        pop.hidden = false;
        fab.style.visibility = "hidden";
        placeIt();
        pop.box.rehello();
        pop.box.latest();
        pop.box.input.focus();
        zoomTo(store.get("chat.big", "0") === "1", false);
      },
      close() {
        if (!pop || pop.hidden) return;
        zoomTo(false, false);
        const had = pop.contains(document.activeElement);
        pop.hidden = true;
        fab.style.visibility = "";
        if (had) fab.focus();
      },
      zoom: zoomTo,
      show(on) { fab.style.display = on ? "" : "none"; if (!on) api.close(); },
    };
    if (o.escape !== false) {
      document.addEventListener("keydown", e => {
        if (e.key !== "Escape" || e.defaultPrevented) return;
        if (zoom) { e.preventDefault(); zoomTo(false); } else if (api.isOpen) { e.preventDefault(); api.close(); }
      });
    }
    return api;
  }

  return { VERSION, fitPlace, movedPlace, readPlace, linkOk, inlineParts, blocks, modelLabel, statsParts, statsText,
    splitLines, waitWords, usual, pushed, fileName, md, icon, box, dock, histories };
});
