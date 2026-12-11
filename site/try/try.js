/**
 * The try page's tour: Pip's coaching, the progress rail, the counters, the peek and the notes under the window.
 * The form in the left frame runs the extension's page.js and logic.js; the right frame is the extension's own side
 * panel (sidepanel.html and sidepanel.js), copied into ext/ by scripts/try_demo.py. panel-bg.js stands in for the
 * extension's service worker and asks this file for what jobwatch would answer (data.js). Nothing here makes a
 * request or stores anything: close the tab and it is gone.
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
  const strong = (t) => h('b', { textContent: t });

  const frame = $('form-frame');
  const panel = $('panel-frame');
  const win = () => frame.contentWindow;
  const JW = () => win().JW;

  // ---- the tour's state --------------------------------------------------------------------------------------------

  let s;
  const fresh = () => ({ app: 'initech', step: 1, filled: 0, typed: new Set(), items: [], drafted: {}, past: [], sent: null, kept: null });
  const app = () => D.apps[s.app];
  const keyOf = (question, table) => Object.keys(table).find((k) => question.toLowerCase().includes(k));

  // ---- Pip, the coach ----------------------------------------------------------------------------------------------

  function coach(mood, ...text) {
    $('coach-pip').replaceChildren(pip(mood, 86));
    const b = $('coach-text');
    b.replaceChildren(...text);
    b.style.animation = 'none';
    void b.offsetWidth;
    b.style.animation = '';
  }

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

  // ---- loading a form ----------------------------------------------------------------------------------------------

  function load(key) {
    Object.assign(s, { app: key, items: [], sent: null, kept: null });
    const a = D.apps[key];
    $('addr').textContent = `🔒 ${a.url.replace(/^https:\/\//, '')}`;
    $('peek-btn').textContent = `🔍 Peek: what can ${a.company}'s page see?`;
    frame.src = a.page;
  }

  frame.addEventListener('load', () => {
    if (!win().JWPage || !s) return;
    themeFrames();
    // the visitor's own changes, for the "fields you changed" count: a script's typing isn't trusted, and a radio
    // Fill clicks (whose change Chrome marks trusted) is pressed while a fill is under way
    const mine = (e) => { if (e.isTrusted && e.target.name && !filling) { s.typed.add(`${s.app}:${e.target.name}`); counters('n-typed'); } };
    win().document.addEventListener('input', mine, true);
    win().document.addEventListener('change', mine, true);
    counters();
    if (!$('peek').hidden) peek();
    // a fresh side panel for each form, as when the icon is clicked on a new tab
    panel.src = `ext/sidepanel.html?tab=1&v=${Date.now()}`;
    if (s.app === 'initech') {
      coach('waving', 'Hi, I\'m Pip. This is a made-up application at a made-up company, with the real jobwatch side panel beside it. Press ',
        strong('Fill this application'), ' in the panel.');
    } else {
      coach('curious', 'A new company with new questions. Press ', strong('Fill this application'), ' again and watch what your Initech answers give this one.');
    }
  });

  panel.addEventListener('load', () => {
    if (!panel.contentWindow.JWDemoBg) return;
    themeFrames();
    panel.dataset.app = s.app; // which form this panel is for (the browser test waits on it)
  });

  // ---- what jobwatch would answer (asked by panel-bg.js) -------------------------------------------------------------

  /** /ext/context: the applicant details, the answers kept from earlier applications, the pay figure, the resume. */
  function context() {
    const a = app();
    return { applicant: D.details, answers: s.past, resume: { name: D.resume.name }, pay: { value: a.pay.value, why: a.pay.why, panel: a.pay.why } };
  }

  /** The resume as background.js hands it to page.js. */
  const resumeFile = () => ({ name: D.resume.name, type: D.resume.type, b64: btoa(D.resume.text) });

  /** /ext/draft, pre-written: the question's canned draft, or cues for one asking for your own words, or nothing. */
  async function draft(question, facts) {
    await wait(calm ? 50 : 420); // one at a time, so each can be seen landing
    const rule = JW().aiRule(question, facts.help || '', facts.options || []);
    if (rule === 'own') {
      const k = keyOf(question, app().cues);
      return { answer: '', fact: '', blocked: 'own', cues: k ? app().cues[k] : [] };
    }
    if (rule) return { answer: '', fact: '', blocked: rule, cues: [] };
    const k = keyOf(question, app().drafts);
    if (!k) return { answer: '', fact: '' }; // nothing in the resume, stories or past answers supports one
    const d = app().drafts[k];
    if (!d.from) { s.drafted[question] = d.answer; return { answer: d.answer, fact: d.fact || '' }; }
    // drafted from an earlier answer: named on the tag the way jobwatch names it (pastfacts.source)
    const past = s.past.find((p) => /production systems/i.test(p.question));
    if (!past) return { answer: '', fact: '' };
    const fact = `Your earlier answer to "${past.question}": "${past.answer}"`;
    const answer = past.answer === d.from ? d.answer : past.answer; // no model here to reword your own words
    s.carried = { question, from: past, answer, reworded: answer !== past.answer };
    // the panel drafts after its Fill press, so the notes may already be up: draw them again with this draft
    if (document.querySelector('.notes-title')) setTimeout(carried, 0);
    return { answer, fact };
  }

  // ---- what the panel did --------------------------------------------------------------------------------------------

  let filling = false;

  function planned(items) {
    s.items = items;
    coach('busy', s.app === 'initech'
      ? 'The panel read the form, and the answers are going in, the drafts tagged for you to check.'
      : 'Read. Watch the questions Initech also asked as the answers go in.');
  }

  const fillStart = () => { filling = true; };

  function filled(items, results) {
    filling = false;
    const ok = results.filter((r) => r.ok).length;
    if (ok) { s.filled += ok; counters('n-filled'); }
    const theFill = items.length > 1 || !['draft', 'pay', 'held'].includes(items[0] && items[0].source);
    if (!theFill) return;
    if (s.app === 'initech') {
      s.step = 2;
      rail();
      coach('focused', 'Filled: the answers are on the form; the panel keeps only what needs you, like the two questions that are yours alone (one is a trap aimed at AI). Now ',
        strong('change a drafted answer'), ', say the years one, ',
        h('button', { className: 'small put', id: 'try-edit', textContent: `✍️ make it "${D.edit}"`, onclick: tryEdit }),
        ' or type your own, then press ', strong('Submit application'), '.');
    } else {
      coach('hopeful', 'Look at the years answer and the project answer on the form, then read ', strong('What carried over'), ' below the window.');
      carried();
    }
  }

  /** The tour's one-click edit: typed into Initech's years box for the visitor, and so theirs, not jobwatch's. */
  function tryEdit() {
    const box = win().document.querySelector('[name=years]');
    const item = s.items.find((it) => /production systems/i.test(it.question));
    const W = win();
    box.value = D.edit;
    box.dispatchEvent(new W.Event('input', { bubbles: true }));
    box.dispatchEvent(new W.Event('change', { bubbles: true }));
    if (item) win().JWPage.unmark(item.id.split(':').pop(), 'edited');
    s.typed.add(`${s.app}:years`);
    counters('n-typed');
    box.scrollIntoView({ behavior: calm ? 'auto' : 'smooth' });
  }

  function onMessage(m) {
    if (!m || !s) return;
    if (m.type === 'suggestion' && m.how === 'edited' && s.app === 'initech') {
      coach('eager', 'That\'s your version now. jobwatch keeps what you send, so the next draft can start from it. Press ',
        strong('Submit application'), ' on the form when it reads right.');
    }
    if (m.type === 'suggestion' && m.how === 'redraft') note('No model in this demo. In jobwatch, Draft again asks your model for a new one.');
  }

  // the employer's own Submit: the form went (nowhere: it's made up)
  function onEmployerSent(answers) { s.sentAnswers = answers; }

  /** jobwatch recorded the application (panel-bg.js, as background.js does once the page shows its thank-you). */
  function recorded(sent) {
    s.kept = sent.pairs;
    if (s.app === 'initech') {
      s.past = sent.pairs.map((p) => ({ ...p, company: app().company, title: app().title, applied_at: new Date().toISOString().slice(0, 10) }));
      s.step = 3;
      coach('cheering', 'Sent! Well, not really: it\'s a made-up company and nothing left this tab. The panel says what jobwatch kept; below the window, what you sent and what you changed.');
      sentNotes();
    } else {
      coach('celebrating', 'Two applications, and the second started from the first. That\'s the idea: ', strong('every edit you make teaches the next one.'));
      $('end').hidden = false;
      $('end').scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'center' });
    }
    rail();
    confetti();
  }

  // ---- the notes under the window ------------------------------------------------------------------------------------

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

  const card = (icon, title, ...body) => h('div', { className: 'card' }, h('h3', {}, `${icon} ${title}`), ...body);

  function sentNotes() {
    const kept = new Set(s.kept.map((p) => p.question));
    const answers = s.sentAnswers || [];
    const edits = Object.entries(s.drafted).map(([q, draft]) => {
      const now = (s.kept.find((p) => p.question === q) || {}).answer || '';
      if (!now || now === draft) return null;
      const d = marked(draft, now);
      return h('div', { className: 'edit' }, h('div', { className: 'q', textContent: q }), h('div', { className: 'earlier' }, d.nodes));
    }).filter(Boolean);
    $('notes').replaceChildren(h('div', { className: 'notegrid' },
      card('📤', 'What you sent', h('ul', { className: 'sent' }, answers.map((p) => h('li', {}, h('b', { textContent: `${p.question}: ` }), JW().oneLine(p.answer).slice(0, 80),
        kept.has(p.question) || /resume/i.test(p.question) ? null : h('span', { className: 'not', textContent: ' (not kept: voluntary)' }))))),
      card('✍️', 'What you changed', edits.length ? [edits, h('div', { className: 'meta', textContent: 'Highlighted: your words. jobwatch keeps the answer as you sent it.' })]
        : h('div', { className: 'meta', textContent: 'You sent the drafts as they were. They still count: next time they support new drafts.' }),
      h('button', { className: 'go big', id: 'next-app', textContent: 'Next application: Globex →', onclick: () => { $('notes').replaceChildren(); load('globex'); window.scrollTo({ top: 0, behavior: calm ? 'auto' : 'smooth' }); } }))));
  }

  function carried() {
    const c = s.carried;
    const essayQ = Object.keys(s.drafted).find((q) => /proud of/i.test(q));
    const essay = s.past.find((p) => p.question === essayQ);
    const parts = [];
    if (c) {
      parts.push(card('🔁', 'Your years answer', h('div', { className: 'meta', textContent: `On Initech's form you sent:` }), h('div', { className: 'earlier', textContent: c.from.answer }),
        h('div', { className: 'meta', textContent: `Globex asks "${c.question}": not the same words, so it isn't pasted. jobwatch drafts from your answer, and the tag on the form says so on hover:` }),
        h('div', { className: 'earlier with', textContent: c.answer }),
        h('div', { className: 'meta', textContent: c.reworded ? 'Drafted for this demo in advance from the suggested edit; in jobwatch your model writes it from whatever you sent.'
          : 'No model in this page, so the draft is your Initech words as they were; in jobwatch your model words it for the new question.' })));
    } else if (s.past.some((p) => /production systems/i.test(p.question) && p.answer)) {
      parts.push(card('🔁', 'Your years answer', h('div', { className: 'meta', textContent: 'Being drafted from what you sent Initech...' })));
    } else {
      parts.push(card('🔁', 'Your years answer', h('div', { className: 'meta', textContent: 'You cleared it on Initech\'s form, so there was nothing to draft from. Replay and change it instead.' })));
    }
    if (essay) {
      const draft = s.drafted[essayQ] || '';
      const d = marked(scrub(draft, 'Initech'), scrub(essay.answer, 'Initech'));
      parts.push(card('📝', 'Your project answer', h('div', { className: 'meta', textContent: 'An essay is never pasted in. jobwatch sends it to your model as support for the new draft, with "Initech" taken out:' }),
        h('div', { className: 'earlier' }, d.nodes),
        d.added ? h('div', { className: 'meta', textContent: `Highlighted: the ${d.added} word${d.added === 1 ? '' : 's'} you added. They now inform drafts for questions like this one.` }) : null,
        h('details', { className: 'sample' }, h('summary', { textContent: 'What an earlier answer changes (sample)' }),
          h('div', { className: 'meta', textContent: 'Two samples written for this demo, not made from your edit: the kind of difference a real answer of yours makes.' }),
          h('div', { className: 'lbl', textContent: 'Without an earlier answer' }), h('div', { className: 'txt', textContent: D.samples.without }),
          h('div', { className: 'lbl', textContent: 'With one that names a result' }), h('div', { className: 'txt with', textContent: D.samples.with }))));
    }
    parts.push(card('🚫', 'Never carried over', h('ul', { className: 'sent' },
      h('li', {}, h('b', { textContent: 'Pay: ' }), `from Globex's own posted range ($${app().pay.value.toLocaleString('en-US')}), waiting for your click.`),
      h('li', {}, h('b', { textContent: 'Work authorization: ' }), 'from your jobwatch details, never from an earlier form\'s draft.'),
      h('li', {}, h('b', { textContent: 'Consent: ' }), 'yours to tick, every time.'),
      h('li', {}, h('b', { textContent: 'Self-identification: ' }), 'never kept with an application at all.'))));
    $('notes').replaceChildren(h('h2', { className: 'notes-title', textContent: 'What carried over from Initech' }), h('div', { className: 'notegrid three' }, parts));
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
          'Its shadowRoot reads ', h('code', { textContent: v.shadowRoot }), ': closed, so the tag, its why and your resume lines are out of the page\'s reach.']
          : 'No tags right now: press Fill this application, then look again.'),
        li('🖊️', v.outlines ? [`An outline on ${v.outlines} tagged box${v.outlines === 1 ? '' : 'es'}: `, h('code', { textContent: v.outline })] : 'No outlines right now.'),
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
  setInterval(() => { if (!$('peek').hidden) peek(); }, 1500);

  // ---- touches -----------------------------------------------------------------------------------------------------

  let toastTimer = 0;
  function note(text) {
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

  // ---- theme: System, Light or Dark, for this tab only -------------------------------------------------------------

  let theme = 'system';
  const dark = matchMedia('(prefers-color-scheme: dark)');
  const isDark = () => theme === 'dark' || (theme === 'system' && dark.matches);

  function themeFrames() {
    try { win().document.documentElement.dataset.theme = isDark() ? 'dark' : 'light'; } catch { /* loading */ }
    try { if (panel.contentWindow.JWDemoBg) panel.contentWindow.JWDemoBg.setTheme(theme); } catch { /* loading */ }
  }

  function setTheme(choice) {
    theme = choice;
    if (choice === 'system') delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = choice;
    for (const b of document.querySelectorAll('[data-theme-choice]')) b.setAttribute('aria-checked', String(b.dataset.themeChoice === choice));
    themeFrames();
  }
  for (const b of document.querySelectorAll('[data-theme-choice]')) b.addEventListener('click', () => setTheme(b.dataset.themeChoice));
  dark.addEventListener('change', themeFrames);

  // ---- narrow windows: a polite note ---------------------------------------------------------------------------------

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
    $('notes').replaceChildren();
    $('peek-btn').setAttribute('aria-expanded', 'false');
    rail();
    counters();
    load('initech');
    window.scrollTo({ top: 0, behavior: calm ? 'auto' : 'smooth' });
  }
  $('replay').addEventListener('click', start);
  $('replay-end').addEventListener('click', start);

  $('head-pip').append(pip('waiting', 30));
  $('ext-pip').append(pip('waiting', 20));
  $('end-pip').append(pip('cheering', 150));
  fit();
  globalThis.JWTry = { url: () => app().url, onMessage, onEmployerSent, context, resumeFile, draft, planned, fillStart, filled, recorded, note, state: () => s,
    tryEdit, restart: start }; // the last two for the guided story (guide.js)
  start();
})();
