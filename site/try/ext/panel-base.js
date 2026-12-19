/* Copied from chrome-extension/panel-base.js by scripts/try_demo.py build: don't edit here. */
/** The side panel's state and its small helpers (making elements, toasts, the working spinner, pairing). Loaded first of the panel's own scripts, before sidepanel.js (sidepanel.html): they share its top-level names. */
'use strict';

  const JW = globalThis.JW;
  const JW_AUTO = globalThis.JWAuto; // auto-read.js: the words for the status of reading postings by itself
  // A service worker Chrome stopped mid-call drops the message: say so, or the panel waits for ever
  const send = (msg) => chrome.runtime.sendMessage(msg).then((r) => r || { ok: false, error: STOPPED }, () => ({ ok: false, error: STOPPED }));
  const STOPPED = 'The jobwatch extension stopped before jobwatch answered. Open jobwatch\'s Today to see what it did, then try again.';
  const $ = (id) => document.getElementById(id);

  // This panel's tab: the one it was opened for (background.js pins each tab's panel with ?tab=), else the active one.
  const myTab = async () => (tabId ? chrome.tabs.get(tabId) : (await chrome.tabs.query({ active: true, currentWindow: true }))[0]);

  const SOURCE = { details: 'Your details', work: 'Your profile', education: 'Your profile', profile: 'Your profile', past: 'Past answer', draft: 'Draft', resume: 'Resume', pay: 'Pay suggestion', none: 'Not found' };
  const pinned = Number(new URLSearchParams(location.search).get('tab')) || null;
  let tabId = pinned;
  let ready = false; // jobwatch is paired and answering
  let features = []; // what that jobwatch offers beyond filling (/ext/ping): an older one has no posting call
  let drafts = null; // where that jobwatch writes form drafts (/ext/ping): { label, local }; an older one doesn't say
  let state = null; // the last scan: { items, info, job }
  let replyState = null; // the draft reply on show: jobwatch's answer with the conversation's fingerprint
  let resultState = null; // the ATS check or cover letter on show: { kind: 'ats' | 'cover', ...jobwatch's answer }
  let busy = false;
  let idleText = ''; // what idle() last said, shown again when the tab loads another page
  let homeShown = null; // the note the home view shows ('' for none) while it is on screen, else null: it is drawn again when the tab or the seen count changes
  let homeToken = 0; // the newest home() call; an older one still reading the page gives up
  const DEFAULT_IDLE = 'Open a job application in this tab, then press Fill this application.';
  let importing = null; // the tab whose job list is being imported: its progress shows
  let watching = null; // the list import jobwatch is on, while it is on screen: another view ends the asking
  const IMPORT_ASK_MS = 1000;

  // The theme (System, Light or Dark) is applied by look.js, from the choice made in Settings.

  function h(tag, props, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (k === 'class') el.className = v;
      else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else if (/^(data|aria)-/.test(k)) el.setAttribute(k, v); // not properties: el['data-row'] would set nothing the page can find
      else if (v !== false && v != null) el[k] = v;
    }
    for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid);
    return el;
  }

  function toast(text, ok) {
    const old = $('toast');
    if (old) old.remove();
    const t = h('div', { id: 'toast', class: ok ? '' : 'bad', textContent: text, role: 'status' });
    document.body.append(t);
    setTimeout(() => t.isConnected && t.remove(), 7000);
  }

  // Pip, the mascot, in a pose (pip.js); look.js hides it when jobwatch says so, and what it stands beside stays
  const pip = (mood, width) => globalThis.JWPip.mascot(mood, width);
  const pipNote = (mood, text) => h('div', { class: 'pipnote', role: 'status' }, pip(mood, 62), h('span', { textContent: text }));
  let wentWrong = ''; // the last failure's words: shown on the home view with a worried Pip

  function view(...body) {
    stopWorking(); // any new view ends the elapsed counter of the one it replaces
    homeShown = null; // home() sets it again after drawing itself
    watching = null;
    $('view').replaceChildren(...body);
  }

  // The "working" view of every long action: the message, a spinner and a live elapsed counter, so a slow one reads as busy, not stuck.
  let workingTimer = null;
  function stopWorking() {
    if (workingTimer) clearInterval(workingTimer);
    workingTimer = null;
  }
  function showWorking(message, ...more) {
    showWorkingSince(Date.now(), message, ...more);
  }
  /** The same for work that began at `started` (a list import followed again): the counter goes on from there. */
  function showWorkingSince(started, message, ...more) {
    const secs = () => JW.elapsedLabel((Date.now() - started) / 1000);
    view(h('div', { class: 'empty' }, pip('reading', 118),
      h('div', { class: 'msg working' }, h('span', { class: 'spinner', 'aria-hidden': 'true' }), h('span', { textContent: message }),
        h('span', { id: 'elapsed', class: 'elapsed', textContent: secs() })),
      ...more));
    workingTimer = setInterval(() => {
      const el = $('elapsed');
      if (el) el.textContent = secs();
      else stopWorking();
    }, 1000);
  }
  window.addEventListener('pagehide', stopWorking);

  /** The same spinner and seconds counter inside a button that is busy ("Drafting... 7s"); the button is disabled. Returns the
   * function that ends it: it stops the counter and puts `text` back, the button enabled (`enable` false: left disabled). */
  function busyButton(btn, label) {
    const started = Date.now();
    const secs = h('span', { class: 'elapsed', textContent: JW.elapsedLabel(0) });
    btn.disabled = true;
    btn.classList.add('busy');
    btn.replaceChildren(h('span', { class: 'spinner', 'aria-hidden': 'true' }), h('span', { textContent: label }), secs);
    const timer = setInterval(() => {
      if (secs.isConnected) secs.textContent = JW.elapsedLabel((Date.now() - started) / 1000);
      else clearInterval(timer); // the panel drew another view over this button
    }, 1000);
    return (text, enable = true) => {
      clearInterval(timer);
      btn.classList.remove('busy');
      btn.textContent = text;
      btn.disabled = !enable;
    };
  }

  // --- pairing -------------------------------------------------------------------------------------

  async function checkPairing() {
    const pair = $('pair');
    pair.className = '';
    pair.title = '';
    pair.textContent = 'Checking...';
    const s = await send({ type: 'status' });
    ready = !!(s.paired && s.reachable);
    features = s.features || [];
    drafts = s.drafts || null;
    if (ready) {
      pair.className = 'good';
      pair.textContent = `paired ${s.version}`;
      pair.title = `Paired with jobwatch ${s.version}`;
    } else {
      pair.className = 'warn';
      pair.textContent = !s.paired
        ? 'This needs jobwatch. Open its page (say "open jobwatch" in Claude Desktop, or run "jobwatch"), copy the token from its Settings, and paste it in Settings here.'
        : `jobwatch is not running or did not accept the token (${s.error}). Open it (say "open jobwatch" in Claude Desktop, or run "jobwatch"), then check again.`;
    }
    return ready;
  }

