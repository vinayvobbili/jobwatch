/**
 * The bridge between jobwatch's own page (on this computer) and the extension, for one thing: Read posting.
 *
 * A page can only open a tab in front of the person, which takes them away from the card they are looking at. So the
 * jobwatch page asks, with a window message, and the extension opens the LinkedIn or Indeed posting in a background tab,
 * reads it there and tells the page when it is done, so the page updates just that card. This script is the page's end of
 * that: it runs on local addresses only (localhost, *.localhost, 127.0.0.1), passes the request on and the answer back,
 * and reads nothing from the page but the request. The service worker decides whether the page is the person's own
 * jobwatch (the address and port the extension is paired with); on any other local page it refuses.
 *
 * Messages (window.postMessage, same page only):
 *   page -> bridge   { type: 'jobwatch:read-posting', key, url }
 *   bridge -> page   { type: 'jobwatch:read-posting-done', key, ok, said?, closed?, has_text?, scoring?, reopened?,
 *                      not_scored?: { code, text, said }, error? }
 *   page -> bridge   { type: 'jobwatch:auto-read', command: 'status' | 'pause' | 'resume' | 'off' | 'on' | 'open-tab' }
 *   bridge -> page   { type: 'jobwatch:auto-read-status', status: { state, done, planned, nextAt, reason, buttons,
 *                      reads, rechecks, cap, pages: [{ url, title, company, reason }], kept: { name, open } | null } | null }
 * (the last two: reading postings by itself, see auto-reader.js; the page shows its status and the buttons)
 *   page -> bridge   { type: 'jobwatch:apply-pressed', key }   (a card's Apply was pressed: the tab it opens is that job's, see apply-bind.js; no answer)
 * The bridge marks the page (<html data-jobwatch-bridge="1">) so the page knows, without waiting, whether to ask, and
 * then asks the service worker what it can do (a `ping`) and writes the answer to <html data-jobwatch-caps="...">, a
 * space-separated list ("readInBackground"; empty for a service worker that does not know `ping`, which is an older
 * extension). The attribute is absent until the answer comes. The page is built to work with every extension version:
 * it reads in the background only when the capability is there, and otherwise opens the posting in front as before.
 */
