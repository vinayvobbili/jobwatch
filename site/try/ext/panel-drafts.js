/* Copied from chrome-extension/panel-drafts.js by scripts/try_demo.py build: don't edit here. */
/** The side panel's scan, and the answers it drafts or holds for a click. Loaded before sidepanel.js (sidepanel.html), sharing its top-level names. */
'use strict';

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
    // a frame from another site the person sees and jobwatch can't read: offered to allow, that site alone (panel-frames.js)
    globalThis.JWFrames.offer(r.blocked, () => scan(false, press));
    if (!r.ok) return failed(r.error);
    await holdWaiting(r.items);
    const { queue, ask, pay } = await draftQueue(r.items, scanId, fresh);
    if (scanId !== tabId) return;
    // Rescan on a page Fill was already pressed on fills what it finds left, as that press would: no second press
    if (fresh && !press && filledPage === writtenAt) press = true;
    state = r;
    state.lacking = r.certNeeds || []; // what only the person can give: a certificate file jobwatch has none of
    state.res = { build: null };
    state.ask = ask || null;
    state.run = null;
    markCover(state); // a cover letter field gets its own card (panel-cover.js)
    render();
    settleResume(press === true); // first: a resume it starts building is held, and goes in once built
    settleCover();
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
  let filledPage = ''; // the `writtenAt` of the page Fill was last pressed on: a Rescan there fills what it finds left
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

