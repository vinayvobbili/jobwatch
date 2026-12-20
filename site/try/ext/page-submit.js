/* Copied from chrome-extension/page-submit.js by scripts/try_demo.py build: don't edit here. */
/** page.js's part: the files put on the form and the person's own submit (pending answers for background.js). */
(function () {
  'use strict';
  const P = globalThis.JWPageParts;
  if (!P) return; // a live copy of page.js is already on this page (page-see.js)
  const JW = globalThis.JW;
  const { alive, registry, clean, textOf, wait, visible, shadowRoots, deepAll } = P; // page-see.js
  // what an event happened on, inside a web component too (the page sees only its host)
  const origin = (e) => (e.composedPath && e.composedPath()[0]) || e.target;
  const { info } = P; // page-sites.js
  const { questionOf, hintOf, sectionsOf } = P; // page-labels.js
  const { certFiles, mainFiles, boxEmptied, staleRows } = P; // page-write.js
  // page.js's tell, standDown and gather are reached as P.tell, P.standDown and P.gather: it loads after this file

  // --- the files put on the form ------------------------------------------------------------------

  // The files of the resume and cover letter boxes, noted as they are attached (by you or by Fill): many upload boxes
  // empty their input once they have the file, so at Submit it would be gone. A box may hold several (a resume and
  // certificates): every one is noted, and JW.pickSent says which is the resume. Only that one and the letter are sent.
  const SENT_MAX = 5 * 1024 * 1024; // a bigger file is named, not copied: the extension's own storage holds ~10 MB
  const attached = new Map(); // "kind|name|size" -> { input, kind, name, size, at, b64, main, cert }, as attached

  function remember(input, dropped) {
    const files = dropped ? [dropped] : [...(input.files || [])];
    if (!files.length) { // taken out of its box
      for (const [key, f] of attached) if (f.input === input && !input.multiple) attached.delete(key);
      return;
    }
    const box = { kind: 'file', question: questionOf(input) || hintOf(input), hint: hintOf(input), sections: sectionsOf(input) };
    for (const file of files) {
      const kind = JW.sentKind(box, file.name);
      if (!kind) continue;
      const key = `${kind}|${file.name}|${file.size}`;
      const own = `${file.name}|${file.size}`;
      const had = attached.get(key);
      if (had && had.at === file.lastModified) {
        had.input = input;
        continue;
      }
      // a box for one file: the new one takes the old one's place
      if (!input.multiple) for (const [k, f] of attached) if (f.kind === kind && !f.input.multiple) attached.delete(k);
      const entry = { input, kind, name: file.name, size: file.size, at: file.lastModified, b64: '', main: mainFiles.has(own), cert: certFiles.has(own) };
      attached.delete(key);
      attached.set(key, entry);
      if (entry.cert || file.size > SENT_MAX) continue;
      const reader = new FileReader();
      reader.onload = () => { entry.b64 = String(reader.result).split(',')[1] || ''; };
      reader.readAsDataURL(file);
    }
  }

  const onAttach = (e) => {
    const t = origin(e);
    if (t && t.tagName === 'INPUT' && t.type === 'file') remember(t);
  };

  function onDrop(e) {
    const file = e.dataTransfer && e.dataTransfer.files[0];
    for (let box = origin(e), i = 0; file && box && box.querySelector && i < 5; i++, box = box.parentElement) {
      const input = box.querySelector('input[type="file"]');
      if (input) return remember(input, file);
    }
  }

  /** What is attached as the form goes: [{ kind: 'resume' | 'letter' | 'other', name, b64 }]. One taken off again (its
   * box still there without it, its name nowhere on the page) is forgotten. */
  function sentFiles() {
    for (const input of deepAll('input[type="file"]')) if (input.files && input.files[0] && !boxEmptied(input)) remember(input);
    for (const [key, f] of attached) {
      if (f.input.isConnected && (boxEmptied(f.input) || staleRows(f.input) || (![...(f.input.files || [])].some((x) => x.name === f.name) && !JW.normalize(document.body.innerText).includes(JW.normalize(f.name).slice(0, 12))))) attached.delete(key);
    }
    return JW.pickSent([...attached.values()]);
  }

  // --- the person's own submit --------------------------------------------------------------------

  let watching = false;
  let lastCapture = 0;

  function currentErrors() {
    return deepAll('[aria-invalid="true"], [role="alert"], [class*="error" i]')
      .some((n) => visible(n) && (n.getAttribute('aria-invalid') === 'true' || textOf(n).length > 0));
  }

  /** A question as it is kept: a job's own box says which job ("Work experience 2: Company"). */
  function nameOf(f, question) {
    const job = JW.workEntry(f.sections, f.hint);
    return job && JW.workKey(question, f.hint) ? `Work experience ${job.n}: ${question}` : question;
  }

  /** The form as it is being sent: { pairs: every answered question (never a password or private number, nor the
   * voluntary ones), cover: a cover letter typed or pasted into it, missing: the required questions still empty }. */
  function sending() {
    const pairs = [], missing = [], asked = [], boxes = [], files = sentFiles();
    let cover = '';
    const fields = P.gather({ sent: true });
    for (const f of fields) {
      const question = f.question || clean(f.hint);
      if (!question || JW.isVoluntary(f)) continue;
      if (JW.sentKind(f)) boxes.push(JW.sentKind(f));
      const named = nameOf(f, question);
      asked.push(named);
      const answered = ['checkbox', 'text', 'textarea', 'radio', 'checkboxes', 'buttons'].includes(f.kind) ? !!f.current.trim() : f.filled;
      if (!answered) {
        const onForm = f.kind === 'file' && files.some((s) => s.kind === JW.sentKind(f)); // an emptied upload box
        if (f.required && !onForm) missing.push(question);
        continue;
      }
      if (f.kind === 'file') continue; // see sentFiles
      pairs.push({ question: named, answer: f.current.trim() });
      if (f.kind === 'textarea' && JW.sentKind(f) === 'letter') cover = f.current.trim();
    }
    // an application form (a name or a resume box): what lets a thank-you page record it by itself (background.js record)
    return { pairs, cover, missing, files, asked, boxes, applicant: JW.applicationForm(fields) };
  }

  const collect = () => sending().pairs;

  function capture() {
    if (!alive()) return P.standDown();
    const now = Date.now();
    if (now - lastCapture < 1500) return;
    lastCapture = now;
    const before = JW.successPhrases(document.body.innerText);
    P.tell({ type: 'captured', before, ...sending(), info: info(), frame: location.href });
    poll(before);
  }

  /** A multi-step form moving on: what this step holds is kept too, since it leaves the page. */
  function keepStep() {
    if (!alive()) return P.standDown();
    watcher++; // moving on: the last Submit didn't send it, and what a later step says is not its confirmation
    polling = false;
    P.tell({ type: 'captured', step: true, ...sending(), info: info(), frame: location.href });
  }

  // A page that shows its thank-you in place (no navigation): watch for it after each submit, one watcher at a time.
  let polling = false;
  let watcher = 0; // which watcher counts: a Next press retires it

  async function poll(before) {
    if (polling) return;
    polling = true;
    const mine = ++watcher;
    for (let i = 0; i < 120; i++) {
      await wait(1000);
      if (mine !== watcher) return;
      if (!alive()) break;
      if (JW.newConfirmation(before, document.body.innerText) && !currentErrors()) {
        P.tell({ type: 'looksSubmitted' });
        break;
      }
    }
    polling = false;
  }

  /** A button's words. A box laid over a button (a click_filter) has none but its aria-label. */
  const labelOf = (el) => (el.tagName === 'INPUT' && el.value) || el.textContent.trim() || el.getAttribute('aria-label') || '';

  function isSubmitControl(el) {
    const label = labelOf(el);
    if (JW.isSubmitLabel(label)) return true;
    return (el.type === 'submit' && (el.tagName !== 'BUTTON' || el.hasAttribute('type'))) && !/\b(next|continue|back|previous|upload|add|attach|save)\b/i.test(label);
  }

  // Only the person's own press counts: a page can click its Submit from a script, or send its form (a submit event
  // the browser fires, and so marks trusted), then show a thank-you, to have jobwatch keep answers of its choosing and
  // record an application nobody sent. A submit counts only right after the person pressed Enter in that form, or
  // pressed one of its buttons that isn't a choice (a Yes/No pair).
  let pressed = { at: 0, el: null }; // the person's last Enter or button press

  function onClick(e) {
    if (!e.isTrusted) return;
    listenInside(); // a web component drawn since: its submit and change stay inside it, so they are heard there
    const t = origin(e);
    const b = t.closest && t.closest('button, input[type="submit"], input[type="image"], [role="button"]');
    if (!b) return;
    if (![...registry.values()].some((reg) => reg.els.includes(b))) pressed = { at: Date.now(), el: b };
    if (isSubmitControl(b)) capture();
    else if (/\b(next|continue)\b/i.test(labelOf(b))) keepStep();
  }

  function onKey(e) {
    if (!e.isTrusted || e.key !== 'Enter') return;
    listenInside();
    pressed = { at: Date.now(), el: origin(e) };
  }

  function onSubmit(e) {
    const form = e.target;
    if (Date.now() - pressed.at < 1000 && form && form.contains && form.contains(pressed.el)) capture();
  }

  const LISTENERS = [['submit', onSubmit], ['click', onClick], ['keydown', onKey], ['change', onAttach], ['drop', onDrop]];
  // a web component's own submit and change never leave it (not composed): heard on each open shadow root as well
  const INSIDE = [['submit', onSubmit], ['change', onAttach]];
  const roots = new Set();

  function listenInside() {
    if (!watching) return;
    for (const root of shadowRoots()) {
      if (roots.has(root)) continue;
      roots.add(root);
      for (const [type, on] of INSIDE) root.addEventListener(type, on, true);
    }
  }

  function watch() {
    if (watching) return;
    watching = true;
    for (const [type, on] of LISTENERS) document.addEventListener(type, on, true);
    listenInside();
    for (const input of deepAll('input[type="file"]')) if (input.files && input.files[0]) remember(input);
  }

  /** Stop watching: page.js's standDown. */
  function unwatch() {
    watching = false;
    for (const [type, on] of LISTENERS) document.removeEventListener(type, on, true);
    for (const root of roots) for (const [type, on] of INSIDE) root.removeEventListener(type, on, true);
    roots.clear();
    attached.clear();
  }

  Object.assign(P, { nameOf, sending, collect, watch, unwatch });
})();