(function (root) {
  'use strict';

  const REQUEST = 'jobwatch:read-posting';
  const DONE = 'jobwatch:read-posting-done';
  const APPLY = 'jobwatch:apply-pressed';

  /** The message the page gets for an answer: only the fields the page uses, whatever the service worker sent. */
  function doneMessage(result) {
    const r = result || {};
    const out = { type: DONE, key: String(r.key || ''), ok: r.ok !== false && !r.error };
    for (const f of ['said', 'error']) if (typeof r[f] === 'string') out[f] = r[f];
    for (const f of ['closed', 'has_text', 'scoring', 'reopened']) if (typeof r[f] === 'boolean') out[f] = r[f];
    // Why the posting was read but not scored (closed, or being checked): the page's card says so instead of "scoring it now"
    const n = r.not_scored;
    if (n && typeof n === 'object') {
      out.not_scored = {};
      for (const f of ['code', 'text', 'said']) out.not_scored[f] = typeof n[f] === 'string' ? n[f].slice(0, 300) : '';
    }
    return out;
  }

  /** The capabilities in the service worker's answer to `ping`, as the attribute's text: an extension that predates
   * `ping` answers "unknown message" (ok: false) or nothing, which is no capabilities. */
  function capsText(answer) {
    const caps = answer && answer.ok !== false && Array.isArray(answer.capabilities) ? answer.capabilities : [];
    return caps.filter((c) => typeof c === 'string' && /^\w+$/.test(c)).join(' ');
  }

  // Automatic reading (auto-reader.js): the page asks for the status, or presses Pause, Resume, Off or On, and gets the
  // status back. Only these fields cross, whatever the service worker sent.
  const AUTO_REQUEST = 'jobwatch:auto-read';
  const AUTO_STATUS = 'jobwatch:auto-read-status';
  const AUTO_COMMANDS = ['status', 'pause', 'resume', 'off', 'on', 'open-tab'];
  const AUTO_BUTTONS = ['pause', 'resume', 'off', 'on'];

  /** A LinkedIn or Indeed address (https only), else '': the only links a stop's list of pages may carry to the page. */
  function jobLink(url) {
    let u;
    try { u = new URL(String(url || '')); } catch { return ''; }
    return u.protocol === 'https:' && /(^|\.)(linkedin|indeed)\.com$/i.test(u.hostname) ? u.href : '';
  }

  function statusMessage(answer) {
    const a = answer && answer.ok !== false && answer.paired ? answer : null;
    if (!a) return { type: AUTO_STATUS, status: null };
    const num = (n) => (Number.isFinite(Number(n)) ? Number(n) : 0);
    const str = (v, n) => (typeof v === 'string' ? v.slice(0, n) : '');
    const kept = a.kept && typeof a.kept === 'object' ? { name: str(a.kept.name, 40), open: a.kept.open === true } : null;
    return {
      type: AUTO_STATUS,
      status: {
        state: /^\w+$/.test(String(a.state)) ? String(a.state) : '', done: num(a.done), planned: num(a.planned), nextAt: num(a.nextAt),
        reads: num(a.reads), rechecks: num(a.rechecks), cap: num(a.cap),
        reason: str(a.reason, 300),
        buttons: (Array.isArray(a.buttons) ? a.buttons : []).filter((b) => AUTO_BUTTONS.includes(b)),
        // a stop's pages (each with why it had no posting) and the tab it kept open for the person, if any
        pages: (Array.isArray(a.pages) ? a.pages : []).slice(0, 5).filter((p) => p && typeof p === 'object')
          .map((p) => ({ url: jobLink(p.url), title: str(p.title, 200), company: str(p.company, 200), reason: str(p.reason, 300) })),
        kept,
      },
    };
  }

  const api = { REQUEST, DONE, doneMessage, capsText, AUTO_REQUEST, AUTO_STATUS, AUTO_COMMANDS, statusMessage, jobLink };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  root.JWBridge = api;

  if (typeof document === 'undefined' || typeof chrome === 'undefined' || !chrome.runtime || !chrome.runtime.id) return;

  const runtime = chrome.runtime;
  const alive = () => { try { return !!runtime.id; } catch { return false; } };
  const mark = () => { document.documentElement.dataset.jobwatchBridge = '1'; };
  if (document.documentElement) mark(); else document.addEventListener('readystatechange', mark, { once: true });
  const tell = (result) => window.postMessage(doneMessage(result), location.origin);

  // What this extension can do: asked once, as soon as the page loads (the page may be built before it is answered)
  const setCaps = (answer) => { if (alive()) document.documentElement.dataset.jobwatchCaps = capsText(answer); };
  chrome.runtime.sendMessage({ type: 'ping' }).then(setCaps, () => setCaps(null));

  /** The extension was reloaded or updated under this page: this copy has nobody to ask any more. It stops listening and
   * takes its marks off the page, which from then on opens a posting in front, as with no extension (the new one reads
   * it there); reloading the page brings the bridge back. */
  function standDown() {
    window.removeEventListener('message', onRead);
    window.removeEventListener('message', onAutoRead);
    window.removeEventListener('message', onApply);
    delete document.documentElement.dataset.jobwatchBridge;
    delete document.documentElement.dataset.jobwatchCaps;
  }

  async function onRead(e) {
    if (e.source !== window || !e.data || e.data.type !== REQUEST) return;
    const key = String(e.data.key || '');
    if (!alive()) { // the page is waiting for this one: tell it, once
      standDown();
      return tell({ key, ok: false, error: 'the extension was reloaded. Reload this page, then press Read posting again.' });
    }
    try {
      const r = await chrome.runtime.sendMessage({ type: 'readInBackground', key, url: String(e.data.url || '') });
      if (!r || !r.ok) tell({ key, ok: false, error: (r && r.error) || 'the extension did not answer' });
    } catch (err) {
      tell({ key, ok: false, error: `couldn't reach the extension: ${err.message}` });
    }
  }

  async function onAutoRead(e) {
    if (e.source !== window || !e.data || e.data.type !== AUTO_REQUEST || !AUTO_COMMANDS.includes(e.data.command)) return;
    if (!alive()) { // no status: the page hides its auto-read line
      standDown();
      return window.postMessage(statusMessage(null), location.origin);
    }
    let r = null;
    try {
      if (e.data.command === 'open-tab') { // bring the kept tab forward, then answer with the status (it says whether the tab is still there)
        await chrome.runtime.sendMessage({ type: 'autoReadOpenTab' });
        r = await chrome.runtime.sendMessage({ type: 'autoReadStatus' });
      } else {
        r = await chrome.runtime.sendMessage(e.data.command === 'status' ? { type: 'autoReadStatus' } : { type: 'autoReadCommand', command: e.data.command });
      }
    } catch { /* the extension went away: no status */ }
    window.postMessage(statusMessage(r), location.origin);
  }

  // The card's Apply was pressed: the tab it opens is this job's (apply-bind.js). Said, never answered.
  function onApply(e) {
    if (e.source !== window || !e.data || e.data.type !== APPLY || typeof e.data.key !== 'string' || !e.data.key) return;
    if (!alive()) return standDown();
    chrome.runtime.sendMessage({ type: 'applyPressed', key: e.data.key.slice(0, 300) }).catch(() => {});
  }

  window.addEventListener('message', onRead);
  window.addEventListener('message', onAutoRead);
  window.addEventListener('message', onApply);

  // The service worker tells the page how the read went: done (the posting is saved) or why not.
  chrome.runtime.onMessage.addListener((msg) => {
    if (msg && msg.type === 'readPostingDone') tell(msg.result);
  });
})(typeof globalThis !== 'undefined' ? globalThis : this);
