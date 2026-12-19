/* Copied from chrome-extension/panel-home.js by scripts/try_demo.py build: don't edit here. */
/** The side panel's views: the lead card, the action tiles, and the results of Read posting, Draft reply, the ATS check and Cover letter. Loaded before sidepanel.js (sidepanel.html), sharing its top-level names. */
'use strict';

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

