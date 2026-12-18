/**
 * Content script, injected after page.js when the panel opens on a form. It notes the questions the person answers BY
 * HAND, by their own typing or choosing in a field, as they do it (a `change` after the person's own key or press on
 * that control: the extension's own fills and a page's scripts never are one), and sends just those answers, a moment after the last one, for
 * jobwatch to keep with the application (POST /ext/learn), so the next application's same question is offered from
 * them. With each goes what that field held just before the person first touched it (a suggestion, say), so the
 * panel can show what they changed. It reads nothing else, fills nothing and presses nothing.
 *
 * Never a password, passcode or one-time code, security answer, social security, national ID, passport, driver's
 * license, bank account or card number, or a date of birth (page.js leaves those out of every scan, and each
 * question is checked again here), never a voluntary self-identification question, and never a file or a cover letter.
 * The service worker drops them all if the "Remember what I type by hand" setting is off.
 *
 * Needs logic.js and page.js loaded first.
 */
(function () {
  'use strict';
  const earlier = globalThis.JWLearn;
  if (earlier && earlier.stop) earlier.stop();
  const JW = globalThis.JW;
  const page = globalThis.JWPage;
  const runtime = globalThis.chrome && globalThis.chrome.runtime;
  const SETTLE_MS = 1500; // after the last change: a person typing in several boxes sends once

  const edited = new Set(); // the controls the person changed since the last send
  let timer = 0;
  let started = false;

  /**
   * The answers to send, [{question, answer}], for the fields (page.js gather) holding a control of `controls`. A field
   * the person emptied gives an empty answer: jobwatch takes that question out of what it kept.
   */
  function typedPairs(fields, controls, held) {
    const pairs = [];
    for (const f of fields) {
      if (!f.els || !f.els.some((n) => controls.has(n))) continue;
      const question = f.question || String(f.hint || '').trim();
      // a lone tick box is a consent or an acknowledgement: kept at Submit with the form, never learned
      if (!question || f.kind === 'file' || f.kind === 'checkbox' || JW.isVoluntary(f) || JW.sentKind(f)) continue;
      if (JW.isSecretField({ question, type: f.type, autocomplete: f.autocomplete, hint: f.hint })) continue;
      const answer = String(f.current || '').trim();
      const was = f.els.map((n) => held && held.get(n)).find(Boolean);
      pairs.push({ question: page.nameOf(f, question), answer, ...(was && was !== answer ? { was } : {}) });
    }
    return pairs;
  }

  // A `change` the browser fires is not proof of a person: the extension's own press on a radio button or a box makes the
  // browser fire a trusted one. So a change counts only after a trusted press or key on that control (or its label, or
  // a choice of its group) in the last ten minutes, which a script's click or event never is.
  const HUMAN_MS = 10 * 60 * 1000;
  const touched = new Map(); // control -> when the person last pressed it or typed in it
  const TOUCHES = ['pointerdown', 'keydown'];
  const held = new Map(); // control -> what its field held when the person first pressed it or typed in it

  /** What a field holds now, read from the control (and its group): text, the chosen option, the ticked choices. A
   * password, a file and a custom dropdown's search box give nothing. */
  function holdsNow(control, group) {
    if (control.type === 'password' || control.type === 'file' || (control.getAttribute && control.getAttribute('role') === 'combobox')) return '';
    const text = (n) => String((n && n.textContent) || '').replace(/\s+/g, ' ').trim();
    if (control.type === 'radio' || control.type === 'checkbox') return group.filter((n) => n.checked).map((n) => text(n.labels && n.labels[0])).filter(Boolean).join(', ');
    if (control.tagName === 'SELECT') return control.value ? text(control.selectedOptions && control.selectedOptions[0]) : '';
    return String(control.value || '').trim();
  }

  function onTouch(e) {
    if (!e.isTrusted || !e.target || !e.target.closest) return;
    const label = e.target.closest('label');
    const control = e.target.closest('input, textarea, select') || (label && label.control);
    if (!control) return;
    const choice = control.type === 'radio' || control.type === 'checkbox';
    const named = choice && control.name ? [...document.querySelectorAll(`input[type="${control.type}"]`)].filter((n) => n.name === control.name) : [control];
    const group = control.type === 'radio' ? named : [control];
    if (!group.some((n) => held.has(n))) {
      const was = holdsNow(control, named);
      for (const n of named) held.set(n, was);
    }
    for (const n of group) touched.set(n, Date.now());
  }

  function onChange(e) {
    if (!e.isTrusted || !e.target || !/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
    if (e.target.type === 'password' || e.target.type === 'file') return;
    const at = touched.get(e.target);
    touched.delete(e.target);
    if (!at || Date.now() - at > HUMAN_MS) return;
    edited.add(e.target);
    clearTimeout(timer);
    timer = setTimeout(send, SETTLE_MS);
  }

  function send() {
    timer = 0;
    if (!page.alive()) return stop();
    const controls = new Set(edited);
    edited.clear();
    const pairs = typedPairs(page.gather({ sent: true }), controls, held);
    if (!pairs.length) return;
    try {
      const sent = runtime.sendMessage({ type: 'typed', pairs });
      if (sent) sent.catch(() => {});
    } catch { /* the extension went away: nothing is sent */ }
  }

  function start() {
    if (started || !page || !page.alive()) return;
    started = true;
    for (const type of TOUCHES) document.addEventListener(type, onTouch, true);
    document.addEventListener('change', onChange, true);
  }

  function stop() {
    started = false;
    clearTimeout(timer);
    timer = 0;
    edited.clear();
    touched.clear();
    held.clear();
    for (const type of TOUCHES) document.removeEventListener(type, onTouch, true);
    document.removeEventListener('change', onChange, true);
  }

  globalThis.JWLearn = { start, stop, typedPairs };
})();
