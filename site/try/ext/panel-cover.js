/* Copied from chrome-extension/panel-cover.js by scripts/try_demo.py build: don't edit here. */
/** The side panel's Cover letter card, made on the go: few forms ask for a letter, so jobwatch drafts one only when the
 * form has a cover letter field (a box or an upload whose label says so). The job's own letter goes in when it isn't
 * older than its resume; with none, the Fill press drafts one (jobwatch/coverlive.py), then puts it in the box or
 * attaches it as a PDF, and the card shows it to read before Submit. Nothing here presses Submit, Save, Next or
 * Continue. Loaded before sidepanel.js (sidepanel.html), sharing its top-level names. */
'use strict';

  const coverItem = () => state && state.cov && state.items.find((it) => it.coverField);

  /** Before the rows are drawn: the form's cover letter field gets this card instead of a row, and what it starts as.
   * A form with none, or a jobwatch without letters made on the go, keeps its rows as they were. */
  function markCover(now) {
    if (!features.includes('cover-live')) return;
    const got = JW.coverField(now.items.map((it) => ({ ...it, hint: it.hint || '' })));
    const field = got && (got.field || got.fileField);
    const item = field && now.items.find((it) => it.id === field.id);
    if (!item) return;
    item.coverField = true;
    const file = item.kind === 'file';
    const phase = item.aiRule || now.noAi ? 'noai' : item.filled ? 'theirs' : !now.job ? 'untracked' : 'peek';
    now.cov = { phase, file };
  }

  /** After the read: asks jobwatch, with no model, whether the job has a letter to use. */
  async function settleCover() {
    const mine = state;
    if (!coverItem() || mine.cov.phase !== 'peek') return;
    const r = await send({ type: 'cover', tabId, mode: 'peek' });
    if (state !== mine || mine.cov.phase !== 'peek') return; // a Fill press is drafting it already
    Object.assign(mine.cov, r.ok && r.letter ? { phase: 'kept', letter: r.letter, version: r.version, check: r.check || [] }
      : { phase: 'waiting', older: !!(r.ok && r.older) });
    drawCover();
  }

  /** Fill was pressed: the letter goes in by itself, drafted first when the job has none. It runs beside the rest of
   * the fill and never holds it up; it is put in the form once that fill is over (`over`). */
  async function coverOnFill(mine, over) {
    const cov = mine.cov;
    if (!coverItem() || !['peek', 'kept', 'waiting', 'ready'].includes(cov.phase)) return;
    if (cov.phase !== 'kept' && cov.phase !== 'ready' && !(await draftLetter(mine))) return;
    await over;
    if (state === mine) await placeCover(mine);
  }

  /** The job's letter, drafted now unless it has one to use; false when none came (the card says why). */
  async function draftLetter(mine) {
    const cov = mine.cov;
    Object.assign(cov, { phase: 'drafting', started: Date.now(), error: '' });
    drawCover();
    const r = await send({ type: 'cover', tabId, mode: 'reuse' });
    if (state !== mine) return false;
    if (!r.ok || !r.letter) {
      const why = !r.ok ? r.error : (r.warnings || [])[0] || 'no model answered';
      Object.assign(cov, { phase: /AI-written/.test(why) ? 'noai' : 'failed', error: why.replace(/^No draft: /, '') });
      drawCover();
      return false;
    }
    Object.assign(cov, { phase: 'ready', letter: r.letter, version: r.version, check: r.check || [], drafted: !r.kept });
    drawCover();
    return true;
  }

  /** The letter in the form: typed into an empty box, or made into a PDF and attached to an empty upload. */
  async function placeCover(mine) {
    const cov = mine.cov;
    if (cov.file) Object.assign(cov, { phase: 'attaching', started: Date.now() });
    drawCover();
    const r = cov.file ? await send({ type: 'fillCoverFile', tabId, text: cov.letter })
      : await send({ type: 'fillCover', tabId, text: cov.letter, replace: false });
    if (state !== mine) return;
    const ok = r.ok && (cov.file ? r.attached : r.filled);
    const theirs = r.reason === 'has-text' || r.reason === 'has-file';
    Object.assign(cov, ok ? { phase: 'placed', name: r.name || '' }
      : theirs ? { phase: 'theirs' } : r.reason === 'no-ai' ? { phase: 'noai' }
        : { phase: 'ready', error: `Couldn't put it in the form: ${r.error ||'the page did not take it'}.` });
    const item = coverItem();
    if (item && ok) item.result = { ok: true };
    drawCover();
  }

  /** "Draft it again", after a draft that failed: the same as the Fill press did, on its own. */
  async function coverAgain() {
    const mine = state;
    if (await draftLetter(mine)) await placeCover(mine);
  }

  /** A job jobwatch didn't track until this Fill press saved its posting: its letter now (panel-resume.js). */
  function coverTracked(mine) {
    if (!coverItem() || mine.cov.phase !== 'untracked') return;
    mine.cov.phase = 'waiting';
    coverOnFill(mine, Promise.resolve());
  }

  const COVER_TAGS = {
    peek: ['', 'Looking...'], kept: ['good', 'Ready'], waiting: ['', 'On Fill'], drafting: ['busy', 'Drafting...'],
    ready: ['good', 'Drafted'], attaching: ['busy', 'Attaching...'], placed: ['good', 'In the form'],
    failed: ['bad', 'Not drafted'], theirs: ['', 'Left as is'], noai: ['warn', 'Yours to write'], untracked: ['', 'On Fill'],
  };

  function coverLine(cov) {
    const box = cov.file ? 'attaches it as a PDF' : 'puts it in the box';
    switch (cov.phase) {
      case 'peek': return 'Looking for a letter kept for this job...';
      case 'kept': return `Letter v${cov.version}, kept for this job, is newer than the resume: Fill ${box}.`;
      case 'waiting': return `${cov.older ? 'The letter kept for this job is older than its resume' : 'No letter for this job yet'}: Fill drafts one and ${box}.`;
      case 'ready': return cov.error || `${cov.drafted ? 'Drafted' : 'Kept'} as v${cov.version} of this job's letter.`;
      case 'placed': return cov.file ? `Attached as ${cov.name || 'a PDF'}. Read it below before you submit.` : 'In the cover letter box. Read it before you submit.';
      case 'failed': return `Couldn't draft the letter: ${cov.error}. The rest of the form was filled as usual.`;
      case 'theirs': return cov.file ? 'The upload has a file already: left as it is.' : 'The cover letter box has text in it already: left as it is.';
      case 'noai': return 'This form rules out an AI-written cover letter: write it yourself.';
      case 'untracked': return "jobwatch doesn't track this job yet: Fill saves its posting, then drafts a letter.";
      default: return '';
    }
  }

  /** The card: what goes in the cover letter field, its progress with seconds, the letter itself, and what to check. */
  function coverCard() {
    const item = coverItem();
    const cov = state.cov;
    const [tone, word] = COVER_TAGS[cov.phase] || ['', ''];
    const working = cov.phase === 'drafting' || cov.phase === 'attaching';
    const say = cov.phase === 'drafting' ? 'Drafting a cover letter for this job from your resume and stories '
      : 'Making the letter into a PDF with your resume letterhead ';
    const shown = cov.letter && ['kept', 'ready', 'placed', 'attaching'].includes(cov.phase);
    return h('div', { id: 'cover-card', class: `rcard compact cl ${tone ? `cl-${tone}` : ''}` },
      h('div', { class: 'top' }, h('div', { class: 'q', textContent: item.question || 'Cover letter' }),
        h('span', { id: 'cover-tag', class: 'tag', textContent: word })),
      working ? h('div', { id: 'cover-working', class: 'meta working' },
        h('span', { class: 'spinner', 'aria-hidden': 'true' }), h('span', { textContent: say }),
        h('span', { class: 'elapsed', 'data-since': String(cov.started || Date.now()), textContent: JW.elapsedLabel((Date.now() - (cov.started || Date.now())) / 1000) })) : null,
      !working ? h('div', { id: 'cover-line', class: `meta${['failed', 'noai'].includes(cov.phase) || cov.error ? ' warnline' : ''}`, textContent: coverLine(cov) }) : null,
      (cov.check || []).map((say) => h('div', { class: 'meta warnline cl-check', textContent: `To check: ${say}` })),
      shown ? h('div', { id: 'cover-letter', class: 'cl-text', tabIndex: 0, 'aria-label': 'The cover letter', textContent: cov.letter }) : null,
      cov.phase === 'failed' ? h('div', { class: 'acts' }, h('button', { id: 'cover-retry', class: 'small go', textContent: 'Draft it again', onclick: () => coverAgain() })) : null,
      shown ? h('div', { class: 'acts' }, h('button', { id: 'cover-copy-card', class: 'link', textContent: 'Copy the letter',
        onclick: () => navigator.clipboard.writeText(cov.letter).then(() => toast('Copied.', true), () => toast("Couldn't copy. Select the text and copy it.", false)) })) : null);
  }

  function drawCover() {
    const old = $('cover-card');
    if (old && coverItem()) old.replaceWith(coverCard());
  }
