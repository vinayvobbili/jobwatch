/* Copied from chrome-extension/panel-resume.js by scripts/try_demo.py build: don't edit here. */
/** The side panel's resume card: the job's own resume, built, tracked and attached. Loaded before sidepanel.js (sidepanel.html), sharing its top-level names. */
'use strict';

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
    // no job: its name fits several jobs jobwatch has, and the person says which one this form is for
    const choosing = !!res.choose && !state.job && !building;
    const untracked = !state.job && state.kitReady && item.hold && !res.build && !choosing;
    const tag = building ? ['building', 'Building...'] : stuck || choosing ? ['none', 'None'] : { tailored: ['tailored', 'Tailored'], auto: ['auto', 'Auto draft'], general: ['general', 'General'], none: ['none', 'None'] }[label.tag];
    const fileName = item.value;
    const acts = [];
    if (fileName && !building) acts.push(h('button', { id: 'resume-open', class: 'small', textContent: 'Open', title: `Open ${fileName} to read it before you submit`, onclick: (e) => openResume(e.currentTarget) }));
    if (r && r.tailored && r.general && !building) {
      acts.push(item.which === 'general'
        ? h('button', { id: 'resume-swap', class: 'small', textContent: `Use the ${r.auto_draft ? 'auto draft' : 'tailored one'}`, onclick: () => swapResume('kept') })
        : h('button', { id: 'resume-swap', class: 'small', textContent: 'Use general resume', onclick: () => swapResume('general') }));
    }
    if (choosing) {
      for (const c of state.choices) acts.push(h('button', { class: 'small choice', textContent: [c.title, c.status, c.where].filter(Boolean).join(' · '), title: c.key, onclick: (e) => chooseJob(c.key, e.currentTarget) }));
      if (r) acts.push(h('button', { id: 'resume-general', class: 'small', textContent: 'Attach general resume', onclick: () => attachGeneral() }));
    } else if (stuck) {
      // a job jobwatch doesn't track: one press saves its posting and tailors, never a Try again that says the same
      acts.push(res.build === 'failed' && res.untracked
        ? h('button', { id: 'resume-build', class: 'small go', textContent: 'Save the posting and tailor one', onclick: () => { state.pressed = true; trackThenBuild(); } })
        : res.build === 'failed'
        ? h('button', { id: 'resume-retry', class: 'small go', textContent: 'Try again', onclick: () => buildResume() })
        : h('button', { id: 'resume-add-posting', class: 'small', textContent: 'Add the posting', title: 'Add this job to jobwatch, to paste its posting there', onclick: (e) => addPosting(e.currentTarget) }));
      if (r) acts.push(h('button', { id: 'resume-general', class: 'small', textContent: 'Attach general resume', onclick: () => attachGeneral() }));
    } else if (untracked) {
      acts.push(h('button', { id: 'resume-build', class: 'small', textContent: 'Save the posting and tailor one', onclick: () => { state.pressed = true; trackThenBuild(); } }));
    } else if (state.canTailor && !(r && r.tailored) && !building) acts.push(h('button', { id: 'resume-build', class: 'small', textContent: 'Tailor one now', onclick: () => buildResume() }));
    // an auto draft isn't attached until you say so: approve its headline and summary in jobwatch, or attach it anyway
    const held = label.tag === 'auto' && item.which !== 'general' && !item.checked && !item.removed;
    const inForm = !!(item.result && item.result.ok);
    if (stuck || untracked || choosing || item.listed) { /* its buttons are above, or the page has this very file: nothing to attach */ } else if (item.value && !building && (item.filled || held) && !(item.result && item.result.ok)) {
      const words = item.filled ? ['Attaching ours · Undo', 'Attach ours instead'] : ['Attaching it · Undo', 'Attach it anyway'];
      acts.push(h('button', { id: 'resume-use', class: `small use${item.accepted ? ' on' : ''}`, textContent: words[item.accepted ? 0 : 1],
        onclick: () => { item.accepted = !item.accepted; drawResume(); count(); } }));
    } else if (item.value && !building) {
      acts.push(item.result && item.result.ok
        ? h('button', { id: 'resume-remove', class: 'link', textContent: 'Remove from the form', onclick: (e) => removeResume(e.currentTarget) })
        : item.skipped
          ? h('button', { id: 'resume-undo', class: 'link', textContent: item.removed ? 'Attach it again' : 'Undo',
            onclick: () => { if (item.removed) return attachAgain(); item.skipped = false; drawResume(); count(); } })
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
      choosing ? h('div', { id: 'resume-choose', class: 'meta warnline', textContent: `jobwatch has ${state.choices.length} open jobs at ${state.choices[0].company} named ${state.choices[0].title}. Which one is this form for? Its own resume goes in, and jobwatch remembers the choice for this form.` }) : null,
      !building && !stuck && !choosing && fileName ? h('div', { id: 'resume-file', class: 'file', textContent: fileName }) : null,
      !building && !stuck && !choosing ? h('div', { id: 'resume-label', class: `meta${label.tag === 'tailored' ? '' : ' warnline'}`, textContent: label.text }) : null,
      res.flag ? h('div', { class: 'meta warnline', textContent: `resume-kit flagged it: ${res.flag}` }) : null,
      ats && item.which !== 'general' && !building ? h('div', { id: 'resume-ats', class: `meta${ats.error ? ' bad' : ''}`, textContent: ats.error ? `ATS check: ${ats.error}`
        : ats.score == null ? 'ATS check: the posting names no keywords.' : `Keywords: ${ats.found_n ?? ats.found.length} of ${ats.total ?? ats.found.length + ats.missing.length} in the resume${atsMissing.length ? `. Missing: ${atsMissing.join(', ')}` : ''}` }) : null,
      scored && item.which !== 'general' && !building ? h('div', { id: 'resume-score', class: `meta${scored.score ? ' good' : scored.running ? ' working' : ' warnline'}`, 'data-score': '1' },
        scored.running ? h('span', { class: 'spinner', 'aria-hidden': 'true' }) : null, h('span', { class: 'sline', textContent: JW.scoreLine(scored, Date.now()) })) : null,
      item.listed ? h('div', { id: 'resume-listed', class: 'meta', textContent: `Already on the page: ${item.listed}` })
        : item.filled && !inForm ? h('div', { class: 'meta', textContent: `The form has ${item.current || 'a file'} attached already: left as it is unless you attach ours.` }) : null,
      item.skipped ? h('div', { class: 'meta', textContent: item.removed ? 'Not attached: removed from the form.' : 'Not attached: skipped.' }) : null,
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
    if (!state.job && (state.choices || []).length) {
      item.hold = true; // nothing goes in, and nothing is saved or built, until the person says which job this is
      state.res.choose = true;
      return drawResume();
    }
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
    coverTracked(mine); // its cover letter, now that jobwatch has the job (panel-cover.js)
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
      Object.assign(item, { source: 'resume', value: r.resume.name, which: 'kept', checked: !item.filled && !r.resume.auto_draft, result: null, skipped: false, removed: false });
      Object.assign(state.res, { build: 'done', flag: r.checked ? '' : ((r.problems || [])[0] || "its checks didn't pass: review it in jobwatch") });
      drawResume();
      count();
      attachPressed(item);
      return resumeChecks();
    }
    // nothing goes in: the card says why, with Try again and Attach general resume
    // jobwatch's own words for a job it doesn't track (autofill.NOT_TRACKED): the card offers to save the posting
    Object.assign(state.res, { build: 'failed', error: r.error || 'resume-kit gave no file', untracked: /doesn't track this job/.test(r.error || '') });
    Object.assign(item, { which: 'general', checked: false, accepted: false });
    drawResume();
    count();
  }

  /** One of the jobs the form's name fits, pressed on the card: jobwatch keeps the form's address on it, and the form
   * is read again, now with that job (and its own resume). */
  async function chooseJob(key, btn) {
    const label = btn.textContent;
    const done = busyButton(btn, 'Saving...');
    const r = await send({ type: 'choose', tabId, key });
    if (!r.ok) {
      done(label);
      return toast(r.error, false);
    }
    toast(`${r.said}. Press Fill to attach its resume.`, true);
    scan();
  }

  /** Attach general resume, pressed on the card after a failed build or on a page with no job description. */
  function attachGeneral() {
    const item = resumeItem();
    Object.assign(item, { which: 'general', checked: true, accepted: true, skipped: false, removed: false, result: null, hold: false });
    state.res.why = state.res.build === 'failed' ? 'building a tailored one failed, so you chose this one'
      : state.res.choose ? 'you chose it over saying which job this form is for' : 'no job description to tailor from, so you chose this one';
    Object.assign(state.res, { build: null, error: '', choose: false });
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
    Object.assign(item, { which, value: which === 'general' ? r.general : r.name, result: null, skipped: false, removed: false,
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
    JW.fileRemoved(item);
    drawResume();
    count();
    toast('Taken out of the field. If the page still shows the file, use its own remove button.', true);
  }

  /** Attach it again, after a remove: in the form at once. */
  function attachAgain() {
    const item = resumeItem();
    Object.assign(item, { checked: true, accepted: true, skipped: false, removed: false, result: null });
    drawResume();
    count();
    state.pressed = true;
    attachPressed(item);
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

