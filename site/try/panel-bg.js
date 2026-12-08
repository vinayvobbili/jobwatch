/**
 * The demo's stand-in for the extension's service worker (background.js) and the jobwatch server behind it, loaded
 * into the real side panel page (ext/sidepanel.html) right after logic.js. It answers the panel's messages the way
 * background.js does ({ ok: true, ... } or { ok: false, error }), with the form in the frame beside it as the tab and
 * the canned answers of data.js (through the tour, try.js) in place of jobwatch. Storage is kept in memory: nothing
 * outlives the tab, and nothing is sent anywhere.
 */
(function () {
  'use strict';
  const JW = globalThis.JW;
  const TAB = 1;
  const tour = () => parent.JWTry;
  const form = () => parent.document.getElementById('form-frame').contentWindow;
  const listeners = { message: [], storage: [], updated: [], activated: [], removed: [] };
  const on = (list) => ({ addListener: (f) => listeners[list].push(f), removeListener: (f) => { const i = listeners[list].indexOf(f); if (i >= 0) listeners[list].splice(i, 1); } });

  // ---- chrome.storage, in memory --------------------------------------------------------------------------------

  const areas = { local: { autoDraft: true, mascot: true }, session: {} };
  function area(name) {
    const data = areas[name];
    const changed = (changes) => { if (Object.keys(changes).length) for (const f of [...listeners.storage]) f(changes, name); };
    return {
      get: async (keys) => {
        const list = keys == null ? Object.keys(data) : typeof keys === 'string' ? [keys] : Array.isArray(keys) ? keys : Object.keys(keys);
        return Object.fromEntries(list.filter((k) => k in data).map((k) => [k, structuredClone(data[k])]));
      },
      set: async (items) => {
        const changes = {};
        for (const [k, v] of Object.entries(items)) { changes[k] = { oldValue: data[k], newValue: v }; data[k] = structuredClone(v); }
        changed(changes);
      },
      remove: async (keys) => {
        const changes = {};
        for (const k of [].concat(keys)) if (k in data) { changes[k] = { oldValue: data[k] }; delete data[k]; }
        changed(changes);
      },
    };
  }

  // ---- what background.js does, for this one tab ------------------------------------------------------------------

  const tab = () => {
    const w = form();
    // the address the demo's window shows (the form's made-up home), not the frame's own
    return { id: TAB, windowId: 1, active: true, url: tour().url(), title: w.document.title, status: 'complete' };
  };
  const local = (id) => String(id).split(':').pop(); // "frame:field" -> the page's field id
  let pending = null; // the form as it was being sent (background.js keeps it in session storage)

  async function handle(msg) {
    const t = tour();
    switch (msg.type) {
      case 'status': return { paired: true, reachable: true, version: 'demo', features: ['draft-choices', 'ai-rules'], drafts: { label: 'the AI you choose in jobwatch', local: false } };
      case 'open': form().JWPage.watch(); return {};
      case 'analyze': {
        const scan = await form().JWPage.scan();
        const fields = scan.fields.map((f) => ({ ...f, id: `0:${f.id}`, frameId: 0 }));
        if (!fields.length) throw new Error('No form fields found on this page. Open the application form and try again.');
        const ctx = t.context(scan.info);
        const items = JW.buildPlan(fields, ctx.applicant, ctx.answers, { resume: ctx.resume.name, pay: ctx.pay, noAi: scan.noAi });
        items.forEach((it) => { it.frameId = 0; });
        t.planned(items, scan);
        return { items, info: scan.info, noAi: scan.noAi, next: scan.next, job: { title: scan.info.title, company: scan.info.company },
          answers: ctx.answers.length, resume: { name: ctx.resume.name, tailored: true, auto_draft: false, review: '', general: null }, canTailor: false };
      }
      case 'fill': {
        const list = msg.items.map((it) => {
          const out = { id: local(it.id), kind: it.kind, value: it.value };
          if (it.suggest) out.suggest = it.suggest;
          if (it.source === 'resume') out.resume = t.resumeFile();
          return out;
        });
        t.fillStart();
        const results = (await form().JWPage.fill(list)).map((r) => ({ ...r, id: `0:${r.id}` }));
        t.filled(msg.items, results);
        return { results };
      }
      case 'draft': return t.draft(msg.question, msg.facts || {});
      case 'reveal': return { result: form().JWPage.reveal(local(msg.id)) };
      case 'unmark': return { result: form().JWPage.unmark(local(msg.id)) };
      case 'resumeFile': return { file: t.resumeFile() };
      case 'importState': return { running: [] };
      default: throw new Error('Not in this demo: install jobwatch to try it.');
    }
  }

  /** What the form's page.js tells the extension (through the form frame's stub.js). */
  function fromPage(msg) {
    const sender = { tab: tab(), frameId: 0, url: tab().url };
    if (msg.type === 'captured') {
      const now = { url: sender.url, info: msg.info || {} };
      pending = { ...now, ...JW.mergeSent(pending && JW.sameForm(pending, now) ? pending : {}, msg), submitted: !msg.step };
      return;
    }
    if (msg.type === 'looksSubmitted') return record();
    for (const f of [...listeners.message]) f(msg, sender);
  }

  /** background.js recordNow: what jobwatch keeps of the application, said on the panel's card. */
  function record() {
    if (!pending || !pending.submitted) return;
    const sent = pending;
    pending = null;
    const resume = (sent.files || []).find((f) => f.kind === 'resume');
    const lines = JW.recordedLines({ status: 'applied', answers: sent.pairs.length, resume: resume ? { name: resume.name, how: 'same' } : null }, sent.missing);
    areas.session[`recorded:${TAB}`] = lines;
    const toast = { type: 'toast', tabId: TAB, text: lines[0], ok: true, recorded: lines };
    for (const f of [...listeners.message]) f(toast, {});
    tour().recorded(sent);
  }

  globalThis.chrome = {
    runtime: {
      id: 'jobwatch-demo',
      sendMessage: (msg) => handle(msg).then((r) => ({ ok: true, ...(r || {}) }), (e) => ({ ok: false, error: e.message })),
      onMessage: on('message'),
      openOptionsPage: () => tour().note('Settings live in the installed extension.'),
      getURL: (p) => new URL(p, location.href).href,
    },
    storage: { local: area('local'), session: area('session'), onChanged: on('storage') },
    tabs: {
      get: async () => tab(),
      query: async () => [tab()],
      onActivated: on('activated'), onUpdated: on('updated'), onRemoved: on('removed'),
    },
  };
  globalThis.JWDemoBg = { fromPage, setTheme: (theme) => area('local').set({ theme }) };
})();
