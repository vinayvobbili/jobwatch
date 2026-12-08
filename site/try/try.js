/**
 * The try page's side panel and tour. The form inside the frame runs the extension's own page.js and logic.js
 * (copied into ext/ by scripts/try_demo.py); this file stands in for the side panel and the jobwatch server, with
 * the canned answers in data.js. Nothing here makes a request or stores anything: close the tab and it is gone.
 */
(function () {
  'use strict';
  const D = globalThis.TRY_DATA;
  const $ = (id) => document.getElementById(id);
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;

  function h(tag, props, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (v == null || v === false) continue;
      if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else if (k in el && !k.includes('-')) el[k] = v;
      else el.setAttribute(k, v);
    }
    el.append(...kids.flat(Infinity).filter((k) => k != null && k !== false));
    return el;
  }
  const pip = (mood, width) => globalThis.JWPip.mascot(mood, width);

  const frame = $('form-frame');
  const win = () => frame.contentWindow;
  const page = () => win().JWPage;
  const JW = () => win().JW;

  // ---- the tour's state ------------------------------------------------------------------------------------------

  let s; // this run of the tour
  const ORDER = ['initech', 'globex'];

  function fresh() {
    return { app: 'initech', step: 1, items: [], filled: 0, typed: new Set(), busy: null, past: [], draft: '', sentView: null, ended: false };
  }
  const app = () => D.apps[s.app];

  // ---- Pip, the coach ----------------------------------------------------------------------------------------------

  function coach(mood, ...text) {
    $('coach-pip').replaceChildren(pip(mood, 86));
    const b = $('coach-text');
    b.replaceChildren(...text);
    b.style.animation = 'none';
    void b.offsetWidth;
    b.style.animation = '';
  }
  const strong = (t) => h('b', { textContent: t });

  // ---- the rail and the counters -----------------------------------------------------------------------------------

  function rail() {
    for (const li of document.querySelectorAll('#rail li')) {
      const n = Number(li.dataset.step);
      li.className = n < s.step ? 'done' : n === s.step ? 'now' : '';
      li.setAttribute('aria-current', n === s.step ? 'step' : 'false');
    }
  }

  function counters(bump) {
    $('n-filled').textContent = String(s.filled);
    $('n-typed').textContent = String(s.typed.size);
    if (bump) {
      const t = $(bump).closest('.tile');
      t.classList.remove('bump');
      void t.offsetWidth;
      t.classList.add('bump');
    }
  }

  // ---- loading a form ------------------------------------------------------------------------------------------------

  function load(key) {
    s.app = key;
    s.items = [];
    s.sentView = null;
    s.typed = new Set();
    const a = D.apps[key];
    $('addr').textContent = `🔒 careers.${a.company.toLowerCase()}.example/jobs/${a.title.toLowerCase().replace(/[^a-z]+/g, '-')}/apply`;
    $('peek-btn').textContent = `🔍 Peek: what can ${a.company}'s page see?`;
    frame.src = a.page;
  }

  frame.addEventListener('load', () => {
    if (!win().JWPage) return;
    themeFrame();
    page().watch(); // the person's own Submit, as the extension watches it
    // the visitor's own changes to the form, for the "fields you changed" count: a script's typing isn't trusted, and
    // a radio Fill clicks (whose change Chrome marks trusted) happens while Fill runs
    const mine = (e) => { if (e.isTrusted && e.target.name && !s.busy) { s.typed.add(e.target.name); counters('n-typed'); } };
    win().document.addEventListener('input', mine, true);
    win().document.addEventListener('change', mine, true);
    counters();
    render();
    if (!$('peek').hidden) peek();
    if (s.app === 'initech') {
      coach('waving', 'Hi, I\'m Pip. This is a made-up application at a made-up company. Press ', strong('Fill this application'), ' in the side panel and watch the form.');
    } else {
      coach('curious', 'A new company with new questions. Press ', strong('Fill this application'), ' again and watch what your Initech answers give this one.');
    }
  });

  // ---- filling ---------------------------------------------------------------------------------------------------

  const keyOf = (question, table) => Object.keys(table).find((k) => question.toLowerCase().includes(k));

  async function fill() {
    if (s.busy) return;
    s.busy = { since: Date.now(), done: 0, total: 0 };
    render();
    coach('busy', 'Reading the form, then filling what jobwatch is sure of from your details...');
    const scan = await page().scan();
    const a = app();
    const items = JW().buildPlan(scan.fields, D.details, s.past, { resume: D.resume.name, noAi: scan.noAi,
      pay: { value: a.pay.value, why: a.pay.why, panel: a.pay.why } });
    const hold = JW().holdChoice({});
    for (const it of items) {
      if (JW().waitsForClick(it, hold)) it.waiting = true;
      // a question jobwatch would draft: here the answer is pre-written (data.js)
      const k = it.kind === 'textarea' && JW().autoDraftable(it, false) ? keyOf(it.question, a.drafts) : null;
      if (k) Object.assign(it, { source: 'draft', value: a.drafts[k].answer, draft: true });
      const c = it.aiRule === 'own' ? keyOf(it.question, a.cues) : null;
      if (it.aiRule === 'own') it.cues = c ? a.cues[c] : [];
      if (it.earlier) it.alike = JW().similarity(it.question, it.earlier.question);
    }
    s.items = items;
    const sure = items.filter((it) => JW().willFill(it) && !it.waiting);
    const drafts = items.filter((it) => it.draft);
    s.busy.total = sure.length + drafts.length;
    for (const it of sure) {
      await put(it);
      await wait(calm ? 60 : 330);
    }
    for (const it of drafts) {
      await put(it, { fact: '', essay: true });
      await wait(calm ? 60 : 330);
    }
    s.busy = null;
    if (s.app === 'initech') s.step = 2;
    rail();
    render();
    const waiting = items.filter((it) => it.waiting).length;
    if (s.app === 'initech') {
      coach('focused', `${s.filled} fields filled. The salary waits for your click${waiting ? ' (in the panel)' : ''}, two questions are yours alone, and the project answer is a draft. `,
        strong('Change the draft on the form'), ' (add a result, cut a line), then press ', strong('Submit application'), '.');
    } else {
      const zone = items.find((it) => it.source === 'past');
      const essay = items.find((it) => it.earlier);
      coach('hopeful', zone ? `Your time zone answer, "${JW().oneLine(zone.value)}", came straight back from Initech's form. ` : 'Answer a short question once and it comes back on the next form. ',
        essay ? 'Your Initech project answer went along with the new question as support for the draft: see it in the panel.' : '',
        ' Pay is from Globex\'s own range, never from what you put before.');
      $('end').hidden = false;
      // the point of the tour: bring the earlier answer into view in the panel, and light it up
      const box = $('pbody').querySelector('.earlier');
      if (box) {
        $('pbody').scrollTo({ top: box.closest('.row').offsetTop - 10, behavior: calm ? 'auto' : 'smooth' });
        box.classList.add('lit');
      }
    }
  }

  /** One answer onto the form through page.js, and into the counters. */
  async function put(it, suggest) {
    const item = { id: it.id, kind: it.kind, value: it.value, source: it.source, suggest };
    if (it.kind === 'file') item.resume = { name: D.resume.name, type: D.resume.type, b64: btoa(D.resume.text) };
    const [r] = await page().fill([item]);
    it.result = r;
    if (r && r.ok) {
      if (suggest) it.onPage = true;
      s.filled += 1;
      counters('n-filled');
      page().reveal(it.id);
    }
    if (s.busy) s.busy.done += 1;
    render();
    return r;
  }

  async function putWaiting(it) {
    if (!String(it.value || '').trim()) return toast('Nothing to put in: type an amount first.');
    // as the extension does: the pay goes in marked, with its reason on hover
    const r = await put(it, { why: it.payWhy || '' });
    if (r && r.ok) it.waiting = false;
    else toast(`The page didn't take it: ${(r && r.error) || 'no answer'}.`);
    render();
  }

  // ---- messages from page.js (through stub.js) -----------------------------------------------------------------------

  const byId = (id) => s.items.find((it) => it.id === id);

  function onMessage(m) {
    if (!m || !s) return;
    if (m.type === 'suggestion') {
      const it = byId(m.id);
      if (!it) return;
      if (m.how === 'edited') {
        it.mine = true;
        it.onPage = false;
        if (it.draft && s.app === 'initech') coach('eager', 'That\'s your version now. jobwatch keeps what you send, so the next draft can start from it. Press ', strong('Submit application'), ' when it reads right.');
      } else if (m.how === 'confirmed') it.onPage = false;
      else if (m.how === 'undone') { it.onPage = false; it.result = null; s.filled = Math.max(0, s.filled - 1); counters(); }
      else if (m.how === 'redraft') toast('No model in this demo. In jobwatch, Draft again asks your model for a new one.');
      render();
    } else if (m.type === 'captured') {
      s.captured = m;
    }
  }

  // the employer's own Submit: the form went (nowhere: it's made up)
  function onEmployerSent(answers) {
    setTimeout(() => sent(answers), 60); // page.js's capture is on its way through the stub
  }

  function sent(answers) {
    const pairs = (s.captured && s.captured.pairs) || [];
    const essay = s.items.find((it) => it.draft);
    const final = essay ? (pairs.find((p) => p.question === essay.question) || {}).answer || '' : '';
    s.sentView = { answers, pairs, essay, final };
    if (s.app === 'initech') {
      // what jobwatch keeps, offered to the next form: every answered question page.js read as sent (never the
      // voluntary ones), with the company it was written for
      s.past = pairs.map((p) => ({ ...p, company: app().company, title: app().title, applied_at: new Date().toISOString().slice(0, 10) }));
      s.draft = essay ? essay.value : '';
      s.final = final;
      s.step = 3;
      coach('cheering', 'Sent! Well, not really: it\'s a made-up company and nothing left this tab. Below the form\'s thank-you, the panel shows what jobwatch keeps for next time.');
    } else {
      s.ended = true;
      coach('celebrating', 'Two applications, and the second started from the first. That\'s the idea: ', strong('every edit you make teaches the next one.'));
      $('end').hidden = false;
      $('end').scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'center' });
    }
    rail();
    render();
    confetti();
  }

  // ---- what changed between the draft and what was sent -------------------------------------------------------------

  /** The sent text, word by word, with the words the visitor added marked: a plain longest-common-run comparison. */
  function marked(before, after) {
    const a = before.split(/\s+/).filter(Boolean), b = after.split(/\s+/).filter(Boolean);
    const n = a.length, m = b.length;
    const L = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
    for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) L[i][j] = a[i] === b[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
    const out = [];
    let added = 0;
    for (let i = 0, j = 0; j < m;) {
      if (i < n && a[i] === b[j]) { out.push(`${b[j]} `); i++; j++; }
      else if (i < n && L[i + 1][j] >= L[i][j + 1]) i++;
      else { out.push(h('mark', { className: 'mine', textContent: b[j] }), ' '); added++; j++; }
    }
    return { nodes: out, added };
  }

  /** An earlier answer as jobwatch sends it with a new question: the employer it was written for taken out. */
  const scrub = (text, company) => text.replace(new RegExp(`\\b${company}(?:'s)?\\b`, 'gi'), '[the employer]');

  // ---- the panel ---------------------------------------------------------------------------------------------------

  function render() {
    if (!s) return;
    const body = $('pbody');
    const a = app();
    const parts = [h('div', { className: 'where' }, '📄 ', h('b', { textContent: a.title }), ` at ${a.company}`)];
    if (s.sentView) parts.push(...sentCards());
    else if (!s.items.length) parts.push(startCard());
    else parts.push(summaryCard(), waitingCard(), ...groups());
    body.replaceChildren(...parts.filter(Boolean));
    // a new view (another form, the plan, what was sent) starts at its top and rises in; a redraw of the same stays put
    const view = `${s.app}:${s.sentView ? 'sent' : s.items.length ? 'plan' : 'start'}`;
    body.classList.toggle('turn', view !== lastView);
    if (view !== lastView) body.scrollTop = 0;
    lastView = view;
    if (!$('peek').hidden) peek();
  }
  let lastView = '';

  function startCard() {
    const busy = s.busy;
    return h('div', { className: 'card lead' },
      h('div', { className: 'pipnote' }, pip(busy ? 'reading' : 'ready', 64),
        h('div', {}, h('div', { className: 'sline', textContent: busy ? 'Reading the form...' : 'Ready when you are' }),
          h('div', { className: 'meta', textContent: 'jobwatch fills only empty fields and never presses the page\'s buttons.' }))),
      busy ? working() : h('button', { id: 'fill', className: 'go big', textContent: '✨ Fill this application', onclick: fill }));
  }

  function working() {
    const b = s.busy;
    return h('div', { className: 'working', role: 'status' }, h('span', { className: 'spinner', 'aria-hidden': 'true' }),
      h('span', { textContent: b.total ? `Filling ${Math.min(b.done + 1, b.total)} of ${b.total}` : 'Reading the form' }),
      h('span', { className: 'elapsed', 'data-since': String(b.since), textContent: `${((Date.now() - b.since) / 1000).toFixed(1)} s` }));
  }

  function summaryCard() {
    const items = s.items;
    const filled = items.filter((it) => it.result && it.result.ok && !it.onPage).length;
    const marked = items.filter((it) => it.onPage).length;
    const waiting = items.filter((it) => it.waiting).length;
    const need = items.filter((it) => !(it.result && it.result.ok) && !it.waiting && !it.filled && !it.value).length;
    const line = [filled ? `${filled} filled` : '', marked ? `${marked} suggested to check` : '', waiting ? `${waiting} waiting for you` : '',
      need ? `${need} need${need === 1 ? 's' : ''} you` : ''].filter(Boolean).join(', ');
    const next = s.busy ? 'watch the form.' : waiting ? 'check the pay just below, then press Put in form.'
      : marked ? 'read the tagged answers on the form and change what you like, then press Submit application.'
        : 'press Submit application on the form when it reads right.';
    return h('div', { className: 'card lead' },
      h('div', { className: 'sline', textContent: line || 'Nothing left to fill.' }),
      h('div', { className: 'next' }, h('b', { textContent: 'Next: ' }), next),
      s.busy ? working() : null,
      h('div', { className: 'hint', textContent: 'jobwatch never presses the page\'s buttons: you do.' }));
  }

  function waitingCard() {
    const list = s.items.filter((it) => it.waiting);
    if (!list.length) return null;
    return h('div', { className: 'card', id: 'waiting' }, h('h3', {}, '💲 Waiting for your click', h('span', { className: 'n', textContent: String(list.length) })),
      list.map((it) => {
        const edit = h('input', { className: 'wval', type: 'text', value: it.value, 'aria-label': it.question, oninput: () => { it.value = edit.value; } });
        return h('div', {}, h('div', { className: 'q', textContent: it.question }), edit,
          h('div', { className: 'meta', textContent: it.why || it.payWhy }),
          h('button', { className: 'small put', textContent: 'Put in form', onclick: () => putWaiting(it) }));
      }));
  }

  const BADGE = { details: ['details', 'Your details'], resume: ['resume', 'Resume'], past: ['past', 'Past answer'], pay: ['pay', 'Pay suggestion'], draft: ['draft', 'Draft'] };

  function row(it, ...extra) {
    const [cls, word] = it.toModel ? ['trap', 'Yours to answer'] : it.ownWords ? ['own', 'Your own words'] : BADGE[it.source] || ['', 'Need you'];
    const shown = it.result && it.result.ok ? (it.result.picked || it.value) : '';
    const fresh = !it.drawn;
    it.drawn = true;
    return h('div', { className: fresh ? 'row new' : 'row', title: 'Show it on the form', onclick: () => page().reveal(it.id) },
      h('div', { className: 'q', textContent: it.question }),
      shown ? h('div', { className: 'v', textContent: JW().oneLine(String(shown)) }) : null,
      h('span', { className: `badge ${cls}`, textContent: it.source === 'past' && it.matched ? `${word} · ${it.matched.company}` : word }),
      ...extra);
  }

  function groups() {
    const items = s.items;
    const done = items.filter((it) => it.result && it.result.ok && !it.draft && it.source !== 'pay');
    const drafted = items.filter((it) => it.draft && it.result && it.result.ok);
    const yours = items.filter((it) => !(it.result && it.result.ok) && !it.waiting && !it.filled && !it.value);
    const check = items.filter((it) => !(it.result && it.result.ok) && !it.waiting && !it.filled && it.value && !it.draft);
    const card =(icon, title, list, fn, why) => list.length ? h('div', { className: 'card' },
      h('h3', {}, `${icon} ${title}`, h('span', { className: 'n', textContent: String(list.length) })),
      why ? h('div', { className: 'meta', textContent: why }) : null, list.map(fn)) : null;
    return [
      card('📝', 'Suggested: check them on the form', drafted, draftRow,
        'Put in the form marked "jobwatch suggested: check". Hover the tag for why. Demo: this draft was written in advance; in jobwatch your chosen model writes it.'),
      card('🔍', 'Check these', check, (it) => row(it, h('div', { className: 'meta', textContent: it.why || 'Check it before it goes in.' }),
        h('button', { className: 'small put', textContent: 'Use', onclick: (e) => { e.stopPropagation(); put(it); } }))),
      card('🙋', 'Need you', yours, needRow),
      card('✅', 'Filled', done, (it) => row(it, it.source === 'past' && it.matched
        ? h('div', { className: 'meta', textContent: `Your answer to "${it.matched.question}" on ${it.matched.company}'s form, ${Math.round(it.matched.score * 100)}% alike.` }) : null)),
    ];
  }

  function draftRow(it) {
    const extra = [];
    if (it.mine) extra.push(h('div', { className: 'meta', style: 'color: var(--good); font-weight: 600', textContent: '✍️ Changed by you: your words now.' }));
    if (it.earlier) extra.push(...earlierBox(it));
    return row(it, ...extra);
  }

  /** The essay that carries over: shown to start from, sent as support, never pasted. */
  function earlierBox(it) {
    const e = it.earlier;
    const text = scrub(e.answer, e.company);
    const nodes = s.draft && s.final ? marked(scrub(s.draft, e.company), text) : { nodes: [text], added: 0 };
    return [
      h('div', { className: 'meta', textContent: `Found: your answer to "${e.question}" on ${e.company}'s form (${Math.round((it.alike || 0) * 100)}% alike). An essay is never pasted in: jobwatch sends it to your model as support for this draft, with "${e.company}" taken out:` }),
      h('div', { className: 'earlier' }, nodes.nodes),
      nodes.added ? h('div', { className: 'meta', textContent: `Highlighted: the ${nodes.added} word${nodes.added === 1 ? '' : 's'} you added. From now on they inform drafts for questions like this one.` }) : null,
      h('details', { className: 'sample', onclick: (ev) => ev.stopPropagation() }, h('summary', { textContent: 'What an earlier answer changes (sample)' }),
        h('div', { className: 'meta', textContent: 'Two samples written for this demo, not made from your edit: the kind of difference a real answer of yours makes.' }),
        h('div', { className: 'lbl', textContent: 'Without an earlier answer' }), h('div', { className: 'txt', textContent: D.samples.without }),
        h('div', { className: 'lbl', textContent: 'With one that names a result' }), h('div', { className: 'txt with', textContent: D.samples.with })),
    ];
  }

  function needRow(it) {
    if (it.toModel) return row(it, h('div', { className: 'meta trapline', textContent: 'Yours to answer: its words are aimed at an AI, so jobwatch does nothing with it.' }));
    if (it.ownWords) {
      return row(it, h('div', { className: 'meta warnline', textContent: 'Yours to write, in your own words. From your stories and resume (shown only here):' }),
        h('ul', { className: 'cues' }, (it.cues || []).map((c) => h('li', { textContent: c }))));
    }
    if (it.kind === 'checkbox') return row(it, h('div', { className: 'meta', textContent: 'A consent is yours to give: jobwatch never ticks it or drafts it.' }));
    if (s.app === 'initech' && /time zone/i.test(it.question)) {
      return row(it, h('div', { className: 'meta warnline', textContent: 'No answer in jobwatch yet. Type one on the form (say, "Mountain Time") and watch the next application.' }));
    }
    return row(it, h('div', { className: 'meta', textContent: 'No answer in jobwatch: type one on the form.' }));
  }

  function sentCards() {
    const v = s.sentView;
    const kept = new Set(v.pairs.map((p) => p.question));
    const cards = [h('div', { className: 'card lead' }, h('div', { className: 'pipnote' }, pip('celebrating', 64),
      h('div', {}, h('div', { className: 'sline', textContent: `Sent to ${app().company}` }),
        h('div', { className: 'meta', textContent: 'Made up: nothing left this tab. In jobwatch, the job is now marked applied.' }))))];
    cards.push(h('div', { className: 'card' }, h('h3', {}, '📤 What you sent', h('span', { className: 'n', textContent: String(v.answers.length) })),
      h('ul', { className: 'sent' }, v.answers.map((p) => h('li', {}, h('b', { textContent: `${p.question}: ` }), JW().oneLine(p.answer).slice(0, 90),
        kept.has(p.question) || /resume/i.test(p.question) ? null : h('span', { className: 'not', textContent: ' (not kept: voluntary)' }))))));
    if (v.essay) {
      const draft = v.essay.value;
      const diff = v.final && v.final !== draft ? marked(draft, v.final) : null;
      cards.push(h('div', { className: 'card' }, h('h3', {}, '✍️ Your edit'),
        diff ? [h('div', { className: 'earlier' }, diff.nodes), h('div', { className: 'meta', textContent: `Highlighted: what you added to the draft (${diff.added} word${diff.added === 1 ? '' : 's'}).` })]
          : h('div', { className: 'meta', textContent: v.final ? 'You sent the draft as it was. It still counts: next time it supports the draft.' : 'You left it empty.' })));
    }
    cards.push(h('div', { className: 'card' }, h('h3', {}, '🧠 Kept for next time', h('span', { className: 'n', textContent: String(v.pairs.length) })),
      h('div', { className: 'meta', textContent: 'Every answer you sent, but the voluntary self-identification ones. A short answer comes back on the same question; an essay only informs a new draft, never pasted. Pay, legal, self-identification and consent answers never go into a draft.' })));
    if (s.app === 'initech') cards.push(h('button', { className: 'go big', id: 'next-app', textContent: 'Next application: Globex →', onclick: () => { load('globex'); } }));
    else cards.push(h('button', { className: 'go big', textContent: 'How do I get it? ↓', onclick: () => $('end').scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'center' }) }));
    return cards;
  }

  // ---- the peek ----------------------------------------------------------------------------------------------------

  function peek() {
    const v = win().employerView ? win().employerView() : null;
    if (!v) return;
    const co = app().company;
    const li = (icon, ...kids) => h('li', {}, h('span', { textContent: icon }), h('span', {}, ...kids));
    $('peek').replaceChildren(pip('detective', 84), h('div', {},
      h('ul', {},
        li('📝', `The answers in its boxes, as if you had typed them: it is ${co}'s form.`),
        li('🏷️', v.hosts ? [`Beside each of the ${v.hosts} tagged field${v.hosts === 1 ? '' : 's'}, an empty box:`, h('pre', { textContent: v.sample }),
          `Its shadowRoot reads `, h('code', { textContent: v.shadowRoot }), ': closed, so the tag, its why and your resume lines are out of the page\'s reach.']
          : 'No tags yet: press Fill this application, then look again.'),
        li('🖊️', v.outlines ? [`An outline on ${v.outlines} tagged box${v.outlines === 1 ? '' : 'es'}: `, h('code', { textContent: v.outline })] : 'No outlines yet.'),
        li('🔎', 'The word "jobwatch" anywhere in its page: ', h('b', { textContent: v.saysJobwatch ? 'yes' : 'no' })),
        li('🧩', 'The side panel: nothing. It is Chrome\'s, beside the page, not in it.')),
      h('p', { className: 'small-print', textContent: `Read just now by ${co}'s own script. In Chrome the extension's script also runs apart from the page's scripts; in this demo they share the page, so this shows what the page's markup gives away.` })));
  }

  $('peek-btn').addEventListener('click', () => {
    const p = $('peek');
    p.hidden = !p.hidden;
    $('peek-btn').setAttribute('aria-expanded', String(!p.hidden));
    if (!p.hidden) peek();
  });

  // ---- touches -----------------------------------------------------------------------------------------------------

  let toastTimer = 0;
  function toast(text) {
    document.querySelector('.toast')?.remove();
    const t = h('div', { className: 'toast', role: 'status', textContent: text });
    document.body.append(t);
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.remove(), 4200);
  }

  function confetti() {
    if (calm) return;
    const box = $('confetti');
    const colors = ['var(--accent)', 'var(--accent-2)', 'var(--good)', 'var(--warn)', '#ec4899'];
    box.replaceChildren(...Array.from({ length: 70 }, (_, i) => h('i', { style: `left:${Math.random() * 100}%;background:${colors[i % colors.length]};animation-delay:${Math.random() * .5}s;animation-duration:${1.4 + Math.random()}s` })));
    setTimeout(() => box.replaceChildren(), 2600);
  }

  // the elapsed seconds beside a spinner
  setInterval(() => {
    for (const el of document.querySelectorAll('.elapsed[data-since]')) el.textContent = `${((Date.now() - Number(el.dataset.since)) / 1000).toFixed(1)} s`;
  }, 100);

  // ---- theme: System, Light or Dark, for this tab only ------------------------------------------------------------

  let theme = 'system';
  const dark = matchMedia('(prefers-color-scheme: dark)');
  const isDark = () => theme === 'dark' || (theme === 'system' && dark.matches);

  function themeFrame() {
    try { win().document.documentElement.dataset.theme = isDark() ? 'dark' : 'light'; } catch { /* loading */ }
  }

  function setTheme(choice) {
    theme = choice;
    if (choice === 'system') delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = choice;
    for (const b of document.querySelectorAll('[data-theme-choice]')) b.setAttribute('aria-checked', String(b.dataset.themeChoice === choice));
    themeFrame();
  }
  for (const b of document.querySelectorAll('[data-theme-choice]')) b.addEventListener('click', () => setTheme(b.dataset.themeChoice));
  dark.addEventListener('change', themeFrame);

  // ---- narrow windows: a polite note -----------------------------------------------------------------------------------

  const narrow = matchMedia('(max-width: 1000px)');
  let dismissed = false;
  const fit = () => { $('narrow').hidden = dismissed || !narrow.matches; };
  narrow.addEventListener('change', fit);
  $('narrow-ok').addEventListener('click', () => { dismissed = true; fit(); });
  $('narrow-pip').append(pip('curious', 90));

  // ---- start and replay --------------------------------------------------------------------------------------------

  function start() {
    s = fresh();
    $('end').hidden = true;
    $('peek').hidden = true;
    $('peek-btn').setAttribute('aria-expanded', 'false');
    rail();
    counters();
    load('initech');
    window.scrollTo({ top: 0, behavior: calm ? 'auto' : 'smooth' });
  }
  $('replay').addEventListener('click', start);
  $('replay-end').addEventListener('click', start);

  $('head-pip').append(pip('waiting', 30));
  $('panel-pip').append(pip('waiting', 26));
  $('ext-pip').append(pip('waiting', 20));
  $('end-pip').append(pip('cheering', 150));
  fit();
  globalThis.JWTry = { onMessage, onEmployerSent, state: () => s, order: ORDER };
  start();
})();
