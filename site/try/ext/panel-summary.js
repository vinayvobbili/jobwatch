/* Copied from chrome-extension/panel-summary.js by scripts/try_demo.py build: don't edit here. */
/** The side panel's summary of a read form: the questions left blank, the counts, the grouped rows. Loaded before sidepanel.js (sidepanel.html), sharing its top-level names. */
'use strict';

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
          : it.left ? h('span', { class: 'reason', textContent: it.left })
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
          title: 'Read the form again: after the page adds an entry, empties a field or shows new questions, or after you change something there. Once you have pressed Fill on this page, Rescan also fills what it finds left', onclick: () => scan(true) })),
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
      h('div', { class: 'hint', textContent: "To add list entries jobwatch presses only a section's Add or Add Another; Save, Continue and Submit are yours." }),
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
        h('div', { class: 'meta', textContent: `Sends ${n === 1 ? 'the question' : 'the questions'}, the posting, your resume, stories and a few past answers to ${where}. Answers go in the form marked for you to check, then you submit.` }),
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
    const letter = coverItem(); // the cover letter field has its own card too (panel-cover.js)
    const rest = items.filter((it) => it !== card && it !== letter && !it.waiting); // a waiting answer is on its own card, not a row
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
        letter ? h('div', { class: 'rows rtight' }, coverCard()) : null,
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

