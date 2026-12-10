"use strict";
// Where the AI runs (fit scores; the chat and title suggestions too, except on agy): each choice with what it
// still needs on this computer (from /api/ai), a test call, and for Claude an API key kept in the macOS keychain.
// Below the tiles, the scoring chain: the steps tried in order, each a backend and its model (one backend can be in
// it twice, on two models: agy's Sonnet, then agy's Gemini). The first scores; the rest are tried when the one
// before can't. ← and → move a step (moving one to the front makes it the one that scores first), × takes it out,
// and "Add a step" puts one at the end. values() gives scoring's backend, model and fallback.
const AI_ORDER = ["claude", "agy", "local"];
// a quota pool (watch.POOLS) in words; a scoring.providers API goes by its own name
const POOL_NAMES = { claude_api: "Claude API", agy_claude_gpt: "Antigravity: Claude and GPT",
  agy_gemini: "Antigravity: Gemini", local: "On this Mac" };
// when a paused step or pool is tried again: "Tue, Dec 1, 9:50 PM", or "when resumed" (the credit's total cap)
const backAt = until => new Date(until).getUTCFullYear() >= 9999 ? "when resumed"
  : new Date(until).toLocaleString([], { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
function aiSetup(s) {
  const scoring = s.scoring || {};
  // a step is {b, m}: m "" is the backend's default model; agy_model (agy as a bare fallback) becomes its step's model
  const steps = [{ b: scoring.backend || s.defaults.scoring.backend, m: scoring.model || "" },
    ...[].concat(scoring.fallback || []).map(e => {
      const [b, ...m] = e.split(":");
      return { b, m: m.join(":") || (b === "agy" ? scoring.agy_model || "" : "") };
    })];
  // A credit step (claude:MODEL until DAY, or monthly DAY: an API credit that ends or renews, see credit.py) scores
  // first while it lasts, wherever the watchlist lists it (in fallback, after scoring.backend), so it's shown first and
  // pinned there: the chain reads in the order a job meets it, as `jobwatch scorers` lists it. scoring.backend is the
  // first step that isn't one.
  const dated = st => / (until \d{4}-\d{2}-\d{2}|monthly \d{1,2})$/.test(st.m);
  const bare = m => m.split(/ (?:until|monthly) /)[0];  // a step's model without its credit's days
  const lasts = m => {
    const day = / monthly (\d{1,2})/.exec(m), end = / until (\S+)$/.exec(m);
    return [day ? `its credit renews on day ${day[1]} of each month` : null, end ? `until ${end[1]}` : null].filter(Boolean).join(", ");
  };
  steps.sort((x, y) => Number(dated(y)) - Number(dated(x)));
  const pinned = () => steps.filter(dated).length;
  const primary = () => steps.find(st => !dated(st)) || steps[0];
  // the first step's backend lives in a select that isn't shown, so Settings can read and watch it like any other input
  // an API from scoring.providers has no tile: it can be in the chain (set in the watchlist file), not added here
  const look = b => AI_LOOK[b] || { name: b };
  const backend = choice([...AI_ORDER, ...(AI_ORDER.includes(primary().b) ? [] : [primary().b])]
    .map(b => [b, look(b).name]), primary().b);
  const sync = () => {
    if (backend.value !== primary().b) { backend.value = primary().b; backend.dispatchEvent(new Event("change")); }
    else draw();
  };
  const same = (x, y) => x.b === y.b && (x.m || def(x.b)) === (y.m || def(y.b));
  // a tile picked: its backend's first step goes to the front (behind a dated one), or a new step on its default model
  const pick = b => {
    const at = steps.findIndex(st => st.b === b);
    if (at >= 0 && dated(steps[at])) { toast(`${look(b).name} scores first while its credit lasts`); return; }
    steps.splice(pinned(), 0, ...(at >= 0 ? steps.splice(at, 1) : [{ b, m: "" }]));
    sync();
  };
  const tiles = h("div", { class: "ai-tiles", role: "radiogroup", "aria-label": "Where fit scores run" });
  const chain = h("div", { class: "ai-chain" });
  const strip = h("div", { class: "use-strip", hidden: true, "aria-label": "Scoring status" });
  let info = null, usage = null;  // usage: /api/scoring/usage (scorestats.py), loaded by Settings only
  const listeners = [];  // called whenever the chain is drawn again (its first step may have changed)
  const ready = b => !info || !info[b] || info[b].ready;
  const def = b => (info && info[b] && info[b].default_model) || "";
  const models = b => (info && info[b] && info[b].models) || [];

  const modelMenu = st => {
    const known = models(st.b);
    const opts = [["", `default${def(st.b) ? ` (${shortModel(def(st.b))})` : ""}`],
      ...known.map(m => [m.id, m.name === m.id ? shortModel(m.id) : m.name])];
    if (st.m && !known.some(m => m.id === st.m)) opts.push([st.m, shortModel(st.m)]);
    const sel = h("select", { class: "step-model", "aria-label": `${look(st.b).name} model` },
      opts.map(([v, label]) => h("option", { value: v }, label)));
    sel.value = st.m;
    sel.onchange = () => {
      const was = st.m;
      st.m = sel.value;
      if (steps.filter(x => same(x, st)).length > 1) { st.m = was; sel.value = was; toast("That one's in the chain already"); }
      else drawChain();
    };
    return sel;
  };
  const drawChain = () => {
    const step = (st, i) => {
      const move = (to, label, glyph) => {
        const b = h("button", { type: "button", class: "step-btn", title: label, "aria-label": label }, glyph);
        b.disabled = dated(st) || to < pinned() || to >= steps.length;  // a dated step stays first
        b.onclick = () => { steps.splice(to, 0, steps.splice(i, 1)[0]); sync(); };
        return b;
      };
      const drop = h("button", { type: "button", class: "step-btn", title: "Take it out", "aria-label": "Take it out" },
        icon("x", 11));
      drop.disabled = steps.length === 1 || (!dated(st) && steps.filter(x => !dated(x)).length === 1);  // one is scoring.backend
      drop.onclick = () => { steps.splice(i, 1); sync(); };
      // paused (out of credit or quota): kept in its place, dimmed, skipped until the time it's tried again
      const p = info && info.paused && info.paused[`${st.b}:${bare(st.m)}`];
      const back = p && backAt(p.until);
      return h("div", { class: "link step" + (i ? "" : " main") + (p ? " paused" : ""),
        title: p ? `Skipped: ${p.reason} since ${new Date(p.since).toLocaleString()}; tried again ${back}`
          : dated(st) ? `Scores first while its credit lasts (${lasts(st.m)}); then the next one`
            : i ? "Tried when the one before can't score" : "Scores first" },
        h("span", { class: "n" }, String(i + 1)), look(st.b).name, modelMenu(st),
        !ready(st.b) ? h("span", { class: "unset" }, "· not set up") : null,
        p ? h("span", { class: "pause-tag" }, icon("clock", 11), `${p.reason} · back ${back}`) : null,
        h("span", { class: "step-tools" }, move(i - 1, "Try it earlier", "←"), move(i + 1, "Try it later", "→"), drop));
    };
    // what can be added: each backend on its default, and agy's other models
    const addable = [...AI_ORDER.map(b => ({ b, m: "" })), ...models("agy").map(m => ({ b: "agy", m: m.id }))]
      .filter(c => !steps.some(st => same(st, c)));
    const add = addable.length ? h("select", { class: "step-add", "aria-label": "Add a step" },
      h("option", { value: "" }, "+ Add a step…"),
      addable.map((c, k) => h("option", { value: String(k) },
        `${AI_LOOK[c.b].name}${c.m ? ` · ${shortModel(c.m)}` : def(c.b) ? ` · ${shortModel(def(c.b))}` : ""}`))) : null;
    if (add) add.onchange = () => { if (add.value !== "") { steps.push(addable[Number(add.value)]); drawChain(); } };
    // each quota pool as a flag: green while it can score, amber while paused, with when it's back
    const flags = ((info && info.pools) || []).map(p => h("span", {
      class: "pool-flag" + (p.available ? "" : " off"),
      title: p.available ? "Available" : `Paused: ${p.reason}; back ${backAt(p.until)}` },
      h("i", { class: "dot" }), POOL_NAMES[p.name] || AI_LOOK[p.name]?.name || p.name,
      p.available ? null : ` · back ${backAt(p.until)}`));
    fill(chain, h("div", { class: "title" }, "Scores with the first; if it can't, tries the next"),
      flags.length ? h("div", { class: "pool-flags" }, flags) : null,
      steps.map((st, i) => [i ? h("span", { class: "then" }, icon("arrow", 14)) : null, step(st, i)]),
      add,
      h("div", { class: "cap" }, "When one has no key, no credit or no quota left, the next one scores. ← → change the " +
        "order (the first one scores first); one backend can be in it twice on two models. Each score says which " +
        "model made it, and none is made again on its own (the ↻ on a score, or `jobwatch score --rescore`). The " +
        "chat and title suggestions use Claude or this Mac (Settings › Chat)."));
    drawStrip();  // the order line follows an edit to the chain
    listeners.forEach(f => f());
  };

  const keyForm = st => {
    const key = h("input", { type: "password", placeholder: "Paste your API key (sk-ant-…)", autocomplete: "off",
      "aria-label": "Anthropic API key" });
    const msg = h("span", { class: "small muted", role: "status" });
    const save = h("button", { class: "btn primary", type: "button" }, icon("lock", 13), "Save");
    save.onclick = async () => {
      save.disabled = true; msg.className = "small muted"; fill(msg, busyNote("Saving to your keychain…"));
      try {
        const r = await api("/api/ai/key", { key: key.value, keychain: st.keychain });
        key.value = ""; scoring.keychain = r.keychain;
        settings.scoring = { ...(settings.scoring || {}), keychain: r.keychain };
        await refresh();
      } catch (e) { msg.className = "small error"; msg.textContent = e.message; save.disabled = false; }
    };
    return h("div", { class: "ai-key" }, h("div", { class: "pair" }, key, save), msg,
      h("div", { class: "help" }, `Kept in your macOS keychain (${st.keychain}), never in the settings file.`));
  };
  const setupSteps = (b, st) => {
    const items = st.steps.map(p => h("li", {}, h("div", {}, p.text,
      p.link ? [" ", h("a", { href: p.link, target: "_blank", rel: "noopener" }, "Open ↗")] : null,
      p.command ? h("div", { class: "cmd" }, h("code", {}, p.command), copyButton(() => p.command)) : null)));
    if (b === "claude" && st.can_save_key && !st.key) items.push(h("li", {}, keyForm(st)));
    return items.length ? h("ol", { class: "ai-steps" }, items) : null;
  };
  const meters = b => h("div", { class: "meters" }, AI_METERS.map(([label, k]) => [h("span", {}, label),
    h("span", { class: "bars", title: `${AI_LOOK[b][k]} of 3` }, [1, 2, 3].map(i => h("i", { class: i <= AI_LOOK[b][k] ? "f" : "" })))]));

  // What a backend has scored and cost, on its card: counts, the cost line and its place in the chain (the chain
  // editor's order, so a dated step reads "main" as it runs). Claude's card also holds its cost since the month began.
  const roleOf = b => { const i = steps.findIndex(st => st.b === b); return i < 0 ? "not used" : i ? "fallback" : "main"; };
  const stepName = st => look(st.b).name + ((st.m || def(st.b)) ? ` · ${shortModel(bare(st.m || def(st.b)))}` : "");
  const useBlock = b => {
    const u = usage && usage.backends.find(x => x.backend === b);
    if (!u) return null;
    const role = roleOf(b), cost = b === "claude" ? claudeCostText(usage.claude) : null;
    const price = u.cost || (cost ? `${cost.main} this month` : "cost not tracked here");
    return h("div", { class: "use", "data-backend": b },
      h("div", { class: "use-head" }, "Scored by it", h("span", { class: "chip" + (role === "main" ? " on" : "") }, role)),
      h("div", { class: "use-counts" }, [["Today", u.today], ["Last 7 days", u.week], ["This month", u.month]]
        .map(([label, n]) => h("div", {}, h("b", {}, String(n)), h("span", {}, label)))),
      h("div", { class: "use-price" }, price),
      cost ? h("div", { class: "use-notes" }, h("span", {}, `Since ${usage.claude.since}`), cost.notes.map(n => h("span", {}, n)),
        h("span", {}, "Batch runs are priced at half.")) : null);
  };
  // the slim strip above the cards: the order a job meets them, the daily cap and the background scorer
  const drawStrip = () => {
    strip.hidden = !usage;
    if (!usage) return;
    const sc = usage.scoring || {}, cap = usage.daily;
    const on = (yes, label) => h("span", { class: "chip" + (yes ? " on" : "") }, label + (yes ? ": on" : ": off"));
    fill(strip,
      h("div", { class: "use-order" }, h("span", { class: "lbl" }, "Scores in this order"),
        h("span", { class: "val" }, steps.map(stepName).join(" → "))),
      h("div", {}, h("span", { class: "lbl" }, cap ? `Daily cap with ${look(usage.backend.backend).name}` : "Scored today"),
        h("span", { class: "val" }, cap ? `${usage.used_today} of ${cap}` : `${usage.used_today} today, no daily cap`),
        cap ? h("div", { class: "use-bar" }, h("i", { style: `width:${Math.min(100, usage.used_today / cap * 100)}%` })) : null),
      h("div", {}, h("span", { class: "lbl" }, "Background scoring"),
        h("span", { class: "val" }, sc.error ? "stopped: " + sc.error : sc.running ? `${sc.left} to go` : "idle")),
      h("div", { class: "chips" }, on(usage.batch_api, "Batches API (half price)"), on(usage.auto, "Auto")),
      closedSavedNote(usage.closed_skipped));
  };
  // a scoring.providers backend has no tile to pick, but its counts and cost still show: a compact card
  const compact = u => {
    const chosen = steps[0].b === u.backend;
    return h("div", { class: "ai-tile compact" + (chosen ? " on" : ""), role: "group", "data-backend": u.backend,
      "aria-label": look(u.backend).name },
      chosen ? h("span", { class: "main-tag" }, "Scores first") : null,
      h("div", { class: "top" }, h("span", { class: "orb" }, icon("cloud", 18)),
        h("div", {}, h("div", { class: "name" }, look(u.backend).name), h("div", { class: "muted small" }, "Cloud provider"))),
      useBlock(u.backend));
  };

  const tile = b => {
    const st = info && info[b], chosen = steps[0].b === b;  // the step a job meets first, a dated one included
    const state = !st ? h("span", { class: "state wait" }, busyNote("Checking…"))
      : st.ready ? h("span", { class: "state ready" }, icon("check", 12), "Ready")
        : h("span", { class: "state setup" }, "Set up");
    const result = h("span", { class: "muted", role: "status" });
    const test = h("button", { class: "btn", type: "button" }, icon("sparkle", 13), "Test");
    test.disabled = !st || !st.ready;
    test.onclick = async () => {
      test.disabled = true; result.className = "muted";
      fill(result, busyNote(b === "local" ? "Loading the model (a minute or more the first time)…" : "Asking the model…"));
      try {
        const r = await api("/api/ai/test", { backend: b, model: bare((steps.find(st => st.b === b) || {}).m || "") });
        result.className = r.ok ? "done-ok" : "error";
        result.textContent = r.ok ? `Answered in ${r.seconds}s · ${r.model.split("/").pop()}` : r.error;
      } catch (e) { result.className = "error"; result.textContent = e.message; }
      test.disabled = false;
    };
    let key = null;
    if (st && b === "claude" && st.key) {
      const holder = h("div", {});
      const replace = h("button", { class: "btn ghost", type: "button" }, "Replace");
      replace.onclick = () => { fill(holder, keyForm(st)); replace.remove(); };
      key = h("div", {}, h("div", { class: "foot" }, icon("lock", 13), h("span", { class: "muted" },
        st.key === "keychain" ? `Key in your keychain (${st.keychain})`
          : st.key === "command" ? "Key from scoring.key_command" : "Key from ANTHROPIC_API_KEY"),
        st.can_save_key ? replace : null), holder);
    }
    const el = h("div", { class: "ai-tile" + (chosen ? " on" : ""), role: "radio", tabindex: "0",
      "aria-checked": String(chosen) },
      chosen ? h("span", { class: "main-tag" }, "Scores first") : null,
      h("div", { class: "top" }, h("span", { class: "orb" }, icon(AI_LOOK[b].icon, 20)),
        h("div", {}, h("div", { class: "name" }, AI_LOOK[b].name), h("div", { class: "muted small" }, AI_LOOK[b].tag)), state),
      meters(b),
      h("div", { class: "about" }, st ? st.about : ""),
      b === "local" && st ? localSuggest(st.recommend) : null,
      st ? setupSteps(b, st) : null,
      key,
      useBlock(b),
      h("div", { class: "foot" }, test, result));
    // a click on the tile picks it; one on its buttons, links or the key box doesn't
    el.onclick = e => { if (!e.target.closest("button, a, input, code, details")) pick(b); };
    el.onkeydown = e => { if ((e.key === "Enter" || e.key === " ") && e.target === el) { e.preventDefault(); pick(b); } };
    return el;
  };
  const draw = () => {
    fill(tiles, [...AI_ORDER.map(tile), ...(usage ? usage.backends.filter(u => !AI_ORDER.includes(u.backend)).map(compact) : [])]);
    drawChain();
  };
  // Settings only: what each backend scored and cost, drawn on its card (a failed fetch leaves the cards as they were)
  const showUsage = async () => {
    try { usage = await api("/api/scoring/usage"); } catch { return; }
    draw();
  };
  const refresh = async () => {
    try { info = await api("/api/ai"); }
    catch (e) { fill(tiles, h("p", { class: "small error" }, e.message)); return; }
    draw();
  };
  backend.addEventListener("change", () => {  // set elsewhere too (onboarding): the chain's front follows it
    if (primary().b !== backend.value) {
      const at = steps.findIndex(st => st.b === backend.value && !dated(st));
      steps.splice(pinned(), 0, ...(at >= 0 ? steps.splice(at, 1) : [{ b: backend.value, m: "" }]));
    }
    draw();
  });
  draw(); refresh();
  // for the Cloud providers card: put a step at the end of the chain, take a removed provider's steps out, and
  // look again at what's ready (a provider just got its key)
  const addStep = (b, m) => {
    if (steps.some(st => same(st, { b, m }))) { toast("That one's in the chain already"); return false; }
    steps.push({ b, m }); drawChain(); return true;
  };
  const drop = name => { for (let i = steps.length - 1; i > 0; i--) if (steps[i].b === name) steps.splice(i, 1); sync(); };
  return { el: h("div", {}, strip, tiles, chain), select: backend, addStep, drop, refresh, showUsage,
    first: () => steps[0].b, onChain: f => listeners.push(f),  // the backend a job meets first, a dated one included
    inChain: name => steps.some(st => st.b === name),
    values: () => {  // backend and model: the first step that isn't dated; a dated one goes first in fallback, as it runs
      const main = primary(), rest = steps.filter(st => st !== main);
      return { backend: main.b, model: main.m || null, agy_model: null,  // agy_model: in its step now
        keychain: scoring.keychain || null,  // a key saved here names its item
        fallback: [...rest.filter(dated), ...rest.filter(st => !dated(st))].map(st => st.m ? `${st.b}:${st.m}` : st.b) };
    } };
}
// Settings › Cloud providers: OpenAI-compatible APIs (scoring.providers) set up without touching the watchlist file.
// Each provider gets its key (saved to the macOS keychain, never shown again), a model (listed by the API, or typed),
// a one-call test and "Add to chain", which puts a name:model step in the chain editor above (Save keeps it).
// Adding and removing a provider write the watchlist at once; the key never comes back from the server.
function providersCard(s, aiS) {
  const list = h("div", { class: "prov-list" }), add = h("div", { class: "prov-add" });
  const scoring = s.scoring || (s.scoring = {});
  let info = { presets: [], providers: [], keychain: true };
  // the server's scoring section replaces the page's, in place: the Save at the bottom merges into this object
  const take = r => { for (const k of Object.keys(scoring)) delete scoring[k]; Object.assign(scoring, r.scoring); };

  const tile = (p, i) => {
    const m = h("input", { type: "text", placeholder: "model id, e.g. the one the provider lists", autocomplete: "off",
      spellcheck: "false", "aria-label": `${p.name} model` });
    m.value = (scoring.fallback || []).concat(scoring.backend === p.name ? [`${p.name}:${scoring.model || ""}`] : [])
      .map(e => e.split(":")).filter(([b]) => b === p.name).map(([, ...id]) => id.join(":"))[0] || "";
    // The list comes grouped by the server (providers.group_models): large to small, then the ones that can't score.
    const picker = h("select", { "aria-label": `${p.name} models` }), found = h("span", { class: "help" });
    const search = h("input", { type: "search", placeholder: "Filter by name…", autocomplete: "off", spellcheck: "false",
      "aria-label": `Filter ${p.name} models` });
    const freeBox = h("input", { type: "checkbox" }), skipBox = h("input", { type: "checkbox" });
    const freeLbl = h("label", {}, freeBox, " Free only"), skipLbl = h("label", {}, skipBox, " ");
    const pick = h("div", { class: "pick", hidden: true }, search, picker,
      h("div", { class: "row-btns" }, freeLbl, skipLbl),
      h("div", { class: "help" }, "Larger models usually score closer to Claude; anything under ~10B is unlikely to beat a local model."));
    let listed = null;
    const drawPicker = () => {
      const q = search.value.trim().toLowerCase();
      const groups = listed.groups.filter(g => g.id !== "skip" || skipBox.checked).map(g => ({ ...g,
        models: g.models.filter(x => !q || x.id.toLowerCase().includes(q)) })).filter(g => g.models.length);
      const n = groups.reduce((a, g) => a + g.models.length, 0);
      fill(picker, h("option", { value: "" }, `${n} model${n === 1 ? "" : "s"}: pick one…`),
        groups.map(g => h("optgroup", { label: `${g.label} (${g.models.length})` },
          g.models.map(x => h("option", { value: x.id }, x.detail ? `${x.id} · ${x.detail}` : x.id)))));
    };
    const skipped = () => (listed.groups.find(g => g.id === "skip") || { models: [] }).models.length;
    const loadList = async () => {
      listed = await api("/api/ai/providers/models", { name: p.name, free: freeBox.checked });
      freeLbl.hidden = !listed.free && !freeBox.checked;
      skipLbl.hidden = !skipped(); fill(skipLbl, skipBox, ` Show ${skipped()} not for fit scoring (embedding, safety, vision, code…)`);
      drawPicker(); pick.hidden = false;
    };
    picker.onchange = () => { if (picker.value) m.value = picker.value; };
    search.oninput = () => listed && drawPicker();
    skipBox.onchange = () => listed && drawPicker();
    freeBox.onchange = async () => {
      try { await loadList(); } catch (e) { found.className = "help error"; found.textContent = e.message; }
    };
    const load = h("button", { class: "btn", type: "button" }, icon("refresh", 13), "Load models");
    load.onclick = async () => {
      load.disabled = true; found.className = "help"; fill(found, busyNote("Asking the API…"));
      try { await loadList(); found.textContent = ""; }
      catch (e) { found.className = "help error"; found.textContent = e.message + " You can type the model's id instead."; }
      load.disabled = false;
    };
    const result = h("span", { role: "status" });
    const test = h("button", { class: "btn", type: "button" }, icon("sparkle", 13), "Test");
    test.onclick = async () => {
      if (!m.value.trim()) { result.className = "error"; result.textContent = "Pick or type a model first."; return; }
      test.disabled = true; result.className = "muted"; fill(result, busyNote("Asking the model…"));
      try {
        const r = await api("/api/ai/providers/test", { name: p.name, model: m.value.trim() });
        result.className = r.status === "ok" ? "done-ok" : "error";
        result.textContent = r.status === "ok" ? `OK, answered in ${r.seconds}s`
          : r.status === "auth" ? "Auth failed: the key was refused"
            : r.status === "rate" ? "Rate limited: the key works, but it's out of quota for now" : r.message;
      } catch (e) { result.className = "error"; result.textContent = e.message; }
      test.disabled = false;
    };
    const put = h("button", { class: "btn primary", type: "button" }, icon("plus", 13), "Add to chain");
    put.onclick = () => {
      if (!m.value.trim()) { toast("Pick or type a model first"); return; }
      if (aiS.addStep(p.name, m.value.trim())) toast(`Added ${p.name}:${m.value.trim()} to the chain. Press Save to keep it.`);
    };
    const drop = h("button", { class: "btn ghost", type: "button", title: "Take this provider out of the settings" },
      icon("x", 13), "Remove");
    drop.onclick = async () => {
      if (!confirm(`Remove ${p.name} and its steps in the chain? Its key stays in your keychain (${p.item}).`)) return;
      drop.disabled = true;
      try {
        take(await api("/api/ai/providers/remove", { name: p.name }));
        aiS.drop(p.name); await draw(); aiS.refresh();
        toast(`Removed ${p.name}. Its key is still in your keychain (${p.item}); delete it in Keychain Access if you want it gone.`);
      } catch (e) { toast(e.message); drop.disabled = false; }
    };
    // the key: a password box that saves to the keychain and forgets what was typed
    let keyBox;
    if (!info.keychain) {
      keyBox = h("div", { class: "help" }, icon("lock", 12), ` This computer has no macOS keychain. Set the `,
        h("code", { class: "env" }, p.env), ` environment variable to the key before starting jobwatch${p.key ? " (it is set now)" : ""}.`);
    } else {
      const key = h("input", { type: "password", placeholder: "Paste the API key", autocomplete: "off",
        "aria-label": `${p.name} API key` });
      const msg = h("span", { class: "help", role: "status" });
      const save = h("button", { class: "btn", type: "button" }, icon("lock", 13), p.key ? "Replace" : "Save key");
      save.onclick = async () => {
        save.disabled = true; msg.className = "help"; fill(msg, busyNote("Saving to your keychain…"));
        try {
          await api("/api/ai/providers/key", { name: p.name, key: key.value });
          key.value = ""; await draw(); aiS.refresh();
        } catch (e) { msg.className = "help error"; msg.textContent = e.message; save.disabled = false; }
      };
      keyBox = h("div", {}, h("div", { class: "lbl" }, "API key"), h("div", { class: "pair" }, key, save), msg,
        h("div", { class: "help" }, p.key === "environment" ? `Also set in the environment (${p.env}), which is read first. `
          : "", `Kept in your macOS keychain (${p.item}), never in the settings file. Once saved it is not shown again.`));
    }
    return h("div", { class: "prov", style: `--i:${i}` },
      h("div", { class: "top" }, h("span", { class: "orb" }, icon("cloud", 20)),
        h("div", {}, h("div", { class: "name" }, p.name), h("div", { class: "url" }, p.url),
          (p.links || []).length ? h("div", { class: "links" }, p.links.map(l =>
            h("a", { href: l.url, target: "_blank", rel: "noopener" }, l.label, " ↗"))) : null),
        p.key ? h("span", { class: "state ready" }, icon("check", 12), "Key saved")
          : h("span", { class: "state setup" }, "No key yet")),
      keyBox,
      h("div", {}, h("div", { class: "lbl" }, "Model"), m,
        h("div", { class: "row-btns", style: "margin-top:6px" }, load, found), pick),
      h("div", { class: "row-btns" }, test, result),
      h("div", { class: "row-btns" }, put, h("span", { class: "spacer" }), drop));
  };

  const draw = async () => {
    try { info = await api("/api/ai/providers"); }
    catch (e) { fill(list, h("p", { class: "small error" }, e.message)); return; }
    fill(list, info.providers.length ? info.providers.map(tile)
      : h("p", { class: "small muted" }, "No cloud provider yet. Add one below: a free tier is enough for fit scores."));
  };

  // the add form: a preset fills in the base url (Custom leaves it for you), then the name it goes by
  const preset = h("select", { "aria-label": "Provider" }), name = textInput("", "acme"), url = textInput("", "https://api.example.com/v1");
  const fillFrom = () => {
    const p = info.presets.find(x => x.id === preset.value) || {};
    name.value = p.name || ""; url.value = p.url || "";
  };
  preset.onchange = fillFrom;
  const go = h("button", { class: "btn primary", type: "button" }, icon("plus", 13), "Add provider");
  go.onclick = async () => {
    go.disabled = true;
    try {
      take(await api("/api/ai/providers/add", { name: name.value, url: url.value }));
      name.value = ""; url.value = ""; await draw(); aiS.refresh();
      toast("Provider added. Paste its key to finish.");
    } catch (e) { toast(e.message); }
    go.disabled = false;
  };
  fill(add, h("div", { class: "title" }, "Add a provider"),
    h("div", { class: "fields" }, field("Provider", preset), field("Name", name, "Lowercase letters, digits and dashes. It becomes the step's name in the chain (name:model) and the keychain item jobwatch-<name>."),
      field("Base URL", url, "The API's /v1 base: jobwatch adds /chat/completions and /models.")),
    h("div", { class: "row-btns" }, go),
    h("div", { class: "help" }, "Any API that speaks the OpenAI chat protocol works. Your postings and resume go to the provider you pick."));
  api("/api/ai/providers").then(r => {
    info = r; fill(preset, [h("option", { value: "" }, "Pick a provider…"), r.presets.map(p => h("option", { value: p.id }, p.label))]);
  }).catch(() => { /* draw() shows the error */ });
  draw();
  return h("div", {}, list, add,
    h("p", { class: "small muted" }, "Its key stays in your keychain (jobwatch-<name>); removing a provider here leaves that item alone."));
}
// How each choice looks: its tile's name, tagline and icon, and the meters (3 is best: better scores, cheaper,
// more private, quicker).
const AI_LOOK = {
  claude: { name: "Claude API", tag: "Anthropic's models", icon: "sparkle", quality: 3, cost: 1, privacy: 1, speed: 3 },
  agy: { name: "Antigravity", tag: "Your Google AI subscription", icon: "cloud", quality: 3, cost: 2, privacy: 1, speed: 2 },
  local: { name: "On this Mac", tag: "Apple Silicon, offline", icon: "lock", quality: 2, cost: 3, privacy: 3, speed: 1 },
};
// The local model suggested for this computer's memory (localmodel.recommend, from /api/ai): the suggestion with a
// copy button for the command that serves it, what is set already (only noted when it's bigger than the suggestion),
// and every size behind "See all sizes". Only the 16 GB row is tested; the rest are sized by memory.
function localSuggest(r) {
  if (!r || !r.rows) return null;
  const s = r.suggested, c = r.configured;
  const runtime = r.apple ? "MLX" : "Ollama";
  const where = s ? `${s.gb} GB, ${r.system}, ${runtime}` : r.system;
  const alsoGood = a => h("a", { href: a.link, target: "_blank", rel: "noopener noreferrer" }, a.model + " ↗");
  const table = h("table", { class: "lm-table" },
    h("tr", {}, h("th", {}, "Memory"), h("th", {}, r.apple ? "Model (MLX, on the GPU)" : "Model (Ollama)"), h("th", {}, "Also good"), h("th", {}, "Status")),
    r.rows.map(row => h("tr", { class: s && s.row === row.ram ? "me" : "" },
      h("td", { "data-l": "Memory" }, row.ram),
      h("td", { "data-l": "Model" }, row.model, h("div", {}, h("code", {}, row.id))),
      h("td", { "data-l": "Also good" }, row.alt ? [alsoGood(row.alt), h("div", {}, h("code", {}, row.alt.id)),
        row.alt.note ? h("div", { class: "muted" }, row.alt.note) : null] : null),
      h("td", { "data-l": "Status" }, row.tested ? "tested" : "suggested, sized by memory"))));
  const run = r.running, tail = m => String(m || "").split("/").pop().toLowerCase();
  const runs = a => !!run && !!a && tail(a.id) === tail(run);  // the server already serves it: don't suggest it
  const alt = s && s.alt && !runs(s.alt) ? s.alt : null;
  const sug = s && !runs(s) ? s : null;
  return h("div", { class: "lm-suggest" },
    h("div", { class: "lm-running" + (run ? " on" : "") }, h("span", { class: "dot" }),
      run ? ["Running now: ", h("b", {}, run.split("/").pop())] : "Local server not reachable"),
    sug ? h("div", {}, h("div", {}, `Suggested for this computer (${where}):`),
      h("div", { class: "lm-model" }, s.model, h("span", { class: "lm-tag" + (s.tested ? "" : " soft") },
        s.tested ? "tested" : "sized by memory")))
      : s ? null : h("div", {}, "Couldn't read this computer's memory; every size is below."),
    c ? h("div", {}, `Set now: ${c.model}. `, c.larger ? h("span", { class: "lm-warn" },
      "That's larger than suggested for this memory, so it may be slow or swap.") : null) : null,
    sug ? h("div", { class: "cmd" }, h("code", {}, sug.command), copyButton(() => sug.command)) : null,
    alt ? h("div", { class: "lm-alt" },
      h("div", {}, "Also good: ", alsoGood(alt)),
      alt.note ? h("div", { class: "muted" }, alt.note) : null,
      h("div", { class: "cmd" }, h("code", {}, alt.command), copyButton(() => alt.command))) : null,
    r.note ? h("div", { class: "muted" }, r.note) : null,
    h("details", {}, h("summary", {}, "See all sizes"), table,
      h("div", { class: "muted" }, "On an Apple Silicon Mac, use MLX: it's built for Apple's chips and runs " +
        "faster than Ollama there. Ollama is for computers MLX doesn't run on.")));
}
const AI_METERS = [["Scores", "quality"], ["Low cost", "cost"], ["Privacy", "privacy"], ["Speed", "speed"]];

// Step 4: optional extras, each closed until opened: where the AI runs and job-alert emails. "Later" leaves both
// for Settings.
function onboardRest(ctx) {
  const s = settings, scoring = s.scoring || {}, pal = obPal(3);
  const aiS = aiSetup(s);
  const alertsC = alertsCard(s);
  const open = (body, line) => {
    const d = h("details", { class: "ob-open" }, h("summary", {}, icon("plus", 14), h("span", { class: "when-shut" }, "Set it up now"),
      h("span", { class: "when-open" }, "Leave it for later")), body);
    d.addEventListener("toggle", () => pal.say(d.open ? line : "Sure. It's in Settings any time.", d.open ? "tinkering" : "hopeful"));
    return d;
  };
  const fit = open(h("div", {}, h("p", { class: "ob-note" }, "Pick where the model runs: Claude's API, your Antigravity " +
    "subscription, or this Mac. Each one says what it still needs. More in Settings."), aiS.el), "Take your time with this one.");
  const alerts = open(alertsC, "Okay. Each part says what it needs.");
  alertsC.classList.remove("full");
  return h("div", { class: "card" },
    obIntro("Two extras", "Both are optional, and both can wait. Open one to set it up, or press Later."),
    h("div", { class: "ob-grid" },
      obCard(pal, { ic: "sparkle", ac: "var(--accent)", span: true, title: "Fit scores and the chat",
        why: "A model reads each job against your resume and says how well it fits. It can also answer questions about your search." },
        fit, null),
      obCard(pal, { ic: "inbox", ac: "var(--tip-sky)", span: true, title: "Job-alert emails",
        why: "jobwatch can read the LinkedIn, Built In and Indeed alerts in your mailbox and add their jobs." }, alerts, null)),
    onboardActions(ctx, async () => {
      const body = {};
      if (fit.open) body.scoring = merged(scoring, aiS.values());
      const imap = alerts.open ? alertsC.values() : null;
      if (imap) body.alerts = imap;
      if (Object.keys(body).length) await api("/api/settings", body);
    }, pal));
}

const queueView = { page: 1, sort: remembered("queue.sort", "next") };
let queueJobs = [], queuePlace = new Map(), drawQueue = () => {}, queueRefresh = () => {};

