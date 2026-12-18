/* Copied from chrome-extension/sidepanel.js by scripts/try_demo.py build: don't edit here. */
/**
 * The review panel, in Chrome's docked side panel. A view of the rows the service worker builds for the
 * active tab; scanning, filling and drafting all go back through the worker (background.js).
 *
 * It follows the active tab. When the person switches tabs or the tab loads another page, the rows are dropped
 * and a rescan is asked for, so a row never fills a form that is no longer on screen. A form that is replaced in
 * place (a multi-step application moving to its next step) is told by the page and scanned again. `?tab=<id>` pins
 * it to one tab (the end-to-end test opens this page in an ordinary tab and points it at the form's tab).
 */
(function () {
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

  // --- the views -----------------------------------------------------------------------------------

  // The actions. Each is a tile in the grid under the lead card (ids kept: scan, posting, reply, import-list, passive-import);
  // the lead card's big button runs the same function for the page's own action. A tile that doesn't suit this page is dimmed.

  // Icons are fixed strings of ours (24px, stroked in the tile's colour), never page text.
  const ICONS = {
    scan: '<path d="M9 11l2 2 4-4"/><rect x="4" y="3" width="16" height="18" rx="3"/><path d="M8 17h5"/>',
    reply: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/><path d="M9 11h6M9 14h3"/>',
    posting: '<path d="M14 4h6v6"/><path d="M20 4l-9 9"/><path d="M18 14v4a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4"/>',
    'import-list': '<path d="M8 6h12M8 12h12M8 18h12"/><path d="M3.5 6h.01M3.5 12h.01M3.5 18h.01"/>',
    'passive-import': '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    idle: '<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>',
    ats: '<path d="M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z"/><path d="M9 12l2 2 4-4"/>',
    cover: '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M3 8l9 6 9-6"/>',
  };
  const icon = (name) => {
    const span = h('span', { class: 'ico' });
    span.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name]}</svg>`;
    return span;
  };

  // The posting action: on a LinkedIn job it presses Apply to open the company's posting, anywhere else it saves the page's posting.
  const POSTING = { linkedin: "Open the company's posting", site: 'Save this posting to jobwatch' };
  const POSTING_TILE = { linkedin: 'Open company posting', site: 'Save this posting' };

  /** One tile: `lit` says whether the page suits it (a dimmed tile still works), `count` puts a badge on it. */
  function tile({ id, group, label, title, onclick, lit, count, disabled }) {
    return h('button', { id, class: `tile${lit ? '' : ' dim'}`, title, onclick, disabled: !!disabled },
      icon(id), h('span', { class: 'lbl', textContent: label }),
      count != null ? h('span', { class: 'cnt', textContent: String(count) }) : null);
  }

  /** The tiles by group: Apply, Messages, Jobs. What this jobwatch can't do (an older one) has no tile. */
  function tileGroups(ctx, tab, seen, importing) {
    const lit = (id) => ctx.matches.includes(id) || ctx.primary === id;
    const mode = tab ? JW.postingMode(tab.url) : 'site';
    const post = mode === 'linkedin' ? 'linkedin' : 'site';
    const job = ctx.kind === 'form' || ctx.kind === 'posting'; // a page that is a job's application or posting
    const groups = [
      ['Apply', '', [
        tile({ id: 'scan', label: 'Fill this application', title: 'Fill this application', onclick: () => scan(false, true), lit: lit('scan') }),
        features.includes('posting') ? tile({ id: 'posting', label: POSTING_TILE[post], title: POSTING[post], onclick: savePosting, lit: lit('posting') }) : null,
        features.includes('ats') ? tile({ id: 'ats', label: 'ATS check', title: "Check this job's resume against the posting's keywords", onclick: checkAts, lit: job }) : null,
        features.includes('cover') ? tile({ id: 'cover', label: 'Cover letter', title: 'Draft a cover letter for this job', onclick: () => draftCover(), lit: job }) : null]],
      ['Messages', 'msg-g', [
        features.includes('reply') ? tile({ id: 'reply', label: 'Draft reply', title: 'Draft reply to this conversation', onclick: draftReply, lit: lit('reply') }) : null]],
      ['Jobs', 'jobs-g', features.includes('import-list') ? [
        tile({ id: 'import-list', label: 'Read job list', title: 'Read the jobs on this list', onclick: importList, lit: lit('import-list'),
          disabled: importing || (ctx.kind === 'list' && !JW.listSupported(ctx.list, features)) }),
        tile({ id: 'passive-import', label: 'Seen while browsing', title: `Read the ${seen} job${seen === 1 ? '' : 's'} seen while browsing`, onclick: importSeen,
          lit: lit('passive-import') || seen > 0, count: seen, disabled: !seen })] : []],
      // Who's interviewing you: what the person on this LinkedIn profile does, for the rounds that name them
      ['Interviews', 'int-g', features.includes('profile-read') ? [
        tile({ id: 'read-profile', label: 'Read this profile', title: "Tell jobwatch what this interviewer does, from their profile in this tab",
          onclick: readProfile, lit: !!tab && globalThis.JWProfilePanel.isProfile(tab.url) })] : []],
    ];
    return groups.map(([name, cls, tiles], i) => {
      const some = tiles.filter(Boolean);
      return some.length ? h('section', { class: `group ${cls}`, style: `animation-delay:${80 + i * 50}ms` }, h('h3', { textContent: name }), h('div', { class: 'tiles' }, some)) : null;
    });
  }
  // Import-list settings: how many pages the button reads, and passive mode (jobs seen while browsing, imported
  // on request). Both are kept in chrome.storage.local; passive.js and background.js read them from there.
  const listOptions = (site) => {
    const { input: pages, note, load } = JWListPages.field('list-pages'); // the box the options page has too
    const on = h('input', { id: 'passive-on', type: 'checkbox', checked: false });
    const refresh = async () => {
      await load();
      const s = await chrome.storage.local.get('passiveOn');
      on.checked = s.passiveOn === true; // off by default; the person opts in
    };
    on.addEventListener('change', () => chrome.storage.local.set({ passiveOn: on.checked }));
    refresh();
    return h('div', { class: 'list-options' },
      h('label', {}, `Pages to read (1 to ${JW.LIST_PAGES_MAX}) `, pages),
      note,
      site === 'ladders' || site === 'mygreenhouse' ? null : h('label', { title: 'Keeps the jobs shown on LinkedIn and Indeed lists while you browse, on this computer, until you press Import.' },
        on, ' Note jobs while I browse'));
  };

  // Reading postings by itself (auto-reader.js): where it stands, in a line, with Pause, Resume and Off. The service worker
  // keeps the state (chrome.storage.local "autoRead"): the card follows it as it changes and counts the seconds to the next read.
  const AUTO_BUTTONS = { pause: ['Pause', 'Pause reading for now'], resume: ['Resume', 'Read again, after a new pause'],
    off: ['Off', 'Turn automatic reading off in this browser'], on: ['Turn on', 'Read postings automatically again'] };
  function autoReadCard() {
    const line = h('div', { class: 'auto-line', role: 'status' });
    const buttons = h('div', { class: 'auto-buttons' });
    const tab = h('div', { class: 'auto-tab', hidden: true });
    const el = h('section', { id: 'auto-read', class: 'auto', hidden: true }, h('h3', { textContent: 'Reading postings' }), line, tab, buttons);
    let seen = null;
    let note = ''; // what the last press on the tab's button found, until the next status says otherwise
    let tabShown = '';
    // The page that needed a person (a sign-in, a security check) is kept open behind the others: this brings it to the front.
    // If it was closed or taken somewhere else, say so and offer the site's front page.
    const drawTab = () => {
      const kept = seen.state === 'stopped' && seen.kept;
      // What is on screen decides whether to draw again: the same words are not drawn twice, or a button the person is
      // pressing is replaced under the pointer (a click that never lands) when a storage change and a press both refresh.
      const said = kept && !kept.open ? note || `The ${kept.name} tab was moved or closed.` : '';
      const shape = kept ? `${kept.site}:${kept.open}:${said}` : '';
      if (shape === tabShown) return;
      tabShown = shape;
      tab.hidden = !kept;
      if (!kept) { tab.replaceChildren(); note = ''; return; }
      const press = async (front) => {
        const r = await send({ type: 'autoReadOpenTab', front });
        note = r.ok && r.opened ? (front ? `Opened ${kept.name}'s front page.` : '') : `The ${kept.name} tab was moved or closed.`;
        await refresh();
      };
      tab.replaceChildren(...(kept.open
        ? [h('button', { id: 'auto-open-tab', class: 'ghost', title: `Bring the ${kept.name} tab that needs you to the front`, textContent: 'Open the tab', onclick: () => press(false) })]
        : [h('div', { id: 'auto-tab-note', class: 'meta', textContent: said }),
          h('button', { id: 'auto-open-front', class: 'ghost', title: `Open ${kept.name}'s front page in a new tab`, textContent: `Open ${kept.name}'s front page`, onclick: () => press(true) })]));
    };
    const draw = () => {
      if (!seen || !seen.paired) { el.hidden = true; return; }
      el.hidden = false;
      el.dataset.state = seen.state;
      line.textContent = JW_AUTO.statusLine(seen, Date.now());
      drawTab();
      buttons.replaceChildren(...seen.buttons.map((name) => h('button', {
        class: 'ghost', title: AUTO_BUTTONS[name][1], textContent: AUTO_BUTTONS[name][0],
        onclick: async () => { seen = await send({ type: 'autoReadCommand', command: name }); draw(); },
      })));
    };
    const refresh = async () => { seen = await send({ type: 'autoReadStatus' }).catch(() => null); if (seen && seen.ok === false) seen = null; draw(); };
    const tickTimer = setInterval(() => { if (!el.isConnected) { clearInterval(tickTimer); return; } draw(); }, 1000);
    const onChange = (changes, area) => {
      if (!el.isConnected) { chrome.storage.onChanged.removeListener(onChange); return; }
      if ((area === 'local' && changes.autoRead) || (area === 'session' && changes.autoReadKept)) refresh();
    };
    chrome.storage.onChanged.addListener(onChange);
    refresh();
    return el;
  }

  // What each lead card's big button says, and does (the same functions the tiles run).
  const LEAD = {
    scan: ['Fill this application', () => scan(false, true)],
    reply: ['Draft reply to this conversation', () => draftReply()],
    'import-list': ['Read the jobs on this list', () => importList()],
    posting: [null, () => savePosting()],
  };
  const KICKER = { form: 'scan', thread: 'reply', list: 'import-list', posting: 'posting', bubble: 'reply', idle: 'idle' };
  const WHY = {
    bubble: '',
    form: 'Sure answers fill with one press; ones to check wait for you. Nothing is submitted.',
    thread: 'jobwatch reads the open conversation and drafts a reply. It never presses Send.',
    list: 'Every page of the list is scrolled and read; jobwatch tracks the jobs it did not have.',
    posting: '',
    idle: 'Open an application, a LinkedIn conversation or a list of jobs. The tiles below work on any page.',
  };

  /** The card at the top: what this page is and the one thing to do about it. `importing`: a list import is already running here. */
  function leadCard(ctx, tab, importing) {
    const action = LEAD[ctx.primary];
    const oldList = ctx.kind === 'list' && features.includes('import-list') && !JW.listSupported(ctx.list, features); // a jobwatch that doesn't know this site
    const offered = action && !oldList && (ctx.primary === 'scan' || features.includes(ctx.primary === 'reply' ? 'reply' : ctx.primary === 'posting' ? 'posting' : 'import-list'));
    const label = ctx.primary === 'posting'
      ? POSTING[tab && JW.postingMode(tab.url) === 'linkedin' ? 'linkedin' : 'site'] : action && action[0];
    const kicker = h('div', { class: 'kicker' }, icon(KICKER[ctx.kind]).firstChild, { form: 'Application', thread: 'Message', list: 'Jobs', posting: 'Posting', bubble: 'Message', idle: 'Idle' }[ctx.kind]);
    return h('div', { id: 'lead', class: `lead ${ctx.kind}` }, kicker,
      h('h2', { textContent: ctx.heading }),
      ctx.detail ? h('div', { class: 'detail', textContent: ctx.detail }) : null,
      WHY[ctx.kind] ? h('div', { class: 'why', textContent: WHY[ctx.kind] }) : null,
      ctx.kind === 'idle' ? pip('waving', 112) : null, // nothing to do on this page: the empty state is Pip's
      oldList ? h('div', { id: 'list-old', class: 'why', textContent: `This jobwatch is too old to read ${JW.LIST_SITES[ctx.list]} lists. Update jobwatch (pip install -U jobwatch), then reopen this panel.` }) : null,
      offered ? h('button', { id: 'lead-go', class: 'go', textContent: label, onclick: action[1], disabled: ctx.primary === 'import-list' && importing }) : null,
      ctx.kind === 'list' && features.includes('import-list') && !oldList ? listOptions(ctx.list) : null,
      importing ? h('div', { id: 'import-busy', class: 'busy', textContent: JW.IMPORT_RUNNING }) : null);
  }

  /** The view when nothing has been read: a note (what just happened), the lead card for this tab, then every action as a tile. */
  async function home(message) {
    const mine = ++homeToken;
    const tab = await myTab().catch(() => null);
    const ctx = JW.pageContext(tab && tab.url, tab && tab.title);
    const imports = ctx.kind === 'list' && features.includes('import-list') && tab ? await send({ type: 'importState' }) : null;
    const importing = imports ? JW.importOnTab(imports.running, tab.id) : false;
    const s = await chrome.storage.local.get('passiveSeen');
    const seen = Object.keys(s.passiveSeen || {}).length;
    if (busy || mine !== homeToken) return; // the person pressed something, or the page changed again, while this was reading the page
    // jobwatch is still on this tab's list (or on the jobs seen while browsing), or ended while nobody looked
    const run = ((imports && imports.runs) || []).find((r) => r.tabId === tab.id || r.passive);
    if (run) return follow(run);
    const cards = [leadCard(ctx, tab, importing), ...tileGroups(ctx, tab, seen, importing),
      features.includes('auto-read') ? autoReadCard() : null];
    const said = !message ? null : message === wentWrong
      ? h('div', { class: 'msg oops' }, pip('worried', 54), h('span', { textContent: message })) : h('div', { class: 'msg', textContent: message });
    view(h('div', { class: 'scroll' }, h('div', { class: 'empty home' }, said, cards)));
    homeShown = message || '';
  }

  function idle(text) {
    state = null;
    replyState = null;
    resultState = null;
    idleText = text;
    $('where').textContent = '';
    if (!ready) {
      homeShown = null;
      view(h('div', { class: 'empty' }, pip('dozing', 150), h('div', { textContent: 'Nothing to fill from until jobwatch is running.' }),
        h('button', { id: 'recheck', class: 'ghost', textContent: 'Check again', onclick: async () => { if (await checkPairing()) idle(text); } })));
      return;
    }
    home(text === DEFAULT_IDLE ? '' : text);
  }

  function failed(message) {
    wentWrong = message;
    home(message);
  }

  /** What the posting action did, with a link to the job on jobwatch's page. */
  function posted(r) {
    $('where').textContent = `${r.title} at ${r.company}`;
    view(h('div', { class: 'empty done' }, pip('celebrating', 160), h('div', { class: 'msg good', textContent: r.said + '.' }),
      h('a', { class: 'go linkbtn', href: r.link, target: '_blank', rel: 'noopener', textContent: 'See it in jobwatch' }),
      h('div', { class: 'msg small', textContent: r.has_text ? '' : 'Press Apply on the company\'s site, then use "Save this posting to jobwatch" on its page.' })));
  }

  /**
   * A drafted reply: where it was written (on this Mac, or by a cloud model the person chose), jobwatch's warnings, the
   * draft in a box that can be edited, and the "check this" notes. "Put in the message box" fills LinkedIn's box and
   * stops there: nothing here presses Send.
   */
  function replied(r) {
    replyState = r;
    $('where').textContent = r.sender ? `Reply to ${r.sender}` : 'Reply';
    const cloud = r.local === false;
    const model = r.model || 'a cloud model';
    const pill = cloud
      ? h('div', { id: 'reply-where', class: 'pill cloud', textContent: r.drafted ? `This thread was sent to ${model}, off this Mac.` : `Replies are set to use ${model}, off this Mac.` })
      : h('div', { id: 'reply-where', class: 'pill local', textContent: r.drafted ? `Written on this Mac by ${model}. The thread did not leave it.` : 'Nothing was sent off this Mac.' });
    const box = h('textarea', { id: 'reply-text', class: 'val', rows: 9, value: r.reply || '' });
    const replace = h('button', { id: 'reply-replace', class: 'ghost', textContent: 'Replace what is in the box', hidden: true, onclick: () => putInBox(box, replace, true) });
    const put = h('button', { id: 'reply-fill', class: 'go', textContent: 'Put in the message box', onclick: () => putInBox(box, replace, false) });
    const copy = h('button', { id: 'reply-copy', class: 'ghost', textContent: 'Copy', onclick: () => navigator.clipboard.writeText(box.value).then(() => toast('Copied.', true), () => toast("Couldn't copy. Select the text and copy it.", false)) });
    view(
      h('div', { class: 'scroll' },
        h('div', { class: 'rows' },
          pill,
          (r.warnings || []).map((w) => h('div', { class: 'row warnrow', textContent: w })),
          r.drafted ? h('div', { class: 'row' }, h('div', { class: 'q', textContent: 'Draft' }), box) : null,
          (r.notes || []).length ? h('div', { class: 'row' }, h('div', { class: 'q', textContent: 'Check this before you send' }),
            h('ul', { class: 'checks' }, r.notes.map((n) => h('li', { textContent: n })))) : null,
          r.drafted ? h('div', { class: 'meta', textContent: `Read from ${r.count} message${r.count === 1 ? '' : 's'} in the open conversation. jobwatch never presses Send: you do.` }) : null)),
      h('footer', {}, h('span', { class: 'count', textContent: r.drafted ? 'Edit it, then put it in the box.' : r.waiting ? 'Waiting on them.' : 'No draft for this one.' }),
        r.waiting ? h('button', { id: 'reply-followup', class: 'go', textContent: 'Draft a follow-up', onclick: () => draftReply(true) }) : null,
        h('button', { id: 'reply-again', class: 'ghost', textContent: 'Draft again', onclick: () => draftReply(!!r.followup) }),
        r.drafted ? [copy, replace, put] : null));
  }

  async function putInBox(box, replaceButton, replace) {
    const text = box.value.trim();
    if (!text) return toast('The draft is empty.', false);
    const r = await send({ type: 'fillReply', tabId, text, fingerprint: replyState && replyState.fingerprint, replace });
    if (!r.ok) return toast(r.error, false);
    if (r.filled) return toast('In the message box. Read it, then press Send yourself.', true);
    if (r.reason === 'has-text') replaceButton.hidden = false;
    toast(r.reason === 'has-text' ? 'The message box already has text. Replace it, or copy the draft instead.' : r.error, false);
  }

  /** Which job the answer is for, said once at the top: its name, and how jobwatch told it when that was by name only. */
  const jobNote = (r) => (r.matched_by === 'name'
    ? h('div', { id: 'matched-by', class: 'row', textContent: 'jobwatch matched this page to the job by its company and title, not by its address. Check it is the right one.' }) : null);

  /**
   * The ATS check: the score, which resume was read, the keywords a screener would miss (* is one the posting asks for),
   * and what would trip a parser. Offers a tailored resume when the check read the general one. A prompt to look at
   * the resume, never a change to it.
   */
  function atsShown(r) {
    resultState = { kind: 'ats', ...r };
    $('where').textContent = `${r.title} at ${r.company}`;
    const total = r.total ?? r.found.length + r.missing.length;
    const good = r.score != null && r.score >= 70 && !r.checks.length;
    const decide = (r.missing || []).filter((m) => ['supported', 'judged', 'ask'].includes(m.sort)).length;
    const kws = (list) => h('div', { class: 'kws' }, list.map((m) => h('span', { class: `kw${m.kind === 'must' ? ' must' : ''}`, title: `${m.count}x in the posting`, textContent: m.term + (m.kind === 'must' ? ' *' : '') })));
    view(
      h('div', { class: 'scroll' },
        h('div', { class: 'rows' },
          h('div', { id: 'ats-score', class: `pill${good ? '' : ' cloud'}`, textContent: r.score == null ? 'The posting names no keywords to check.' : `${r.found_n ?? r.found.length} of ${total} real keywords in the resume` }),
          jobNote(r),
          h('div', { class: 'row' }, h('div', { class: 'q', textContent: 'Resume checked' }),
            h('div', { id: 'ats-file', class: 'meta', textContent: `${r.file}${r.tailored ? ', tailored for this job' : ", your general resume (not tailored for this job)"}` }),
            !r.tailored && r.can_tailor ? h('button', { id: 'ats-tailor', class: 'small', textContent: 'Tailor a resume for this job, then check it', onclick: tailorThenCheck }) : null),
          r.missing.length ? h('div', { class: 'row' }, h('div', { class: 'q', textContent: "What a screener would miss" }), kws(r.missing),
            h('div', { class: 'meta', textContent: "* is asked for in the posting. Add a keyword only where it is true of you." +
              (decide ? ` ${decide} to decide on: open the job's Keyword pass in jobwatch to add the ones your facts show.` : '') })) : null,
          r.found.length ? h('div', { class: 'row' }, h('div', { class: 'q', textContent: 'Found in the resume' }), kws(r.found)) : null,
          r.checks.length ? h('div', { class: 'row' }, h('div', { class: 'q', textContent: 'How a parser reads it' }),
            h('ul', { class: 'checks' }, r.checks.map((c) => h('li', { textContent: c })))) : null,
          h('div', { class: 'meta', textContent: 'Checked by jobwatch on this computer, with no model. Nothing was changed.' }))),
      h('footer', {}, h('span', { class: 'count', textContent: r.missing.length ? `${r.missing.length} missing` : 'Nothing missing.' }),
        h('button', { id: 'ats-again', class: 'ghost', textContent: 'Check again', onclick: checkAts })));
  }

  /**
   * A drafted cover letter: where it was written (on this Mac, or by a cloud model the person chose), jobwatch's warnings,
   * the letter in a box that can be edited, a tone to draft again in, and, when the form has a cover letter box, a button
   * that puts it there. That button never presses Submit; it fills an empty box, and replaces text only when asked.
   */
  function coverShown(r, tone, emphasis) {
    resultState = { kind: 'cover', ...r };
    $('where').textContent = `${r.title} at ${r.company}`;
    const box = r.box || {};
    const model = r.model || 'a cloud model';
    const pill = r.local === false
      ? h('div', { id: 'cover-where', class: 'pill cloud', textContent: r.drafted ? `This letter was written by ${model}, off this Mac.` : `Drafts are set to use ${model}, off this Mac.` })
      : h('div', { id: 'cover-where', class: 'pill local', textContent: r.drafted ? `Written on this Mac by ${model}. Nothing left it.` : 'Nothing was sent off this Mac.' });
    const text = h('textarea', { id: 'cover-text', class: 'val', rows: 12, value: r.letter || '' });
    const toneBox = h('select', { id: 'cover-tone', title: 'Tone for the next draft' },
      ['direct', 'warm', 'formal', 'concise'].map((t) => h('option', { value: t, selected: t === (tone || r.tone || 'direct'), textContent: t[0].toUpperCase() + t.slice(1) })));
    const lean = h('input', { id: 'cover-emphasis', type: 'text', class: 'val', maxLength: 300, placeholder: 'Lean on... (optional)', value: emphasis || r.emphasis || '' });
    const replace = h('button', { id: 'cover-replace', class: 'ghost', textContent: 'Replace what is in the box', hidden: true, onclick: () => putCover(text, replace, true) });
    const put = box.found ? h('button', { id: 'cover-fill', class: 'go', textContent: 'Fill the cover letter box', onclick: () => putCover(text, replace, false) }) : null;
    const canPdf = features.includes('cover-pdf');
    const attach = box.file && canPdf ? h('button', { id: 'cover-attach', class: 'go', textContent: 'Attach as a PDF', title: 'jobwatch makes a PDF of this letter with your resume letterhead and attaches it to the form', onclick: () => attachCover(text, attach) }) : null;
    const copy = h('button', { id: 'cover-copy', class: 'ghost', textContent: 'Copy', onclick: () => navigator.clipboard.writeText(text.value).then(() => toast('Copied.', true), () => toast("Couldn't copy. Select the text and copy it.", false)) });
    const where = box.found ? (box.filled ? 'The form has a cover letter box with text in it already: it is left alone unless you replace it.' : 'The form has a cover letter box. It is filled only when you press the button.')
      : box.file && !canPdf ? 'This form takes the cover letter as a file, and jobwatch on this Mac needs updating (pip install -U jobwatch) to make the PDF. Copy the letter and attach it yourself.'
      : box.file ? 'This form takes the cover letter as a file. Edit the letter, then press Attach as a PDF: it is made with your resume letterhead and attached, and you read it before you submit.'
        : box.unreadable ? "This page can't be read for a cover letter box. Copy the letter instead." : 'No cover letter box on this page. Copy the letter instead.';
    view(
      h('div', { class: 'scroll' },
        h('div', { class: 'rows' },
          pill,
          jobNote(r),
          (r.warnings || []).map((w) => h('div', { class: 'row warnrow', textContent: w })),
          r.drafted ? h('div', { class: 'row' }, h('div', { class: 'q', textContent: 'Draft' }), text,
            h('div', { class: 'meta', textContent: `Saved with the job as version ${r.version || 1} (${r.tone}). A draft: edit it here, edits are not saved. Read it, then submit the form yourself.` })) : null,
          r.drafted ? h('div', { id: 'cover-box', class: 'meta', textContent: where }) : null,
          h('div', { class: 'row' }, h('div', { class: 'q', textContent: 'Draft again' }), toneBox, lean))),
      h('footer', {}, h('span', { class: 'count', textContent: r.drafted ? 'Edit it, then use it.' : 'No draft for this one.' }),
        state ? h('button', { id: 'cover-back', class: 'ghost', textContent: 'Back to the form', title: 'Back to the list of fields to fill', onclick: () => render() }) : null,
        h('button', { id: 'cover-again', class: 'ghost', textContent: 'Draft again', onclick: () => draftCover(toneBox.value, lean.value) }),
        r.drafted ? [copy, replace, put, attach] : null));
  }

  /** The letter as a PDF in the form's cover letter file box (jobwatch makes it with resume-kit): a minute at most. */
  async function attachCover(text, button) {
    const letter = text.value.trim();
    if (!letter) return toast('The letter is empty.', false);
    button.disabled = true;
    button.textContent = 'Making the PDF...';
    const r = await send({ type: 'fillCoverFile', tabId, text: letter });
    button.disabled = false;
    button.textContent = 'Attach as a PDF';
    if (!r.ok) return toast(r.error, false);
    if (r.attached) return toast(`Attached ${r.name}. Open it, read it, then submit the form yourself.`, true);
    toast(r.reason === 'has-file' ? 'The cover letter box already has a file. Remove it on the form, then try again.' : r.error || "Couldn't attach the letter. Copy it instead.", false);
  }

  async function putCover(text, replaceButton, replace) {
    const letter = text.value.trim();
    if (!letter) return toast('The letter is empty.', false);
    const r = await send({ type: 'fillCover', tabId, text: letter, replace });
    if (!r.ok) return toast(r.error, false);
    if (r.filled) return toast('In the cover letter box. Read it, then submit the form yourself.', true);
    if (r.reason === 'has-text') replaceButton.hidden = false;
    toast(r.reason === 'has-text' ? 'The cover letter box already has text. Replace it, or copy the letter instead.' : r.error || "Couldn't fill the box. Copy the letter instead.", false);
  }

  async function onTab(none) {
    if (!tabId) {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      tabId = tab && tab.id;
    }
    return tabId || failed(none);
  }

  async function checkAts() {
    if (busy || !(await onTab('No tab to read. Open the job\'s page and try again.'))) return;
    busy = true;
    const readId = tabId;
    showWorking('Checking the resume against the posting...');
    const r = await send({ type: 'ats', tabId: readId });
    busy = false;
    if (readId !== tabId) return;
    if (!r.ok) return failed(r.error);
    atsShown(r);
  }

  /** The ATS check's button for a general resume: tailor one for this job (a minute or two), then check that one. */
  async function tailorThenCheck() {
    if (busy) return;
    busy = true;
    const readId = tabId;
    showWorking('Tailoring a resume for this job...', h('div', { class: 'msg small', textContent: 'A minute or two.' }));
    const made = await send({ type: 'tailor', tabId: readId });
    const r = made.ok ? await send({ type: 'ats', tabId: readId }) : made;
    busy = false;
    if (readId !== tabId) return;
    if (!r.ok) return failed(r.error);
    atsShown(r);
    if (!made.checked) toast(`Tailored, but check it in jobwatch first: ${(made.problems || [])[0] || "resume-kit's checks didn't pass"}`, false);
  }

  async function draftCover(tone, emphasis) {
    if (busy || !(await onTab("No tab to read. Open the job's page and try again."))) return;
    busy = true;
    resultState = null;
    const readId = tabId;
    showWorking('Drafting a cover letter for this job...', h('div', { class: 'msg small', textContent: 'A local model can take a minute.' }));
    const r = await send({ type: 'cover', tabId: readId, tone, emphasis });
    busy = false;
    if (readId !== tabId) return;
    if (!r.ok) return failed(r.error);
    coverShown(r, tone, emphasis);
  }

  /** LinkedIn's Apply button was pressed: the company's site opens in a new tab, and jobwatch follows it there. */
  function opened() {
    view(h('div', { class: 'empty' }, pip('eager', 150), h('div', { class: 'msg good', textContent: "Opening the company's posting in a new tab." }),
      h('div', { class: 'msg small', textContent: 'jobwatch fills the job in when that page has loaded, if it is a job site it can read. If not, use "Save this posting to jobwatch" on that page.' })));
  }

  const pick = (item) => {
    if (!item.options.length || !item.value) return '';
    const i = JW.optionIndex(item.value, item.options);
    return i < 0 ? null : item.options[i];
  };

  // The review: Fill this application fills every sure answer as soon as it has read the form (Fill, for any chosen
  // after). Answers that may not fit wait for Use (or an edit), fields with no answer sit folded under "Need you" (typing
  // in one includes it), and any row can be skipped and brought back. Drafted answers go straight into the form,
  // marked there for the person to check.
  const TIERS = {
    ready: ['Ready to fill', 'Your sure answers: filled when you press Fill this application, or Fill for any added after.'],
    drafted: ['Suggested: check them on the form', 'Drafted by jobwatch and put in the form, each marked ✓ From you (green: a line of yours backs it) or ! Check (orange: none does). Change any on the page; its Undo empties the field.'],
    check: ['Check these', 'Not filled unless you press Use or edit the answer.'],
    need: ['Need you', 'No answer in jobwatch. Type one and it is filled with the rest.'],
    left: ['Left as they are', 'The page has these already, or they stay empty. Nothing here is changed unless you press Use ours.'],
  };

  const CHECK = { green: '✓ From you',amber: '! Check' }; // the words on the form's tags (page.js TONES)

  function resultLine(item) {
    if (!item.result || (!item.result.ok && JW.holdsValue(item))) return null;
    const done = item.result.already ? 'Already on the page' : item.onPage ? `In the form, marked "${CHECK[JW.markTone(item)]}"` : item.seen ? 'In the form: you checked it' : 'Filled';
    return h('div', { class: `meta ${item.result.ok ? 'good' : 'bad'}`, textContent: item.result.ok ? `${done}${item.result.picked ? `: ${item.result.picked}` : ''}` : item.result.error });
  }

  /** Put a row back in place after a press, so the list keeps its scroll and nothing else moves. */
  function redraw(item) {
    const old = document.querySelector(`[data-row="${CSS.escape(item.id)}"]`);
    if (old) old.replaceWith(row(item));
    count();
  }

  /** What a file row says: the cover letter's way in (a button when this jobwatch and job allow it, else why not), an
   * unlabeled upload left alone, else the person's own to attach. */
  function fileNote(item) {
    if (item.source === 'cert') return h('div', { class: 'meta', textContent: `Fill uploads ${item.value}, the certificate file registered in your profile (jobwatch certs).` });
    if (item.resumeField) return h('div', { class: 'meta', textContent: 'Attach this file yourself.' });
    if (!String(item.question || '').trim()) return h('div', { class: 'meta', textContent: "Not needed: an upload with no label (the page's own autofill box), left alone." });
    if (!JW.coverField([{ ...item, hint: '' }])) return h('div', { class: 'meta', textContent: 'Attach this file yourself.' });
    if (!features.includes('cover')) return h('div', { class: 'meta warnline', textContent: 'jobwatch on this Mac needs updating to draft a cover letter. Update it (pip install -U jobwatch), or attach one yourself.' });
    if (!state || !state.job) return h('div', { class: 'meta warnline', textContent: "No matching job in jobwatch, so no letter can be drafted. Save this posting to jobwatch first, or attach one yourself." });
    if (item.aiRule || (state && state.noAi)) return h('div', { class: 'meta warnline', textContent: 'Write this letter yourself and attach it: the form rules out an AI-written one.' });
    return h('div', { class: 'acts' }, h('button', { id: 'row-cover', class: 'small go', textContent: 'Draft the cover letter', title: 'jobwatch drafts it, you edit it, then Attach as a PDF puts it in this box', onclick: () => draftCover() }));
  }

  /** A radio or checkbox group's own choices, to pick one or several. */
  function choices(item) {
    const many = item.kind === 'checkboxes';
    const on = new Set(JW.pickedOptions(item.value, item.options, many));
    return h('fieldset', { class: 'choices', disabled: !!item.skipped, 'aria-label': item.question || 'Answer' },
      h('div', { class: 'meta', textContent: many ? 'Pick all that apply' : 'Pick one' }),
      item.options.map((o, i) => h('label', {},
        h('input', { type: many ? 'checkbox' : 'radio', name: `pick-${item.id}`, value: o, checked: on.has(i) }),
        h('span', { textContent: o }))));
  }

  function row(item, i = 0) {
    const t = item.tier;
    const long = item.kind === 'textarea' || item.value.length > 70;
    // a Yes / No pair (kind 'buttons') is picked like any other group, never typed into a free-text box
    const listed = (item.kind === 'radio' || item.kind === 'checkboxes' || item.kind === 'buttons') && item.options.length > 0;
    const edit = listed ? choices(item) : h(long ? 'textarea' : 'input', { class: 'val', value: item.value, rows: long && item.source === 'draft' ? 8 : 3, disabled: !!item.skipped,
      placeholder: item.yearOnly ? `MM/${item.yearOnly}` : item.kind === 'date' ? 'MM/YYYY' : 'Type an answer', 'aria-label': item.question || 'Answer' });
    const meta = h('div', { class: 'meta' });
    const will = h('span', { class: 'will' });
    const refresh = () => {
      const p = pick(item);
      meta.className = `meta${p === null ? ' bad' : ''}`;
      if (listed) meta.className = 'meta';
      meta.textContent = listed ? '' : p === null ? 'No option on the page reads like this.'
        : p ? `Will pick: ${p}` : item.kind === 'combobox' && item.value ? `Will pick the option that reads "${item.value}"` : '';
      if ((JW.holdsValue(item) || item.onPage) && !item.skipped) { meta.className = 'meta'; meta.textContent = ''; }
      will.textContent = item.skipped ? 'Skipped' : item.byHand && !JW.willFill(item) ? 'Answered on the page' :item.onPage ? 'Suggested' : item.seen ? 'Checked' : JW.holdsValue(item) || (item.result && item.result.ok) ? 'Filled' : JW.willFill(item) ? 'Will fill' : '';
    };
    edit.addEventListener('input', () => {
      item.value = listed ? [...edit.querySelectorAll('input:checked')].map((b) => b.value).join('\n') : edit.value;
      // changed here, it is the person's own answer: the page's mark goes, and Fill puts this in
      item.mine = true;
      if (item.onPage) { item.onPage = false; send({ type: 'unmark', tabId, id: item.id }); drawSummary(); }
      item.result = null;
      if (t !== 'ready') item.accepted = !!item.value.trim(); // typing or picking an answer is choosing it
      if (item.kind !== 'file') keepWritten(item, item.value);
      refresh();
      count();
    });
    refresh();
    const actions = [];
    if (item.skipped) {
      actions.push(h('button', { class: 'link', textContent: 'Undo', title: 'Fill this one again', onclick: () => { item.skipped = false; redraw(item); } }));
    } else {
      if (item.onPage) actions.push(h('button', { class: 'small', textContent: 'Show on the form', onclick: () => reveal(item) }));
      if ((t === 'check' || t === 'drafted' || t === 'left') && item.value && !item.onPage && !item.seen) {
        actions.push(h('button', { class: `small use${item.accepted ? ' on' : ''}`, textContent: item.accepted ? 'Using it · Undo' : t === 'left' ? 'Use ours' : 'Use',
          title: item.accepted ? "Don't fill this one" : 'Fill this answer with the rest', onclick: () => { item.accepted = !item.accepted; redraw(item); } }));
      }
      if (!item.key && !item.legal && !item.noDraft && (item.kind === 'text' || item.kind === 'textarea') && t !== 'ready' && !item.drafting) {
        actions.push(h('button', { class: 'small', textContent: item.source === 'draft' ? 'Draft again' : 'Draft with jobwatch', onclick: (e) => draft(item, e.currentTarget) }));
      }
      if (t !== 'left' && item.kind !== 'file') actions.push(h('button', { class: 'link skip', textContent: 'Skip', title: "Don't fill this one", onclick: () => { item.skipped = true; redraw(item); } }));
    }
    const m = item.matched;
    const tone = item.onPage || t === 'drafted' ? ` tone-${JW.markTone(item)}` : '';
    return h('div', { class: `row t-${t}${tone}${item.skipped ? ' skipped' : ''}`, 'data-row': item.id, style: `animation-delay:${Math.min(i, 12) * 25}ms` },
      h('div', { class: 'top' }, h('div', { class: 'q', textContent: (item.question || '(no label)') + (item.required ? ' *' : '') }), will),
      h('span', { class: `badge ${item.source}`, textContent: SOURCE[item.source] }),
      item.filled ? h('div', { class: 'meta', textContent: `On the page now${item.current ? `: ${item.current.slice(0, 60)}` : ''}` }) : null,
      item.kind === 'file' ? fileNote(item) : edit,
      item.drafting ? h('div', { class: 'meta working drafting', role: 'status' }, h('span', { class: 'spinner', 'aria-hidden': 'true' }),
        h('span', { textContent: item.drafting.since ? 'Drafting...' : 'Next to be drafted' }),
        item.drafting.since ? h('span', { class: 'elapsed', 'data-since': String(item.drafting.since), textContent: JW.elapsedLabel((Date.now() - item.drafting.since) / 1000) }) : null) : null,
      item.entry || item.edu ? h('div', { class: 'meta', textContent: `${item.edu ? 'Education' : 'Work experience'} ${item.entry || item.edu}${item.note ? `: ${item.note}` : ', from your profile'}` }) : null,
      item.why ? h('div', { class: 'meta why', textContent: item.why }) : null,
      item.fact && item.source === 'draft' ? h('div', { class: 'meta fact', textContent: `Based on: ${item.fact}` }) : null,
      item.draftError ? h('div', { class: 'meta bad', textContent: item.draftError }) : null,
      item.earlier && !item.value ? h('div', { class: 'meta earlier', title: item.earlier.answer,
        textContent: `From your application to ${item.earlier.company || 'another company'}${item.earlier.title ? ` (${item.earlier.title})` : ''}: "${item.earlier.answer}". Never pasted as it is: a draft rewrites from it, or write your own.` }) : null,
      aiLines(item),
      item.postingNote ? h('div', { class: 'meta warnline own', textContent: item.postingNote }) : null,
      (item.legal || item.typeahead) && item.note && !item.entry && !item.edu ?h('div', { class: 'meta why legal', textContent: item.note }) : null,
      m && !item.why ? h('div', { class: 'meta', textContent: `From your answer to "${m.question}"${[m.company, m.title, m.applied_at].some(Boolean) ? ` (${[m.company, m.title, m.applied_at].filter(Boolean).join(', ')})` : ''}.` }) : null,
      meta,
      resultLine(item),
      actions.length ? h('div', { class: 'acts' }, actions) : null);
  }

  // --- the resume: the job's own (a tailored one is always preferred), built now when there's none --------------------

  const resumeItem = () => state && state.items.find((it) => it.resumeField);

  /** The resume card: which file goes in, how sure it is, its ATS keywords and resume score, and Open, swap and remove. */
  function resumeCard() {
    const item = resumeItem();
    const res = state.res || {};
    const r = state.resume;
    const label = JW.resumeLabel(r, item.which, res.why);
    const building = res.build === 'running';
    // a failed build, or no job description to tailor from: nothing went in, and the card's buttons say what can
    const stuck = (res.build === 'failed' || res.build === 'notext') && !(item.result && item.result.ok);
    const untracked = !state.job && state.kitReady && item.hold && !res.build;
    const tag = building ? ['building', 'Building...'] : stuck ? ['none', 'None'] : { tailored: ['tailored', 'Tailored'], auto: ['auto', 'Auto draft'], general: ['general', 'General'], none: ['none', 'None'] }[label.tag];
    const fileName = item.value;
    const acts = [];
    if (fileName && !building) acts.push(h('button', { id: 'resume-open', class: 'small', textContent: 'Open', title: `Open ${fileName} to read it before you submit`, onclick: (e) => openResume(e.currentTarget) }));
    if (r && r.tailored && r.general && !building) {
      acts.push(item.which === 'general'
        ? h('button', { id: 'resume-swap', class: 'small', textContent: `Use the ${r.auto_draft ? 'auto draft' : 'tailored one'}`, onclick: () => swapResume('kept') })
        : h('button', { id: 'resume-swap', class: 'small', textContent: 'Use general resume', onclick: () => swapResume('general') }));
    }
    if (stuck) {
      acts.push(res.build === 'failed'
        ? h('button', { id: 'resume-retry', class: 'small go', textContent: 'Try again', onclick: () => buildResume() })
        : h('button', { id: 'resume-add-posting', class: 'small', textContent: 'Add the posting', title: 'Add this job to jobwatch, to paste its posting there', onclick: (e) => addPosting(e.currentTarget) }));
      if (r) acts.push(h('button', { id: 'resume-general', class: 'small', textContent: 'Attach general resume', onclick: () => attachGeneral() }));
    } else if (untracked) {
      acts.push(h('button', { id: 'resume-build', class: 'small', textContent: 'Save the posting and tailor one', onclick: () => { state.pressed = true; trackThenBuild(); } }));
    } else if (state.canTailor && !(r && r.tailored) && !building) acts.push(h('button', { id: 'resume-build', class: 'small', textContent: 'Tailor one now', onclick: () => buildResume() }));
    // an auto draft isn't attached until you say so: approve its headline and summary in jobwatch, or attach it anyway
    const held = label.tag === 'auto' && item.which !== 'general' && !item.checked;
    if (stuck || untracked || item.listed) { /* its buttons are above, or the page has this very file: nothing to attach */ } else if (item.value && !building && (item.filled || held) && !(item.result && item.result.ok)) {
      const words = item.filled ? ['Attaching ours · Undo', 'Attach ours instead'] : ['Attaching it · Undo', 'Attach it anyway'];
      acts.push(h('button', { id: 'resume-use', class: `small use${item.accepted ? ' on' : ''}`, textContent: words[item.accepted ? 0 : 1],
        onclick: () => { item.accepted = !item.accepted; drawResume(); count(); } }));
    } else if (item.value && !building) {
      acts.push(item.result && item.result.ok
        ? h('button', { id: 'resume-remove', class: 'link', textContent: 'Remove from the form', onclick: (e) => removeResume(e.currentTarget) })
        : item.skipped
          ? h('button', { id: 'resume-undo', class: 'link', textContent: 'Undo', onclick: () => { item.skipped = false; drawResume(); count(); } })
          : h('button', { id: 'resume-skip', class: 'link', textContent: "Don't attach", onclick: () => { item.skipped = true; drawResume(); count(); } }));
    }
    const ats = res.ats;
    const atsMissing = ats && !ats.error && (ats.missing || []).slice(0, 6).map((m) => m.term);
    const scored = res.score;
    return h('div', { id: 'resume-card', class: `rcard compact ${tag[0]}` },
      h('div', { class: 'top' }, h('div', { class: 'q', textContent: item.question || 'Resume' }),
        h('span', { id: 'resume-tag', class: `tag ${tag[0]}`, textContent: tag[1] })),
      building ? h('div', { id: 'resume-building', class: 'meta working', title: 'resume-kit drafts it, checks every fact, then builds the PDF: a minute or two. Fill the rest meanwhile; Fill attaches it once it is ready.' },
        h('span', { class: 'spinner', 'aria-hidden': 'true' }),
        h('span', { textContent: res.saving ? 'Saving the posting to jobwatch, then building a resume for this job ' : 'Building a resume for this job from your confirmed facts (a minute or two) ' }),
        h('span', { class: 'elapsed', 'data-since': String(res.started || Date.now()), textContent: JW.elapsedLabel((Date.now() - (res.started || Date.now())) / 1000) })) : null,
      res.build === 'failed' ? h('div', { id: 'resume-failed', class: 'meta bad', textContent: `Couldn't build a tailored resume: ${res.error}. Nothing is attached.` }) : null,
      res.build === 'notext' ? h('div', { id: 'resume-notext', class: 'meta bad', textContent: `No resume attached: ${res.error || 'this page and its posting link show no job description to tailor one from'}.` }) : null,
      !building && !stuck && fileName ? h('div', { id: 'resume-file', class: 'file', textContent: fileName }) : null,
      !building && !stuck ? h('div', { id: 'resume-label', class: `meta${label.tag === 'tailored' ? '' : ' warnline'}`, textContent: label.text }) : null,
      res.flag ? h('div', { class: 'meta warnline', textContent: `resume-kit flagged it: ${res.flag}` }) : null,
      ats && item.which !== 'general' && !building ? h('div', { id: 'resume-ats', class: `meta${ats.error ? ' bad' : ''}`, textContent: ats.error ? `ATS check: ${ats.error}`
        : ats.score == null ? 'ATS check: the posting names no keywords.' : `Keywords: ${ats.found_n ?? ats.found.length} of ${ats.total ?? ats.found.length + ats.missing.length} in the resume${atsMissing.length ? `. Missing: ${atsMissing.join(', ')}` : ''}` }) : null,
      scored && item.which !== 'general' && !building ? h('div', { id: 'resume-score', class: `meta${scored.score ? ' good' : scored.running ? ' working' : ' warnline'}`, 'data-score': '1' },
        scored.running ? h('span', { class: 'spinner', 'aria-hidden': 'true' }) : null, h('span', { class: 'sline', textContent: JW.scoreLine(scored, Date.now()) })) : null,
      item.listed ? h('div', { id: 'resume-listed', class: 'meta', textContent: `Already on the page: ${item.listed}` })
        : item.filled ? h('div', { class: 'meta', textContent: `The form has ${item.current || 'a file'} attached already: left as it is unless you attach ours.` }) : null,
      item.skipped ? h('div', { class: 'meta', textContent: 'Not attached: skipped.' }) : null,
      resultLine(item),
      acts.length ? h('div', { class: 'acts' }, acts) : null);
  }

  function drawResume() {
    const old = $('resume-card');
    if (old && resumeItem()) old.replaceWith(resumeCard());
  }

  /** After a scan: a tailored resume kept for the job is used (a hand-prepared one is never rebuilt); with none, one is
   * built now when jobwatch tracks the job and resume-kit is set up. A job jobwatch doesn't track is saved to it first,
   * on a press of Fill this application (`press`); read by itself, the resume waits for Fill. Only with resume-kit not
   * set up (or an older jobwatch that doesn't say) does the general resume go in, labeled so. */
  function settleResume(press) {
    const item = resumeItem();
    if (!item) return;
    const r = state.resume;
    state.res = { build: null };
    item.which = 'kept';
    if (r && r.tailored) return resumeChecks();
    if (state.canTailor) return buildResume();
    if (!state.job && state.kitReady) {
      if (press) return trackThenBuild();
      item.hold = true; // Fill saves the posting and builds one; the general resume never goes in meanwhile
      state.res.why = "jobwatch doesn't track this job yet: Fill saves its posting to jobwatch and builds a resume for it";
      return drawResume();
    }
    state.res.why = !state.job ? "jobwatch doesn't track this job, so nothing was tailored (save the posting to jobwatch first)"
      : "resume-kit isn't set up, so nothing was tailored. Set it up in jobwatch's Settings > Applying for a resume tailored to each job";
    drawResume();
  }

  /** Fill this application on a job jobwatch doesn't track, with resume-kit set up: its posting is saved to jobwatch
   * (as a job to apply to), then a resume is built for it and goes in when ready. A page with no job description to
   * tailor from saves nothing: the card says so, with Attach general resume and Add the posting. */
  async function trackThenBuild() {
    const item = resumeItem();
    const mine = state;
    Object.assign(mine.res, { build: 'running', saving: true, started: Date.now(), error: '' });
    item.hold = true;
    drawResume();
    count();
    const r = await send({ type: 'track', tabId });
    if (state !== mine) return;
    mine.res.saving = false;
    if (!r.ok) {
      item.hold = false;
      Object.assign(item, { which: 'general', checked: false, accepted: false });
      Object.assign(mine.res, { build: 'notext', error: r.error || '' });
      drawResume();
      return count();
    }
    Object.assign(mine, { job: { title: r.title, company: r.company }, canTailor: true });
    return buildResume();
  }

  async function buildResume() {
    const item = resumeItem();
    const mine = state;
    Object.assign(mine.res, { build: 'running', started: mine.res.started && mine.res.build === 'running' ? mine.res.started : Date.now(), error: '', flag: '', ats: null, score: null, why: '' });
    item.hold = true; // not attached while it builds
    drawResume();
    count();
    const r = await send({ type: 'tailor', tabId });
    if (state !== mine) return; // the page changed meanwhile
    item.hold = false;
    if (r.ok && r.resume) {
      state.resume = r.resume;
      Object.assign(item, { source: 'resume', value: r.resume.name, which: 'kept', checked: !item.filled && !r.resume.auto_draft, result: null });
      Object.assign(state.res, { build: 'done', flag: r.checked ? '' : ((r.problems || [])[0] || "its checks didn't pass: review it in jobwatch") });
      drawResume();
      count();
      attachPressed(item);
      return resumeChecks();
    }
    // nothing goes in: the card says why, with Try again and Attach general resume
    Object.assign(state.res, { build: 'failed', error: r.error || 'resume-kit gave no file' });
    Object.assign(item, { which: 'general', checked: false, accepted: false });
    drawResume();
    count();
  }

  /** Attach general resume, pressed on the card after a failed build or on a page with no job description. */
  function attachGeneral() {
    const item = resumeItem();
    Object.assign(item, { which: 'general', checked: true, accepted: true, skipped: false, result: null });
    state.res.why = state.res.build === 'failed' ? 'building a tailored one failed, so you chose this one' : 'no job description to tailor from, so you chose this one';
    Object.assign(state.res, { build: null, error: '' });
    drawResume();
    count();
    state.pressed = true;
    attachPressed(item);
  }

  /** Add the posting, on a page with no job description: the job goes to jobwatch with what the page shows, and
   * jobwatch opens on it so the posting's text can be pasted there. */
  async function addPosting(btn) {
    const done = busyButton(btn, 'Adding...');
    const r = await send({ type: 'track', tabId, any: true });
    done('Add the posting');
    if (!r.ok) return toast(r.error, false);
    toast(`${r.said}. Paste the posting's text in jobwatch, then press Rescan here.`, true);
    window.open(r.link, '_blank', 'noopener');
  }

  /** A resume that was still being built when Fill this application (or Fill) was pressed: that press covered it, so it
   * goes in now, with no second press. One labeled Auto draft still waits for Attach it anyway. */
  function attachPressed(item) {
    if (!state || !JW.willFill(item)) return;
    if (state.filling || busy) state.attachAfter = item; // ready while answers are still going in: it goes in right after
    else if (state.pressed) fill([item]);
  }

  /** The ATS keyword check (instant) and the resume score (started in the background; it can take 10 minutes or more). */
  async function resumeChecks() {
    const mine = state;
    drawResume();
    if (features.includes('ats')) {
      send({ type: 'ats', tabId }).then((a) => { if (state === mine) { state.res.ats = a.ok ? a : { error: a.error }; drawResume(); } });
    }
    if (features.includes('resume-score')) followScore(mine, true);
  }

  async function followScore(mine, start) {
    const s = await send({ type: 'resumeScore', tabId, start });
    if (state !== mine) return;
    state.res.score = s.ok ? s : { error: s.error };
    drawResume();
    if (s.ok && s.running) setTimeout(() => { if (state === mine) followScore(mine, false); }, 15000);
  }

  async function openResume(btn) {
    const item = resumeItem();
    const done = busyButton(btn, 'Opening...');
    const r = await send({ type: 'resumeFile', tabId, general: item.which === 'general' || !(state.resume && state.resume.tailored) });
    done('Open');
    if (!r.ok) return toast(r.error, false);
    const bytes = Uint8Array.from(atob(r.file.b64), (c) => c.charCodeAt(0));
    window.open(URL.createObjectURL(new Blob([bytes], { type: r.file.type || 'application/pdf' })), '_blank');
  }

  function swapResume(which) {
    const item = resumeItem();
    const r = state.resume;
    // the general resume is ready as it is; the kept one waits again while it's an auto draft
    Object.assign(item, { which, value: which === 'general' ? r.general : r.name, result: null, skipped: false,
      checked: !item.filled && !(which === 'kept' && r.auto_draft), accepted: item.filled ? item.accepted : false });
    drawResume();
    count();
    if (item.filled || (item.result && item.result.ok)) toast('Press Fill to attach this one in its place.', true);
  }

  async function removeResume(btn) {
    const item = resumeItem();
    const done = busyButton(btn, 'Removing...');
    const r = await send({ type: 'clearFile', tabId, id: item.id });
    done('Remove from the form');
    if (!r.ok || !r.result.ok) return toast((r.result && r.result.error) || r.error, false);
    Object.assign(item, { result: null, skipped: true });
    drawResume();
    count();
    toast('Taken out of the field. If the page still shows the file, use its own remove button.', true);
  }

  /** Take the person to a row, opening the folded group it sits in. */
  function goTo(item) {
    const el = item === resumeItem() ? $('resume-card') : document.querySelector(`[data-row="${CSS.escape(item.id)}"]`);
    if (!el) return;
    const fold = el.closest('details');
    if (fold) fold.open = true;
    el.scrollIntoView({ block: 'center', behavior: 'smooth' });
    el.classList.remove('flash');
    void el.offsetWidth; // so the highlight runs again on a second press
    el.classList.add('flash');
  }

  /** Show a field on the form itself (scrolled to and flashed), and its row here when the details are open. */
  async function reveal(item) {
    const r = await send({ type: 'reveal', tabId, id: item.id });
    if ($('details') && $('details').open) goTo(item);
    else if (!r.ok || !r.result) { if ($('details')) $('details').open = true; goTo(item); }
  }

  const short = (q) => String(q || '(no label)').replace(/\s+/g, ' ').trim(); // kept short on screen by the CSS (one or two lines)

  /** The required and legal questions the form would go without: each a press away on the form. */
  function drawBlanks() {
    const box = $('blanks');
    if (!box) return;
    const list = JW.leftBlank(state.items);
    const lacking = state.lacking || []; // entries the profile has and the form still lacks after Fill tried to add them
    const n = list.length + lacking.length;
    box.hidden = !n;
    box.replaceChildren(...(n ? [
      h('h3', {}, h('span', { textContent: 'Need you' }), h('span', { class: 'n', textContent: String(n) })),
      h('ul', {}, list.map((it) => h('li', {}, h('button', { class: 'blank', title: `Show on the form: ${it.question || '(no label)'}`, onclick: () => reveal(it) },
        h('span', { class: 'bq', textContent: short(it.question) }),
        h('span', { class: 'why', textContent: [it.required ? 'required' : '', it.legal ? 'legal question' : '', it.ownWords ? 'asks for your own words' : '', it.kind === 'buttons' ? it.options.join(' / ') : ''].filter(Boolean).join(', ') }),
        // why it is yours: what the page refused when Fill tried it, else why a legal one was left (another country, a
        // country jobwatch doesn't know, a setting not set) or why an entry's box has no answer
        it.result && !it.result.ok && it.result.error ? h('span', { class: 'reason', textContent: `Fill tried: ${it.result.error}` })
          : (it.legal || it.typeahead || it.entry || it.edu || it.cert || it.certDoc) && it.note ? h('span', { class: 'reason', textContent: it.note }) : null))),
        lacking.map((m) => h('li', {}, h('div', { class: 'blank' }, h('span', { class: 'bq', textContent: m.question }), h('span', { class: 'reason', textContent: m.error }))))),
    ] : []));
  }

  /** The one line at the top ("7 filled, 6 suggested to check, 2 need you"), the drafting progress or why it stopped, and
   * the suggested answers to check, each a press away on the form. */
  function drawSummary() {
    const box = $('summary');
    if (!box || !state) return;
    // sent: nothing is left to fill or press, whatever is drawn again later (the recorded card says what was kept)
    if (state.sent) {
      box.replaceChildren(h('div', { id: 'summary-line', class: 'sline', textContent: 'This form has been sent. Nothing left to do on it.' }));
      $('waiting')?.remove();
      $('suggest-ask')?.remove();
      if ($('blanks')) $('blanks').hidden = true;
      followFill();
      return;
    }
    const items = state.items;
    const filled = items.filter((it) => it.result && it.result.ok && !it.onPage).length;
    const toFill = items.filter(JW.willFill).length;
    const marked = items.filter((it) => it.onPage);
    const need = JW.leftBlank(items).length + (state.lacking || []).length;
    const adding = state.filling ? 0 : entriesToAdd(state); // entries Fill would add with the page's Add Another
    const untaken = JW.didntTake(items); // tried by Fill, refused by the page: said with why, not only counted as still to fill
    const waiting = items.filter((it) => it.waiting).length;
    const run = state.run;
    const going = run && !run.end;
    const entries = (k) => `${k} entr${k === 1 ? 'y' : 'ies'}`;
    const line = [filled ? `${filled} filled` : '', toFill ? `${toFill} to fill` : '', adding ? `${entries(adding)} to add` : '', marked.length ? `${marked.length} suggested to check` : '',
      waiting ? `${waiting} waiting for you` : '', need ? `${need} need${need === 1 ? 's' : ''} you` : '']
      .filter(Boolean).join(', ');
    // what is left to do, and the card's button for the first of it (none when the next press is Put in form, or the page's own)
    const step = [JW.nextStep({ toFill: toFill + adding, filling: !!state.filling, filled, marked: marked.length, waiting, need, going, next: state.next }),
      toFill || adding || waiting || going ? null : need && JW.leftBlank(state.items).length ? ['Show the first question', () => reveal(JW.leftBlank(state.items)[0])]
        : marked.length ? ['Show the first to check', () => reveal(marked[0])] : null];
    // kept across redraws while it is busy filling, so its seconds keep counting. After Fill this application has
    // filled, it is back only for what that press didn't cover: an answer typed or chosen since, or one the page refused,
    // or entries the profile has that the form still lacks (Fill adds them with the page's Add Another).
    const fillText = toFill ? `Fill ${toFill} answer${toFill === 1 ? '' : 's'}${adding ? ` and add ${entries(adding)}` : ''}` : `Add ${entries(adding)} and fill them`;
    let go = $('fill');
    if (!go || !go.classList.contains('busy')) {
      go = (toFill || adding) && !state.filling ? h('button', { id: 'fill', class: 'go big', textContent: fillText, disabled: busy, onclick: () => fill() })
        : state.filling ? h('div', { id: 'filling', class: 'meta working', role: 'status' }, h('span', { class: 'spinner', 'aria-hidden': 'true' }), h('span', { textContent: state.fillStage && state.fillStage.adding ? 'Adding entries and filling them...' : 'Putting your answers in...' }),
          h('span', { class: 'elapsed', 'data-since': String(state.filling), textContent: JW.elapsedLabel((Date.now() - state.filling) / 1000) })) : null;
    }
    const act = !go && step[1] ? h('button', { id: 'next-act', class: 'go big', textContent: step[1][0], onclick: step[1][1] }) : null;
    box.replaceChildren(...[
      // while Fill runs, never a count that reads as done: what is still going in
      // Rescan beside the headline, a real button (it was a small link at the foot, easy to miss); it stands out once a
      // press left something on the page for the person or the form (an entry, a list) changed under it
      h('div', { class: 'sline-row' },
        h('div', { id: 'summary-line', class: 'sline' }, state.filling ? JWFill.still(state.fillStage || {}) : line || 'Nothing left to fill on this form.'),
        h('button', { id: 'rescan', class: state.pressed && !state.filling && (need || untaken.length || adding) ? 'go small' : 'ghost small', textContent: 'Rescan', disabled: !!state.filling,
          title: 'Read the form again: after the page adds an entry, empties a field or shows new questions, or after you change something there', onclick: () => scan(true) })),
      h('div', { id: 'next', class: 'next' }, h('b', { textContent: 'Next: ' }), step[0]),
      go || act,
      state.noAi ? h('div', { id: 'no-ai', class: 'meta warnline', textContent: 'This form says no AI: no essays or letters are drafted.' }) : null,
      going ? h('div', { id: 'suggest-progress', class: 'meta working', role: 'status' }, h('span', { class: 'spinner', 'aria-hidden': 'true' }),
        h('span', { textContent: `Suggesting answers: ${run.done} of ${run.total}` }),
        h('span', { class: 'elapsed', 'data-since': String(run.since), textContent: JW.elapsedLabel((Date.now() - run.since) / 1000) })) : null,
      run && run.failure ? h('div', { id: 'suggest-failed', class: 'meta bad' }, h('span', { textContent: `Couldn't suggest answers: ${run.failure} ` }),
        h('button', { class: 'link', textContent: 'Try again', onclick: () => scan(true) })) : null,
      run && run.end && !run.failure && run.unsupported ? h('div', { id: 'suggest-none', class: 'meta warnline',
        textContent: `${run.unsupported} with nothing in your resume, stories or past answers to support an answer: yours to give.` }) : null,
      marked.length ? h('div', { id: 'jump-suggested', class: 'jumps' }, h('span', { class: 'jl', textContent: 'Suggested:' }),
        marked.map((it) => h('button', { class: `jump tone-${JW.markTone(it)}`, title: `${CHECK[JW.markTone(it)]}. Show on the form: ${short(it.question)}`, textContent: `${CHECK[JW.markTone(it)].split(' ')[0]} ${JW.chipLabel(it.question)}`, onclick: () => reveal(it) }))) : null,
      untaken.length ? h('div', { id: 'didnt-take', class: 'meta warnline' }, h('div', { textContent: `${untaken.length} the page didn't take:` }),
        h('ul', {}, untaken.slice(0, 6).map((u) => h('li', { textContent: `${short(u.question)}: ${u.error}` })))) : null,
      h('div', { class: 'hint', textContent: 'jobwatch presses only Add Another to add list entries; never Save, Continue or Submit.' }),
      h('div', { class: 'hint rescan-line' }, h('span', { textContent: "A field filled wrong? " }), h('button', { id: 'copy-structure', class: 'link', textContent: 'Copy what jobwatch sees', title: "Copies this form's structure with every value and name removed, to send when a field isn't filled right", onclick: copyStructure })),
    ].filter(Boolean)); // replaceChildren would write a null as the text "null"
    // one primary button at a time: Put in form leads only when there is nothing to fill
    document.querySelectorAll('#waiting .put').forEach((b, i) => { b.className = !toFill && !i ? 'go small put' : 'small put'; });
    followFill();
  }

  // The footer repeats Fill only while the card's own button is scrolled out of sight.
  let fillWatch = null;
  function followFill() {
    if (fillWatch) fillWatch.disconnect();
    const foot = $('fill-foot');
    const go = $('fill');
    if (!foot) return;
    if (!go) { foot.hidden = true; return; }
    foot.textContent = go.textContent;
    foot.disabled = go.disabled;
    fillWatch = new IntersectionObserver(([seen]) => { foot.hidden = seen.isIntersecting; }, { root: document.querySelector('#view .scroll') });
    fillWatch.observe(go);
  }

  function count() {
    drawBlanks();
    drawSummary();
  }

  /** The first time a form has questions jobwatch could draft and drafting was never turned on or off: ask once. */
  function askCard() {
    const list = state.ask;
    if (!list || !list.length) return null;
    const where = drafts && drafts.label ? drafts.label : 'the AI set in jobwatch';
    const n = list.length;
    return h('div', { id: 'suggest-ask', class: 'ask' }, pip('eager', 54),
      h('div', { class: 'askbody' },
        h('div', { class: 'q', textContent: `Suggest answers for these ${n}?` }),
        h('div', { class: 'meta', textContent: `Sends ${n === 1 ? 'the question' : 'the questions'}, the posting, your resume, stories and a few past answers to ${where}. Answers go in the form marked for you to check; nothing is submitted.` }),
        h('div', { class: 'acts' },
          h('button', { id: 'suggest-always', class: 'go', textContent: 'Yes, always', onclick: () => { state.ask = null; suggestNow(); chrome.storage.local.set({ autoDraft: true }); } }),
          h('button', { id: 'suggest-once', class: 'small', textContent: 'Just this form', onclick: () => { state.ask = null; chrome.storage.session.set({ [askedAt()]: 'yes' }); suggestNow(); } }),
          h('button', { id: 'suggest-not', class: 'link', textContent: 'Not now', onclick: () => { state.ask = null; chrome.storage.session.set({ [askedAt()]: 'no' }); $('suggest-ask')?.remove(); } }))));
  }

  function group(tier, list, open) {
    if (!list.length) return null;
    const [title, why] = TIERS[tier];
    const head = [h('span', { textContent: title }), h('span', { class: 'n', textContent: String(list.length) })];
    const body = [h('div', { class: 'gwhy', textContent: why }), h('div', { class: 'rows' }, list.map(row))];
    return open
      ? h('section', { id: `g-${tier}`, class: `tier t-${tier}` }, h('h3', {}, head), body)
      : h('details', { id: `g-${tier}`, class: `tier t-${tier}` }, h('summary', {}, head), body);
  }

  function render() {
    const { items, info, job } = state;
    const where = job ? `${job.title} at ${job.company}` : info.title ? `${info.title}${info.company ? ` at ${info.company}` : ''}` : 'this application';
    $('where').textContent = where;
    $('where').title = where;
    const kept = document.querySelector('#view .scroll');
    const top = kept ? kept.scrollTop : 0;
    const open = [...document.querySelectorAll('#view details.tier[open]')].map((d) => d.id);
    const card = resumeItem();
    const rest = items.filter((it) => it !== card && !it.waiting); // a waiting answer is on its own card, not a row
    const of = (tier) => rest.filter((it) => it.tier === tier);
    const past = items.filter((it) => it.source === 'past').length;
    // a short top (what happened, what to check, what needs you), then every row behind Details
    view(
      h('div', { class: 'scroll' },
        h('section', { id: 'summary', class: 'summary', 'aria-live': 'polite' }),
        waitingCard(),
        state.addedEntries ? JWEntries.card(state.addedEntries) : null,
        h('section', { id: 'passed', hidden: true }), // what Fill passed over, until dismissed (panel-passed.js)
        askCard(),
        h('section', { id: 'blanks', hidden: true }),
        card ? h('div', { class: 'rows rtight' }, resumeCard()) : null,
        h('details', { id: 'details', class: 'tier t-more' },
          h('summary', {}, h('span', { textContent: 'Details' }), h('span', { class: 'n', textContent: String(rest.length) })),
          past ? h('div', { class: 'gwhy', textContent: `${past} answer${past === 1 ? '' : 's'} came from earlier applications.` }) : null,
          group('drafted', of('drafted'), true), group('ready', of('ready'), true), group('check', of('check'), true), group('need', of('need'), false), group('left', of('left'), false))),
      h('footer', {}, h('span', { class: 'count' }),
        h('button', { id: 'fill-foot', class: 'go', hidden: true, onclick: fill })));
    const scroll = document.querySelector('#view .scroll');
    if (scroll) scroll.scrollTop = top;
    for (const id of open) if ($(id)) $(id).open = true;
    count();
    JWPassed.draw($('passed'), state, tabId);
  }

  // The live seconds of anything still running in the review (the resume being built, its score): one ticker for all.
  setInterval(() => {
    for (const el of document.querySelectorAll('[data-since]')) el.textContent = JW.elapsedLabel((Date.now() - Number(el.dataset.since)) / 1000);
    const line = document.querySelector('[data-score] .sline');
    if (line && state && state.res && state.res.score && state.res.score.running) line.textContent = JW.scoreLine(state.res.score, Date.now());
  }, 1000);

  // --- actions -------------------------------------------------------------------------------------

  /** Read the form. `fresh` (Rescan pressed): questions nothing supported last time are asked about again. `press`
   * (Fill this application pressed): the sure answers go in at once, as Fill would put them. A read the panel starts
   * by itself (the form's next step) or Rescan only reads, and offers Fill. */
  async function scan(fresh, press) {
    fresh = fresh === true; // a tile's click passes its event
    if (busy) return;
    if (!tabId) {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      tabId = tab && tab.id;
    }
    if (!tabId) return failed('No tab to read. Open the application form and try again.');
    busy = true;
    const scanId = tabId;
    showWorking('Reading the form...');
    const opened = await send({ type: 'open', tabId: scanId });
    const r = opened.ok ? await send({ type: 'analyze', tabId: scanId }) : opened;
    busy = false;
    if (scanId !== tabId) return; // the person moved on while it was reading; idle() already said so
    if (!r.ok) return failed(r.error);
    await holdWaiting(r.items);
    const { queue, ask, pay } = await draftQueue(r.items, scanId, fresh);
    if (scanId !== tabId) return;
    state = r;
    state.lacking = r.certNeeds || []; // what only the person can give: a certificate file jobwatch has none of
    state.res = { build: null };
    state.ask = ask || null;
    state.run = null;
    render();
    settleResume(press === true); // first: a resume it starts building is held, and goes in once built
    loadCues(state.items);
    if (press === true) await fill();
    if (scanId !== tabId) return;
    if (pay && pay.length) await placePay(pay);
    if (queue.length) autoDraft(queue);
  }

  // --- drafting answers by itself (off unless turned on in Settings) ----------------------------------

  // What each question of a form holds (a draft, or what was typed or picked over it), kept for the browser session: a
  // rescan of an unchanged question shows it again, with no second call to the model.
  const pending = new Map(); // key -> the draft call under way
  let written = {};
  let writtenAt = ''; // `written`'s storage key: this tab's form
  const keepWritten = (item, text) => {
    if (!writtenAt) return;
    written[item.question] = text;
    chrome.storage.session.set({ [writtenAt]: written });
  };

  const ON_PAGE = 'Drafted by jobwatch and put in the form, marked there: read it on the page and change what is wrong.';
  // derived: years counted from the resume's dates (jobwatch/yearspick.py), shown as Check on the page, never as sure
  const drafted = (item, answer, fact, cites, derived) => Object.assign(item, { value: answer, fact: fact || '', cites: cites || [], derived: !!derived, source: 'draft', matched: null, checked: false, accepted: false, result: null, skipped: false,
    tier: 'drafted', why: derived ? `${ON_PAGE} The years are counted from the dates on your resume.` : ON_PAGE, draftError: '', seen: false, mine: false });
  const NOTHING = 'Nothing in your resume, stories or past answers supports an answer: yours to give.';
  const unsupported = (item, reason) => Object.assign(item, { tier: 'need', why: reason || NOTHING });
  const askedAt = () => `suggest:${writtenAt}`; // "Just this form" or "Not now", for this tab's form

  /** Before the rows are drawn: fields still marked on the page are shown as suggestions, and the questions to draft
   * are returned, or, when drafting was never turned on or off, offered (`ask`). A model on this computer sends
   * nothing anywhere, so it suggests without asking. */
  async function draftQueue(items, id, fresh) {
    const url = ((await chrome.tabs.get(id).catch(() => null)) || {}).url || '';
    writtenAt = `written:${id}:${url.split('#')[0]}`;
    written = (await chrome.storage.session.get(writtenAt))[writtenAt] || {};
    for (const it of items.filter((x) => x.suggested && !x.noDraft)) {
      if (it.key === 'salary') { Object.assign(it, { source: 'pay', onPage: true, value: it.current, result: { ok: true } }); continue; }
      const had = written[it.question];
      Object.assign(it, { source: 'draft', tier: 'drafted', onPage: true, value: (had && had.value) || it.current, fact: (had && had.fact) || '', cites: (had && had.cites) || [], derived: !!(had && had.derived), why: ON_PAGE, result: { ok: true } });
    }
    const can = items.filter((it) => JW.autoDraftable(it, features.includes('draft-choices')));
    const pay = items.filter(payToPlace);
    if (!can.length && !pay.length) return { queue: [] };
    const choice = (await chrome.storage.local.get('autoDraft')).autoDraft;
    const here = (await chrome.storage.session.get(askedAt()))[askedAt()];
    if (choice === true || (choice === undefined && (here === 'yes' || (drafts && drafts.local)))) return { queue: lineUp(can, fresh), pay };
    return { queue: [], ask: choice === undefined && here !== 'no' && can.length ? can : null };
  }

  // The pay figure (plain rules in jobwatch, no model) goes in with the suggestions, marked, its reason in the popover
  const payToPlace = (it) => it.source === 'pay' && it.value && !it.waiting && !it.filled && !it.onPage && !it.skipped && !it.accepted;

  // --- Wait for my click (Settings): pay, and self-identification when chosen, never reach the page before the
  // person presses Put in form on the panel's card (a site may save a box as soon as it changes) ---------------------
  async function holdWaiting(items) {
    const hold = JW.holdChoice((await chrome.storage.local.get('hold')).hold);
    for (const it of items) if (JW.waitsForClick(it, hold)) Object.assign(it, { waiting: true, checked: false, accepted: false });
  }

  const waitingWhy = (item) => item.key === 'salary' ? (item.why || 'Your pay figure, from your jobwatch details.')
    : 'A self-identification answer from your jobwatch details. It goes in only when you press Put in form.';

  /** The card for the answers that wait for a click: each value (editable), why, and one Put in form. */
  function waitingCard() {
    const list = state.items.filter((it) => it.waiting);
    if (!list.length) return null;
    return h('section', { id: 'waiting', class: 'waiting' },
      h('h3', {}, h('span', { textContent: 'Waiting for your click' }), h('span', { class: 'n', textContent: String(list.length) })),
      list.map((item) => {
        const choice = item.options && item.options.length && ['select', 'radio', 'buttons', 'combobox'].includes(item.kind);
        const edit = choice
          ? h('select', { class: 'wval', 'aria-label': item.question }, item.options.map((o) => h('option', { value: o, textContent: o, selected: o === item.value })))
          : h('input', { class: 'wval', type: 'text', value: item.value, 'aria-label': item.question });
        edit.addEventListener('input', () => { item.value = edit.value; });
        edit.addEventListener('change', () => { item.value = edit.value; });
        return h('div', { class: 'wrow', 'data-wait': item.id },
          h('div', { class: 'q', textContent: item.question || '(no label)' }), edit,
          h('div', { class: 'meta', textContent: waitingWhy(item) }),
          h('button', { class: 'go small put', textContent: 'Put in form', onclick: () => putWaiting(item) }));
      }));
  }

  /** The person's click: only now does the answer reach the page, marked there like a suggestion (with Undo). */
  async function putWaiting(item) {
    if (!String(item.value || '').trim()) return toast('Nothing to put in: type or pick an answer first.', false);
    const r = await send({ type: 'fill', tabId, items: [{ id: item.id, kind: item.kind, value: item.value, source: 'held',
      suggest: { tone: JW.markTone(item), why: item.key === 'salary' ? (item.payWhy || 'Your pay figure, put in when you pressed Put in form.') : 'From your jobwatch details, put in when you pressed Put in form.',
        cites: item.key === 'salary' ? [] : [{ kind: 'details' }] } }] });
    const got = r.ok ? r.results[0] : { ok: false, error: r.error };
    item.result = got || null;
    if (got && got.ok) Object.assign(item, { waiting: false, onPage: true });
    else if (got && got.kept) Object.assign(item, { waiting: false, filled: true, tier: 'left', why: 'You answered this on the page first: jobwatch left it as it is.' });
    else return toast(`The page didn't take it: ${(got && got.error) || 'no answer'}. Put it in yourself.`, false);
    render();
  }
  async function placePay(items) {
    for (const item of items.filter(payToPlace)) {
      await place(item);
      redraw(item);
    }
    count();
  }

  /** Which of these to draft now. A draft kept from before goes back in with no second call to the model; what the
   * person typed here comes back as theirs; one nothing supported is asked about again only on a Rescan. */
  function lineUp(can, fresh) {
    const queue = [];
    for (const item of can) {
      const had = written[item.question];
      if (typeof had === 'string' && had.trim()) Object.assign(item, { value: had, accepted: true });
      else if (had && had.undone) Object.assign(item, { tier: 'need', why: 'You took jobwatch\'s suggestion out: yours to answer.' });
      else if (had && had.value) queue.push(Object.assign(item, { kept: had }));
      else if (had && typeof had === 'object' && !fresh) unsupported(item);
      else queue.push(item);
    }
    for (const item of queue) Object.assign(item, { tier: 'drafted', drafting: {} });
    return queue;
  }

  /** Start drafting this form now: from the first-time card, or when drafting is turned on in Settings meanwhile. */
  function suggestNow() {
    if (!state || (state.run && !state.run.end)) return;
    const queue = lineUp(state.items.filter((it) => JW.autoDraftable(it, features.includes('draft-choices')) && !it.drafting), false);
    render();
    placePay(state.items).then(() => autoDraft(queue));
  }

  /** Put a draft into the form, marked there for the person to check. Never over an answer already on the page. */
  async function place(item, replace) {
    const pay = item.source === 'pay'; // its page reason never names the floor (jobwatch/paysuggest.py)
    const r = await send({ type: 'fill', tabId, items: [{ id: item.id, kind: item.kind, value: item.value, source: pay ? 'pay' : 'draft',
      suggest: { tone: JW.markTone(item), ...(pay ? { why: item.payWhy || '' } : { fact: item.fact || '', cites: item.cites || [], essay: item.kind === 'textarea', replace: !!replace }) } }] });
    const got = r.ok ? r.results[0] : { ok: false, error: r.error };
    item.result = got || null;
    item.onPage = !!(got && got.ok);
    if (got && got.kept) Object.assign(item, { filled: true, tier: 'left', why: 'You answered this on the page first: jobwatch left it as it is.' });
    else if (got && !got.ok) item.accepted = true; // the page didn't take it: the row says why, and Fill tries again
  }

  /** One at a time, each put in the form as it comes. What the person typed or skipped meanwhile stays; a failure stops
   * the rest and says so on the card and on the rows. */
  async function autoDraft(queue) {
    const mine = state;
    const run = state.run = { total: queue.length, done: 0, since: Date.now(), failure: '', unsupported: 0, end: 0 };
    let moved = false; // a row went back to Need you
    drawSummary();
    for (const item of queue) {
      if (state !== mine) return;
      if (!run.failure && !item.value && !item.skipped) {
        let r = item.kept ? { ok: true, answer: item.kept.value, fact: item.kept.fact, cites: item.kept.cites, derived: item.kept.derived } : null;
        if (!r) {
          item.drafting = { since: Date.now() };
          redraw(item);
          const key = `${writtenAt} ${item.question}`;
          if (!pending.has(key)) pending.set(key, askDraft(item, true));
          r = await pending.get(key);
          pending.delete(key);
          if (state !== mine) return;
        }
        if (!r.ok) run.failure = r.error || 'jobwatch gave no answer';
        else if (!item.value && !item.skipped) {
          if (!item.kept) keepWritten(item, { value: r.answer || '', fact: r.fact || '', cites: r.cites, derived: !!r.derived });
          if (r.answer) { drafted(item, r.answer, r.fact, r.cites, r.derived);await place(item); if (state !== mine) return; }
          else { unsupported(item, r.reason); run.unsupported += 1; moved = true; }
        }
      }
      delete item.drafting;
      delete item.kept;
      // why is said once, on the card: a row only points there
      if (run.failure && !item.value) { Object.assign(item, { tier: 'need', draftError: 'Not suggested: see the note at the top.' }); moved = true; }
      run.done += 1;
      // a box the person is typing in is not replaced under them: only its spinner goes
      if (item.value && item.source !== 'draft') document.querySelector(`[data-row="${CSS.escape(item.id)}"] .drafting`)?.remove();
      else redraw(item);
    }
    run.end = Date.now();
    // regrouped once at the end, and not under someone typing
    if (moved && !document.activeElement?.closest('#view .row')) render();
    else count();
  }

  /** The page says what happened to a suggestion: looked at and kept ('confirmed'), changed there ('edited'), emptied
   * ('undone'), or another draft wanted ('redraft'). */
  async function suggestionChanged(id, how) {
    const item = state && state.items.find((it) => it.id === id);
    if (!item) return;
    if (how === 'redraft') return redraft(item);
    item.onPage = false;
    if (how === 'undone') {
      Object.assign(item, { value: '', result: null, accepted: false, tier: 'need', why: 'You took jobwatch\'s suggestion out: yours to answer.' });
      keepWritten(item, { value: '', fact: '', undone: true });
    } else {
      item.seen = true;
      if (how === 'edited') Object.assign(item, { filled: true, why: 'You changed it on the page.' });
    }
    redraw(item);
  }

  /** A question asking for your own words: what in your stories and resume reads like it, for this panel only (matched
   * by jobwatch with no model, never put in the page). */
  async function loadCues(items) {
    const mine = state;
    if (!features.includes('ai-rules')) return; // an older jobwatch would draft it instead
    for (const item of items.filter((it) => it.aiRule === 'own' && !it.cues && !it.filled)) {
      const r = await askDraft(item);
      if (state !== mine) return;
      item.cues = (r.ok && r.cues) || [];
      redraw(item);
    }
  }

  /** What a row says when the form's words rule jobwatch out of it. */
  function aiLines(item) {
    const said = (textContent) => h('div', { class: 'meta warnline own', textContent });
    if (item.aiRule === 'trap') return said('Yours to answer: its words are aimed at an AI, so jobwatch does nothing with it.');
    if (item.aiRule === 'noai') return said('Answer this one yourself.');
    if (item.aiRule !== 'own') return null;
    return h('div', { class: 'cues' }, said('Yours to write, in your own words.'),
      item.cues && item.cues.length ? [h('div', { class: 'meta', textContent: 'From your stories and resume (shown only here):' }),
        h('ul', { class: 'meta' }, item.cues.map((c) => h('li', { textContent: c })))] : null);
  }

  /** What a row says when its draft failed: the reason in full only where the card or another row hasn't said it. */
  function draftFailed(item, error) {
    if (state.run && state.run.failure === error) return 'Not drafted: see the note at the top.';
    if (state.items.some((it) => it !== item && it.draftError === `Not drafted: ${error}`)) return 'Not drafted: the same problem as above.';
    return `Not drafted: ${error}`;
  }

  /** Draft again, from the page's button: the new draft takes the place of jobwatch's own, still marked. */
  async function redraft(item) {
    if (item.noDraft) return;
    item.drafting = { since: Date.now() };
    redraw(item);
    const mine = state;
    const r = await askDraft(item, true);
    delete item.drafting;
    if (state !== mine) return;
    if (!r.ok || !r.answer) {
      item.draftError = r.ok ? r.reason || NOTHING : draftFailed(item, r.error);
      return redraw(item);
    }
    const wasOn = item.onPage;
    drafted(item, r.answer, r.fact, r.cites, r.derived);
    keepWritten(item, { value: r.answer, fact: r.fact || '', cites: r.cites, derived: !!r.derived });
    await place(item, wasOn);
    if (state === mine) render();
  }

  /** Ask for one draft. The form's other written answers go along, so it doesn't retell a story one already tells. */
  function askDraft(item, auto) {
    const others = state.items.filter((it) => it !== item && !it.key && (it.kind === 'text' || it.kind === 'textarea') && (it.value || '').trim())
      .map((it) => ({ question: it.question, answer: it.value }));
    // drafted by itself, a choice or a one-line box gets only what the resume supports
    const facts = !auto || item.kind === 'textarea' ? null : item.options.length
      ? { options: item.options, many: item.kind === 'checkboxes' } : { short: true };
    return send({ type: 'draft', tabId, question: item.question, others, facts: { ...facts, help: item.help, no_ai: !!state.noAi } }).then((r) => {
      if (r && r.note) item.postingNote = r.note; // the posting had a line aimed at AI: said on the row
      return r;
    });
  }

  async function draftReply(followup) {
    if (busy) return;
    if (!tabId) {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      tabId = tab && tab.id;
    }
    if (!tabId) return failed('No tab to read. Open a conversation on LinkedIn and try again.');
    busy = true;
    replyState = null;
    const readId = tabId;
    showWorking('Reading the open conversation and drafting a reply...',
      h('div', { class: 'msg small', textContent: 'A local model can take a minute.' }));
    const r = await send({ type: 'draftReply', tabId: readId, followup: followup === true });
    busy = false;
    if (readId !== tabId) return;
    if (!r.ok) return failed(r.error);
    replied(r);
  }

  async function savePosting() {
    if (busy) return;
    if (!tabId) {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      tabId = tab && tab.id;
    }
    if (!tabId) return failed('No tab to read. Open a job posting and try again.');
    busy = true;
    const readId = tabId;
    showWorking('Reading the posting...');
    const r = await send({ type: 'posting', tabId: readId });
    busy = false;
    if (readId !== tabId) return;
    if (!r.ok) return failed(r.error);
    if (r.stage === 'opened') return opened();
    posted(r);
  }

  /** Read this profile: the interviewer's profile in this tab goes to jobwatch (profile-keep.js), which says what it kept. */
  async function readProfile() {
    if (busy) return;
    if (!tabId) {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      tabId = tab && tab.id;
    }
    if (!tabId) return failed('No tab to read. Open their LinkedIn profile and try again.');
    busy = true;
    const readId = tabId;
    showWorking('Reading the profile...');
    const r = await send({ type: 'readProfile', tabId: readId });
    busy = false;
    if (readId !== tabId) return;
    if (!r.ok) return failed(r.error);
    $('where').textContent = r.name || 'Interviewer';
    view(globalThis.JWProfilePanel.result(r, h));
  }

  const SITE = JW.LIST_SITES;
  const pct = (x) => (x == null ? '-' : `${Math.round(x * 100)}%`);

  /** What Read the jobs on this list did: per site, how many jobwatch had (its coverage), what it added, what it couldn't place. */
  function imported(r) {
    $('where').textContent = 'Job list imported';
    const sites = Object.entries(r.by_source || {}).map(([src, c]) => h('div', { class: 'row' },
      h('div', { class: 'q', textContent: `${SITE[src] || src}: ${c.seen} jobs` }),
      // coverage leaves out what an import added: said in words, or it reads as wrong beside "already tracked" below
      h('span', { class: 'badge details', textContent: `jobwatch found ${pct(c.coverage)} itself`,
        title: `${c.tracked} of ${c.seen} were in jobwatch from its own sources, not from a list import` }),
      c.note ? h('div', { class: 'meta', textContent: c.note }) : null,
      h('div', { class: 'meta', textContent: `${c.tracked + c.earlier} already tracked${c.earlier ? ` (${c.earlier} by an earlier import)` : ''}, ${c.added} added from the company's board, ${c.unplaced} couldn't place${c.repost ? `, ${c.repost} reposted by a job site` : ''}.` })));
    const reposts = (r.reposts || []).map((j, i) => h('div', { class: 'row', style: `animation-delay:${Math.min(i, 12) * 25}ms` },
      h('div', { class: 'q', textContent: `${j.company}: ${j.title}` }),
      h('div', { class: 'meta', textContent: j.location })));
    const unplaced = (r.unplaced || []).map((j, i) => h('div', { class: 'row', style: `animation-delay:${Math.min(i, 12) * 25}ms` },
      h('div', { class: 'q', textContent: `${j.company}: ${j.title}` }),
      h('div', { class: 'meta', textContent: [j.location, j.why].filter(Boolean).join(' · ') })));
    const boards = (r.unwatched || []).map((b) => h('div', { class: 'row' },
      h('div', { class: 'q', textContent: `${b.company}: ${b.jobs} job${b.jobs === 1 ? '' : 's'}` }),
      h('div', { class: 'meta', textContent: `Board ${b.entry} isn't on your watchlist.` })));
    const added = (r.added || []).length;
    const pagesText = JW.listPagesLine(r.pages, r.asked); // "Read 4 of 30 pages", with the way to change how many
    const pagesLine = pagesText ? h('div', { class: 'meta', id: 'list-pages-read' }, `${pagesText}. `,
      h('a', { href: '#', textContent: 'Change how many pages', onclick: (e) => { e.preventDefault(); chrome.runtime.openOptionsPage(); } })) : null;
    view(h('div', { class: 'scroll' },
      r.stopped ? h('div', { class: 'note', textContent: r.stopped }) : pipNote(added ? 'celebrating' : 'relaxed',
        added ? `${added} new job${added === 1 ? '' : 's'} in jobwatch!` : 'All read. Here is how it compares with jobwatch.'),
      pagesLine,
      h('div', { class: 'rows' }, sites),
      unplaced.length ? h('div', { class: 'note', textContent: "Couldn't place these on their company's board. They're tracked from the list; watch the company's board in jobwatch and they're filled in." }) : null,
      unplaced.length ? h('div', { class: 'rows' }, unplaced) : null,
      reposts.length ? h('div', { class: 'note', textContent: "Reposts by job sites, not the employer. They're tracked from the list; find the employer's own posting before applying." }) : null,
      reposts.length ? h('div', { class: 'rows' }, reposts) : null,
      boards.length ? h('div', { class: 'note', textContent: "These companies' boards aren't on your watchlist. They're offered under suggested boards in jobwatch, where one step adds each." }) : null,
      boards.length ? h('div', { class: 'rows' }, boards) : null,
      r.applications ? applications(r.applications) : null),
    h('footer', {}, h('span', { class: 'count', textContent: r.applications && !(r.added || []).length ? `${r.applications.counts.seen} applications` : `${(r.added || []).length} added` }),
      h('a', { class: 'go linkbtn', href: r.link, target: '_blank', rel: 'noopener', textContent: 'See them in jobwatch' })));
  }

  /** MyGreenhouse's Applications page against jobwatch: the counts, the applications jobwatch is missing (with a button to
   * add them as applied, on the day worked out from the page's "Last week"; approximate ones say so) and the ones it has
   * under another status. */
  function applications(a) {
    const c = a.counts;
    const when = (x) => `applied ${x.applied}${x.approximate && x.applied_on ? `, about ${x.applied_on}` : ''}`;
    const rows = (list, tail) => list.map((x, i) => h('div', { class: 'row', style: `animation-delay:${Math.min(i, 12) * 25}ms` },
      h('div', { class: 'q', textContent: `${x.company}: ${x.title}` }),
      h('div', { class: 'meta', textContent: tail(x) })));
    const addable = (a.missing || []).filter((x) => x.applied_on);
    const done = h('span', { class: 'meta', id: 'apps-done' });
    const add = h('button', { id: 'apps-add', class: 'go', textContent: `Add ${addable.length} as applied`, disabled: !addable.length,
      title: 'Tracks each as applied on the day worked out from the page (approximate, and said so in its note). No reminders are made.' });
    add.addEventListener('click', async () => {
      const finish = busyButton(add, 'Adding...');
      const r = await send({ type: 'addApplications', applications: addable });
      finish(`Add ${addable.length} as applied`, !r.ok);
      if (!r.ok) return toast(r.error, false);
      add.hidden = true;
      done.textContent = `${r.added.length} added as applied${r.skipped.length ? `, ${r.skipped.length} skipped (already tracked or no day)` : ''}.`;
    });
    return h('div', { id: 'applications' },
      h('div', { class: 'rows' }, h('div', { class: 'row' },
        h('div', { class: 'q', textContent: `MyGreenhouse applications: ${c.seen}` }),
        h('div', { class: 'meta', textContent: `${c.same + c.repeated} same in jobwatch, ${c.other} with another status, ${c.missing + c.added} missing${c.added ? ` (${c.added} added)` : ''}.` }))),
      (a.missing || []).length ? h('div', { class: 'note', textContent: 'jobwatch is missing these:' }) : null,
      (a.missing || []).length ? h('div', { class: 'rows' }, rows(a.missing, (x) => `${when(x)}${x.why ? ` · ${x.why}` : ''}`)) : null,
      (a.missing || []).length ? h('div', { class: 'row' }, add, done) : null,
      (a.other || []).length ? h('div', { class: 'note', textContent: 'jobwatch has these under another status:' }) : null,
      (a.other || []).length ? h('div', { class: 'rows' }, rows(a.other, (x) => `${when(x)} · jobwatch: ${x.jobwatch_status}`)) : null);
  }

  async function importList() {
    if (busy) return;
    if (!tabId) {
      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      tabId = tab && tab.id;
    }
    if (!tabId) return failed('No tab to read. Open a job list on LinkedIn, Indeed, Ladders or MyGreenhouse and try again.');
    busy = true;
    const readId = tabId;
    importing = readId;
    showWorking('Reading the list...',
      h('div', { id: 'progress', class: 'msg small', textContent: 'Each page is scrolled to its end, then the next one is opened.' }));
    const r = await send({ type: 'importList', tabId: readId });
    busy = false;
    importing = null;
    if (!r.ok) return failed(r.error);
    if (readId !== tabId) return idle(DEFAULT_IDLE); // followed once the list's tab is in front again
    if (r.run) return follow(r);
    imported(r);
  }

  /**
   * jobwatch has the list and is taking it in ({ run, started }): asks how far it is until it ends, then shows what it
   * did. Not reaching jobwatch is not a failure (it may well be working): it is said, and asked again. Leaving the
   * view stops the asking; home() takes it up again.
   */
  async function follow({ run, started, ...read }) {
    const finished = JW.listFinishedText(read); // the pages are done with: the tab is the person's again
    showWorkingSince(started, 'jobwatch is taking in the list...',
      finished ? h('div', { id: 'list-finished', class: 'note', textContent: finished }) : null,
      h('div', { id: 'progress',class: 'msg small', textContent: JW.importStageText() }),
      h('div', { class: 'importbar', 'aria-hidden': 'true' }, h('span', { id: 'import-bar' })),
      h('div', { class: 'msg small', textContent: "Each new job is looked for on its company's own board, so a long list takes many minutes. It carries on if you close this panel." }));
    const mine = {};
    watching = mine;
    for (;;) {
      const r = await send({ type: 'importStatus', run });
      if (watching !== mine) return;
      if (!r.ok) {
        $('progress').textContent = `${r.error} Still asking.`;
      } else if (r.state === 'running') {
        $('progress').textContent = JW.importStageText(r);
        $('import-bar').style.width = `${r.total ? Math.round((100 * r.done) / r.total) : 0}%`;
      } else {
        await send({ type: 'importClose', run });
        if (watching !== mine) return;
        if (r.state === 'error') return failed(`jobwatch couldn't finish reading the list: ${r.error}`);
        return imported(r.result);
      }
      await new Promise((resolve) => setTimeout(resolve, IMPORT_ASK_MS));
      if (watching !== mine) return;
    }
  }

  /** Import the jobs passive mode noted while browsing (nothing is read from any page now). */
  async function importSeen() {
    if (busy) return;
    busy = true;
    showWorking('Sending the jobs you saw to jobwatch...',
      h('div', { class: 'msg small', textContent: 'Looking for each on its company\'s own board. This can take a few minutes.' }));
    const r = await send({ type: 'importPassive' });
    busy = false;
    if (!r.ok) return failed(r.error);
    if (r.run) return follow(r);
    imported(r);
  }

  async function draft(item, btn) {
    if (item.noDraft) return;
    const was = btn.textContent;
    const done = busyButton(btn, 'Drafting...');
    const mine = state;
    const r = await askDraft(item);
    done(was);
    if (state !== mine) return;
    if (!r.ok || !r.answer) { // said on the row, not only in a toast that goes
      item.draftError = r.ok ? r.reason || NOTHING : draftFailed(item, r.error);
      return redraw(item);
    }
    // straight into the form, marked there for the person to check
    const wasOn = item.onPage;
    drafted(item, r.answer, r.fact, r.cites, r.derived);
    keepWritten(item, { value: r.answer, fact: r.fact || '', cites: r.cites, derived: !!r.derived });
    await place(item, wasOn);
    if (state === mine) render();
  }

  /** Put every sure or chosen answer in the form (or only these): on Fill this application, straight after reading
   * it, or on Fill. */
  async function fill(only) {
    const chosen = (only || state.items).filter(JW.willFill);
    const go = $('fill');
    if (busy || !go) return;
    busy = true;
    const mine = state;
    // pressed: what the press covered goes in by itself when it is ready (a resume still being built)
    Object.assign(mine, { pressed: true, filling: Date.now(), fillStage: { answers: chosen.length } }); // when it started: its seconds show on the card
    if ($('fill-foot')) $('fill-foot').disabled = true;
    const done = busyButton(go, 'Filling...');
    $('next')?.replaceChildren(h('b', { textContent: 'Next: ' }), JW.nextStep({ filling: true }));
    if ($('summary-line')) $('summary-line').textContent = JWFill.still(mine.fillStage);
    // a draft the person hasn't changed goes in marked, as a suggestion to check
    const marked = (it) => it.source === 'draft' && !it.mine;
    const r = await send({ type: 'fill', tabId, items: chosen.map(({ id, kind, value, source, which, fact, cites, certId, cert, key, question }, i) => ({ id, kind, value, source, which, certId, cert, key, question,
      suggest: marked(chosen[i]) ? { tone: JW.markTone(chosen[i]), fact: fact || '', cites: cites || [], essay: kind === 'textarea' } : undefined })) });
    const stop = () => { busy = false; mine.filling = false; mine.fillStage = null; done('Fill'); };
    if (state !== mine) return stop();
    if (!r.ok) {
      stop();
      count();
      toast(r.error, false);
      return;
    }
    const byId = new Map(r.results.map((x) => [x.id, x]));
    for (const it of chosen) {
      it.result = byId.get(it.id) || null;
      if (marked(it) && it.result && it.result.ok) it.onPage = true;
    }
    // certifications the form's list lacks, passed over for the next one on file: named in Not filled (every read
    // after this gives them again, from what the background kept)
    if (r.notInList && r.notInList.length) {
      mine.addedEntries = { added: [], stopped: '', notInList: r.notInList };
      mine.leftOut = [...(mine.leftOut || []), ...r.notInList.filter((n) => !(mine.leftOut || []).some((k) => k.id === n.id))];
    }
    // still filling while Add Another adds the profile's other entries and fills them: the panel says so, and only
    // says how it went once that is over too (it said "Filled! Nicely done." here before, with entries still going in)
    const adding = only ? 0 : entriesToAdd(mine);
    if (adding) {
      mine.fillStage = { adding };
      render();
      await addEntries(mine);
      await fillLate(mine);
    }
    if (state) await keptCheck(state);
    stop();
    const now = state;
    if (!now) return;
    if (now === mine) render();
    const said = JWFill.outcome(now.items, { going: !!(now.run && !now.run.end), lacking: now.lacking || [] });
    const list = document.querySelector('#view .scroll');
    if (list && chosen.length) {
      list.prepend(pipNote(said.mood, said.text));
      list.scrollTop = 0;
    }
    const waiting = resumeItem() && now.res && now.res.build === 'running' ? ' The resume is still being built: it goes in when it is ready.' : '';
    toast(`${said.text} Review the form, then submit it yourself.${waiting}`, said.mood === 'cheering');
    const later = now.attachAfter;
    now.attachAfter = null;
    if (later) attachPressed(later);
    // a form read by itself, for a job jobwatch doesn't track: this press saves its posting and builds the resume
    const res = resumeItem();
    if (res && res.hold && !now.job && now.kitReady && now.res && !now.res.build) trackThenBuild();
  }

  /** At the end of a press, the page asked which fields still hold an answer (JWFill.kept): one Fill put in that the
   * page has emptied since is not counted as filled, and a required one nobody filled is in Need you. */
  async function keptCheck(now) {
    const got = await send({ type: 'held', tabId });
    if (state === now && got.ok && got.fields) JWFill.kept(now.items, got.fields);
  }

  /** After Add Another, the form read again: an entry's boxes it shows with an answer and nothing in them (one the page
   * drew too late for the add's own fill) are filled in the same press, so no entry is left blank behind a cheer. */
  async function fillLate(mine) {
    const now = state;
    if (!now || now === mine) return;
    const late = now.items.filter((it) => (it.entry || it.edu || it.cert || it.certDoc) && JW.willFill(it));
    if (!late.length) return;
    Object.assign(now, { filling: Date.now(), fillStage: { answers: late.length } });
    render();
    busy = true;
    const r = await send({ type: 'fill', tabId, items: late.map(({ id, kind, value, source, which, certId, cert, key, question }) => ({ id, kind, value, source, which, certId, cert, key, question })) });
    busy = false;
    Object.assign(now, { filling: false, fillStage: null });
    if (state !== now || !r.ok) return;
    const byId = new Map(r.results.map((x) => [x.id, x]));
    for (const it of late) it.result = byId.get(it.id) || { ok: false, error: 'The page did not answer.' };
    render();
  }

  /** How many entries Add Another would add after Fill: the profile's roles the form has no entry for yet (the
   * background decides for itself; this is only what the panel says while it works). */
  function entriesToAdd(mine) {
    if (!mine || mine.addOff) return 0; // Settings turned Add Another off
    return JWFill.toAdd(mine.items, entryCounts(mine)).reduce((n, s) => n + s.want - s.have, 0);
  }
  const entryCounts = (mine) => ({ workCount: mine.workCount, eduCount: mine.eduCount, certCount: mine.certCount, langCount: mine.langCount, siteCount: mine.siteCount, addable: mine.addable });

  /** "Copy what jobwatch sees": this form's structure, every value and name removed (structure.js), on the clipboard. */
  async function copyStructure() {
    const got = await send({ type: 'structure', tabId });
    if (got.ok === false || !got.text) return toast(got.error || 'Nothing to copy on this page.', false);
    try {
      await navigator.clipboard.writeText(got.text);
      toast(`Copied the form's structure (${Math.round(got.text.length / 1024)} KB), with every value and name removed. Paste it where you send it.`, true);
    } catch {
      toast("The browser wouldn't put it on the clipboard.", false);
    }
  }

  /** After Fill: the page's Add Another for each role of the work history the form lacks, each new entry filled (the
   * background does it, see grow-entries.js; Settings can turn it off). The form is read again so the rows show it. */
  async function addEntries(mine) {
    if (state !== mine || !entriesToAdd(mine)) return;
    busy = true;
    const got = await send({ type: 'growEntries', tabId });
    busy = false;
    if (state !== mine || !got.ok || got.off) return;
    // read again after any press, not only after an entry was filled: one it pressed and couldn't fill shows as to fill;
    // and after certifications the form's list lacks were found, which the read before counted (seen live: every one on
    // file missing from the list, and the panel still said "your profile has 3, the form 1" and offered to add 2)
    const passed = (mine.addedEntries && mine.addedEntries.notInList) || [];
    if (got.pressed || got.added.length || passed.length || (got.notInList || []).length) await scan();
    if (state) {
      // what the page refused on the first pass stays refused (Need you, with why), not "to fill" again after the read
      if (state !== mine) JWFill.carry([...mine.items, ...(got.tried || [])], state.items);
      state.addedEntries = { added: got.added, stopped: got.stopped, notInList: [...passed, ...(got.notInList || [])] };
      // entries the profile has that the form still lacks: in Need you, with why, and no cheer
      state.lacking = [...JWFill.missing(state.items, entryCounts(state), got.stopped), ...(state.certNeeds || [])];
      render();
    }
  }

  // --- what was recorded -----------------------------------------------------------------------------

  const recordedKey = () => `recorded:${tabId}`;

  /** The card saying what jobwatch kept of the application just sent: it stays, whatever the page does, until closed. */
  function recordedCard(lines) {
    const box = $('recorded');
    box.hidden = !(lines && lines.length);
    if (box.hidden) return box.replaceChildren();
    if ($('blanks')) $('blanks').hidden = true; // the form has gone: the card says what was still empty on it
    document.querySelector('#view .scroll > .pipnote')?.remove(); // and "Submit is yours to press" has been done
    const [head, ...rest] = lines;
    const close = () => { chrome.storage.session.remove(recordedKey()); recordedCard(null); };
    box.replaceChildren(
      h('div', { class: 'top' }, h('span', { class: 'tick', 'aria-hidden': 'true', textContent: '✓' }), pip('celebrating', 56), h('div', { class: 'q', textContent: head }),
        h('button', { id: 'recorded-close', class: 'link', textContent: 'Close', onclick: close })),
      h('ul', {}, rest.map((line) => h('li', { class: /^(Required and still empty|Resume: the form had|No resume)/.test(line) ? 'warn' : '', textContent: line }))));
  }

  async function showRecorded() {
    JWUnsure.follow(tabId);
    JWLearned.follow(tabId);
    const got = tabId ? (await chrome.storage.session.get(recordedKey()))[recordedKey()] : null;
    recordedCard(got);
  }

  // --- following the tab ---------------------------------------------------------------------------

  const CHANGED = 'This tab changed since the last scan. Press Fill this application to read it again.';

  function tabChanged() {
    if (state) idle(CHANGED);
    else if (replyState) idle('This tab changed since the draft was written. Press Draft reply to read the conversation again.');
    else if (resultState) idle('This tab changed since that was made. Press ATS check or Cover letter to do it for this page.');
  }

  if (!pinned) {
    chrome.tabs.onActivated.addListener(({ tabId: now }) => {
      if (now === tabId) return;
      tabId = now;
      showRecorded();
      if (!busy) idle(DEFAULT_IDLE);
    });
  }
  chrome.tabs.onUpdated.addListener((id, change) => {
    if (id !== tabId) return;
    if (change.status === 'loading' || change.url) tabChanged();
    // the lead card and the lit tiles follow the page: its address, and its title (LinkedIn names a conversation late)
    if ((change.status === 'complete' || change.url || change.title) && !state && !replyState && !resultState && !busy && homeShown !== null) home(homeShown);
  });
  chrome.tabs.onRemoved.addListener((id) => {
    if (id === tabId) idle(DEFAULT_IDLE);
  });

  // A multi-step form that swaps its step in place (no navigation): the page says so, and the new step is read
  // again. Scanning only reads (answers come from jobwatch, nothing is drafted), so it is safe to repeat; if the
  // new step has no fields yet, the person is asked to scan once it is there.
  async function stepChanged() {
    if (!state || busy) return;
    const old = state;
    const id = tabId;
    await scan();
    if (state === old && id === tabId) idle(CHANGED);
  }

  chrome.runtime.onMessage.addListener((msg, sender) => {
    if (msg && msg.type === 'formChanged' && sender.tab && sender.tab.id === tabId) stepChanged();
    if (msg && msg.type === 'suggestion' && sender.tab && sender.tab.id === tabId) suggestionChanged(`${sender.frameId}:${msg.id}`, msg.how);
    if (msg && msg.type === 'answered' && state && sender.tab && sender.tab.id === tabId) {
      for (const item of JW.answeredOnPage(state.items, sender.frameId, msg.fields)) redraw(item);
    }
    // the page confirmed the application: stop saying what to press, before jobwatch has finished recording it
    if (msg && msg.type === 'sent' && state && msg.tabId === tabId) {
      state.sent = true;
      drawSummary();
    }
    if (msg && msg.type === 'toast' && (!tabId || msg.tabId === tabId)) {
      toast(msg.text, msg.ok);
      if (msg.recorded) recordedCard(msg.recorded);
    }
    if (msg && JW.progressIsMine(msg, importing) && $('progress')) $('progress').textContent = msg.text;
    if (msg && msg.type === 'listRead' && msg.tabId === tabId && !busy && homeShown !== null) home(homeShown);
  });
  chrome.storage.onChanged.addListener((changes, area) => {
    if (area === 'local' && changes.settings && !busy && !state) init();
    // drafting turned on in Settings with a form already read: its questions are drafted now, no Rescan needed
    // (while the sure answers go in, too: the drafts fill other fields)
    if (area === 'local' && changes.autoDraft && changes.autoDraft.newValue === true && state && (!busy || state.filling)) { state.ask = null; suggestNow(); }
    if (area === 'local' && changes.passiveSeen && !busy && !state && !replyState && !resultState && homeShown !== null) home(homeShown); // the badge
  });

  $('options').addEventListener('click', (e) => {
    e.preventDefault();
    chrome.runtime.openOptionsPage();
  });

  async function init() {
    await checkPairing();
    idle(DEFAULT_IDLE);
    if (!tabId) tabId = ((await chrome.tabs.query({ active: true, currentWindow: true }))[0] || {}).id || null;
    showRecorded();
  }

  init();
})();
