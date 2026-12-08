/**
 * Content script, injected into every frame of the tab when the person clicks "Fill this application".
 * It reads the form (scan), puts values in it (fill), reads company and title off the page (info) and
 * watches for the person's own submit. It never clicks Submit, Next or any button that sends the form.
 *
 * The React fallbacks (reactProps and where it is used) follow job_app_filler's approach to Greenhouse's
 * boards; see THIRD_PARTY_NOTICES. Field names to expect on Greenhouse and Lever (candidate-location,
 * hispanic_ethnicity, urls[LinkedIn], eeo[gender]) come from reading Autofill-Jobs.
 *
 * Needs logic.js loaded first. The side panel (sidepanel.js) and the service worker drive it
 * through chrome.scripting.executeScript calls to `globalThis.JWPage`.
 */
(function () {
  'use strict';
  // One copy per tab, for as long as its extension is there. A copy left behind when the extension was reloaded or
  // updated has nobody to talk to: it is stood down, and this one takes its place.
  const earlier = globalThis.JWPage;
  if (earlier && earlier.alive && earlier.alive()) return;
  if (earlier && earlier.standDown) earlier.standDown();
  const JW = globalThis.JW;
  const runtime = globalThis.chrome && globalThis.chrome.runtime;
  const alive = () => { try { return !!runtime.id; } catch { return false; } };

  /** Tell the extension something. Once it is gone, nothing is sent and this copy stands down. */
  function tell(message) {
    if (!alive()) return standDown();
    const sent = runtime.sendMessage(message);
    if (sent) sent.catch(() => {});
  }

  const registry = new Map(); // field id -> {kind, els, ...} from the last scan

  // --- one object per supported system: how to read its title and where its field labels sit --------

  const ADAPTERS = [
    { name: 'greenhouse', match: (h) => /(^|\.)greenhouse\.io$/.test(h),
      wrapper: '.field, .select, .text-input-wrapper, [class*="field-wrapper" i], [class*="question" i]',
      label: 'label, .label, [class*="label" i]',
      title: () => pick('.app-title, .job__title h1, h1.section-header, h1'),
      company: () => pick('.company-name', /^at\s+/i) },
    { name: 'lever', match: (h) => h === 'jobs.lever.co',
      wrapper: '.application-question',
      label: '.application-label, label',
      title: () => pick('.posting-header h2, .posting-headline h2'),
      company: () => (document.title.match(/^(.+?)\s+-\s+/) || [])[1] || '' },
    { name: 'ashby', match: (h) => h === 'jobs.ashbyhq.com',
      wrapper: '.ashby-application-form-field-entry, [class*="fieldEntry" i]',
      label: '.ashby-application-form-question-title, label, [class*="label" i]',
      title: () => (document.title.match(/^(.+?)\s+@\s+/) || [])[1] || pick('h1'),
      company: () => (document.title.match(/\s+@\s+(.+)$/) || [])[1] || '' },
  ];
  const adapter = () => ADAPTERS.find((a) => a.match(location.hostname)) || {};

  function pick(selector, strip) {
    const el = document.querySelector(selector);
    const t = el ? clean(el.textContent) : '';
    return strip ? t.replace(strip, '') : t;
  }

  function info() {
    const a = adapter();
    const og = (p) => (document.querySelector(`meta[property="${p}"]`) || {}).content || '';
    let title = (a.title && a.title()) || '';
    let company = (a.company && a.company()) || '';
    // og:title is often the job title alone (Greenhouse's new boards); the page's own title names the company
    for (const pageTitle of [clean(og('og:title')), clean(document.title)]) {
      if (title && company) break;
      const m = pageTitle.replace(/^job application for\s+/i, '').match(/^(.+?)\s+(?:at|@|-|\||–)\s+(.+)$/i);
      if (m) { title = title || m[1]; company = company || m[2]; }
    }
    company = company || clean(og('og:site_name'));
    return { system: a.name || 'other', title, company };
  }

  // --- reading the form ---------------------------------------------------------------------------

  const clean = (s) => String(s || '').replace(/\s+/g, ' ').replace(/[*✱]/g, '').replace(/\s*\(?required\)?$/i, '').trim();
  const textOf = (el) => clean(el.textContent);
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));

  async function waitFor(test, ms) {
    const end = Date.now() + ms;
    while (Date.now() < end) {
      if (test()) return true;
      await wait(40);
    }
    return !!test();
  }

  function visible(el) {
    if (!el.isConnected || !el.getClientRects().length) return false;
    const s = getComputedStyle(el);
    return s.visibility !== 'hidden' && s.display !== 'none';
  }

  // --- what the person can't see --------------------------------------------------------------------------------
  // A page can ask where nobody sees (off the page, see-through, clipped or shut away, a dot, a see-through frame) and
  // read what goes in. Such a field is never read, filled or kept as the person's answer.

  const SMALLEST = 4; // px: a box narrower or shorter than this shows nothing to read or type in

  /** A clip or clip-path that leaves nothing of the box: rect(0 0 0 0), inset(50%), circle(0). */
  function clippedAway(s) {
    const rect = /^rect\(([^)]*)\)/.exec(s.clip || '');
    if (rect) {
      const [top, right, bottom, left] = rect[1].split(/[\s,]+/).map((v) => (v === 'auto' ? NaN : parseFloat(v)));
      if (right - left < SMALLEST || bottom - top < SMALLEST) return true;
    }
    return /^inset\(\s*(5\d|[6-9]\d|100)%|^(circle|ellipse)\(\s*0(px|%)?[\s)]/.test(s.clipPath || '');
  }

  /** Whether a box is kept from the person's eyes: too small, off the page where no scrolling reaches (above, to the
   * left, or past the right edge), see-through, or clipped to nothing by its own clip or a box around it. */
  function concealed(box) {
    if (!box || !box.isConnected) return true;
    const r = box.getBoundingClientRect();
    if (r.width < SMALLEST || r.height < SMALLEST) return true;
    const x = r.left + window.scrollX, y = r.top + window.scrollY;
    if (x + r.width <= 0 || y + r.height <= 0 || x >= document.documentElement.clientWidth) return true;
    const seen = { left: r.left, top: r.top, right: r.right, bottom: r.bottom };
    for (let n = box; n && n.nodeType === 1; n = n.parentElement) {
      const s = getComputedStyle(n);
      if (Number(s.opacity) < 0.1 || /opacity\(\s*0*(\.0\d*)?%?\s*\)/.test(s.filter || '') || clippedAway(s)) return true;
      if (n !== box && /hidden|clip/.test(`${s.overflowX} ${s.overflowY}`)) {
        const b = n.getBoundingClientRect();
        Object.assign(seen, { left: Math.max(seen.left, b.left), top: Math.max(seen.top, b.top), right: Math.min(seen.right, b.right), bottom: Math.min(seen.bottom, b.bottom) });
        if (seen.right - seen.left < SMALLEST || seen.bottom - seen.top < SMALLEST) return true;
      }
    }
    return false;
  }

  const overlaps = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;

  /** Whether the person can see a field: the box itself; for a choice, its label or the box the page draws it as (a
   * page hides the real input under its drawing); for a dropdown, its control; for a see-through select, the page's own
   * box laid under it (beside it in the same parent, overlapping it). */
  function inSight(el) {
    if (!concealed(el)) return true;
    const type = (el.type || '').toLowerCase();
    if (type === 'radio' || type === 'checkbox') return [drawnAs(el), ...(el.labels || []), el.closest('label')].some((b) => b && !concealed(b));
    if (el.getAttribute('role') === 'combobox') return !concealed(comboControl(el));
    if (el.tagName === 'SELECT' && el.parentElement) {
      const r = el.getBoundingClientRect();
      return [...el.parentElement.children].some((n) => n !== el && !concealed(n) && overlaps(n.getBoundingClientRect(), r));
    }
    return false;
  }

  /** Whether the person can see an upload box: a file input is nearly always hidden under the page's own button or drop
   * zone, so the box that holds it alone (a few levels up, before one that holds another field) or its label must show. */
  function fileInSight(el) {
    for (let box = el, i = 0; box && box !== document.body && i < 4; i++, box = box.parentElement) {
      if (i && [...box.querySelectorAll('input, select, textarea')].some((n) => n !== el && n.type !== 'hidden')) break;
      if (visible(box) && !concealed(box)) return true;
    }
    return [...(el.labels || [])].some((l) => visible(l) && !concealed(l));
  }

  // Which frame is which: a frame's document can't tell whether its parent shows it (an iframe see-through, a dot or off
  // the page looks plain from inside), so each copy of this script tells its parent's copy a key of its own, and the
  // parent says, by that key, whether the frame element it came from is in sight (background.js reads both: JW.unseenFrames).
  // The message names nothing; the parent knows the frame by the window it came from, which a page can't fake.
  const frameKey = Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2);
  const kids = new Map(); // key -> the frame element its message came from
  const HELLO = 'fh', ASK = 'fh?';

  function tellParent() {
    if (window.parent !== window) window.parent.postMessage({ k: HELLO, n: frameKey }, '*');
  }

  function askKids() {
    for (const f of document.querySelectorAll('iframe, frame')) {
      try { f.contentWindow.postMessage({ k: ASK }, '*'); } catch { /* gone */ }
    }
  }

  function onFrameMessage(e) {
    const d = e.data;
    if (!d || typeof d !== 'object') return;
    if (d.k === ASK && e.source === window.parent) return tellParent();
    if (d.k !== HELLO || typeof d.n !== 'string') return;
    const el = [...document.querySelectorAll('iframe, frame')].find((f) => f.contentWindow === e.source);
    if (!el) return;
    const had = kids.get(d.n);
    kids.set(d.n, had && had !== el ? null : el); // one key from two frames (a page replaying it): neither is trusted
  }

  /** This frame's key, and each frame in it by its key: { key, frames: [{ key, hidden }] }. A frame that hasn't told
   * its key yet is asked again, for a moment. */
  async function framesHere() {
    const count = () => document.querySelectorAll('iframe, frame').length;
    if (kids.size < count()) {
      askKids();
      await waitFor(() => kids.size >= count(), 300);
    }
    return { key: frameKey, top: window.parent === window,
      frames: [...kids].map(([key, el]) => ({ key, hidden: !el || !el.isConnected || !visible(el) || concealed(el) })) };
  }

  window.addEventListener('message', onFrameMessage);
  tellParent();
  askKids();

  const CONTROLS = 'input, select, textarea, button, [role="listbox"], [role="combobox"]';

  /**
   * A label's text as the person sees it: without the form controls inside it, and without hidden helper text
   * (Lever keeps a "No location found" note and the EEO definitions inside its labels).
   */
  function labelText(label) {
    let shown = '';
    const walk = document.createTreeWalker(label, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      const p = n.parentElement;
      const control = p.closest(CONTROLS);
      if ((control && label.contains(control)) || !p.getClientRects().length || getComputedStyle(p).visibility === 'hidden') continue;
      shown += n.textContent;
    }
    if (clean(shown)) return clean(shown);
    const c = label.cloneNode(true); // a visually hidden label (for screen readers) still names its field
    c.querySelectorAll(CONTROLS).forEach((x) => x.remove());
    return clean(c.textContent);
  }

  /** The box a page draws a radio button or checkbox as (role="radio" around the real input, which it hides from
   * screen readers: Workable's yes/no questions), else null. */
  const drawnAs = (el) => (/^(radio|checkbox)$/.test(el.type || '') && el.parentElement && el.parentElement.closest(`[role="${el.type}"], [role="switch"]`)) || null;
  const onScreen = (el) => visible(el) || (!!drawnAs(el) && visible(drawnAs(el)));
  /** What one choice of a radio group with no input (or of a button pair) says. */
  const choiceText = (el) => textOf(el) || clean(el.getAttribute('aria-label') || '') || byIds(el.getAttribute('aria-labelledby') || '');

  /** Whether a group of yes/no boxes is marked required: they carry no `required` of their own. */
  function markedRequired(el) {
    if (el.closest('[aria-required="true"]')) return true;
    const box = (adapter().wrapper && el.closest(adapter().wrapper)) || (el.parentElement && el.parentElement.parentElement);
    if (!box || box.querySelectorAll('button, [role="radio"]').length > 6) return false;
    if (box.querySelector('[required], [aria-required="true"], label[class*="required" i]')) return true;
    const label = box.querySelector('label, legend');
    return !!label && /[*✱]|\(required\)\s*$/i.test(label.textContent.trim());
  }

  /** react-select's hidden "required" input, or any other stand-in next to a custom dropdown. */
  function comboStandIn(el) {
    if (drawnAs(el)) return false; // hidden from screen readers, but the very input that holds the answer
    if (el.getAttribute('aria-hidden') === 'true') return true;
    const box = el.parentElement && el.parentElement.closest('[class*="select" i], [class*="combobox" i]');
    return !!box && box.querySelectorAll('input, select, textarea').length <= 3 &&
      [...box.querySelectorAll('[role="combobox"]')].some((c) => c !== el);
  }

  function byIds(ids) {
    return clean(String(ids).split(/\s+/).map((i) => document.getElementById(i)).filter(Boolean).map((n) => n.textContent).join(' '));
  }

  /** The nearest label-looking text that comes before `el` in a wrapper holding only this one field. */
  function nearby(el) {
    const a = adapter();
    const wrapper = a.wrapper && el.closest(a.wrapper);
    const labelSel = (wrapper && a.label) || 'legend, label, h1, h2, h3, h4, [class*="label" i], [class*="title" i], [class*="question" i]';
    const tryIn = (box) => {
      for (const l of box.querySelectorAll(labelSel)) {
        if (l.contains(el) || l.querySelector('input, select, textarea')) continue;
        if (!(l.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING)) continue;
        const t = labelText(l);
        if (t.length > 1 && t.length < 400) return t;
      }
      return '';
    };
    if (wrapper) return tryIn(wrapper);
    let box = el.parentElement;
    for (let i = 0; box && i < 5; i++, box = box.parentElement) {
      const names = new Set([...box.querySelectorAll('input, select, textarea')].filter((n) => n.type !== 'hidden')
        .map((n) => n.name || n.id || Math.random()));
      if (names.size > 1) break;
      const t = tryIn(box);
      if (t) return t;
    }
    return '';
  }

  function questionOf(el) {
    if (el.getAttribute('aria-labelledby')) {
      const t = byIds(el.getAttribute('aria-labelledby'));
      if (t) return t;
    }
    for (const l of el.labels || []) {
      const t = labelText(l);
      if (t) return t;
    }
    const wrap = el.closest('label');
    if (wrap && labelText(wrap)) return labelText(wrap);
    if (el.getAttribute('aria-label')) return clean(el.getAttribute('aria-label'));
    return nearby(el) || precedingText(el);
  }

  /** Plain text just before the field, with no label element around it ("Your city<br><input>"), or in a box of
   * its own a few levels up (Rippling's custom questions: a paragraph beside the field's wrapper). Climbing stops
   * at a box that holds another field, so it never reads a neighbour's question. */
  function precedingText(el) {
    let node = el;
    for (let up = 0; node && up < 6; up++, node = node.parentElement) {
      for (let n = node.previousSibling; n; n = n.previousSibling) {
        const t = clean(n.nodeType === 3 ? n.textContent : n.tagName === 'BR' ? '' : n.querySelector && n.querySelector('input, select, textarea') ? '' : n.textContent);
        if (t && t.length < 400) return t;
        if (n.nodeType === 1 && n.tagName !== 'BR') break;
      }
      if (!node.parentElement || node.parentElement.querySelectorAll('input, select, textarea').length > 1) break;
    }
    return '';
  }

  function groupQuestion(first) {
    const fs = first.closest('fieldset');
    const legend = fs && fs.querySelector('legend');
    if (legend && textOf(legend)) return textOf(legend);
    const g = first.closest('[role="group"], [role="radiogroup"]');
    if (g) {
      if (g.getAttribute('aria-labelledby') && byIds(g.getAttribute('aria-labelledby'))) return byIds(g.getAttribute('aria-labelledby'));
      if (g.getAttribute('aria-label')) return clean(g.getAttribute('aria-label'));
    }
    return nearby(first);
  }

  // --- the headings a field sits under, and split dates ----------------------------------------------

  const HEADINGS = ['h1', 'h2', 'h3', 'h4', 'h5', 'h6', '[role="heading"]'];
  const HEADING_SEL = HEADINGS.flatMap((s) => [`:scope > ${s}`, `:scope > * > ${s}`]).join(', ');

  /** The heading a box names itself by (aria-labelledby, a group's aria-label, a fieldset's legend, a heading of its own
   * before `el`), else ''. */
  function boxHeading(box, el) {
    if (box.getAttribute('aria-labelledby')) {
      const t = byIds(box.getAttribute('aria-labelledby'));
      if (t) return t;
    }
    if (/^(group|region|radiogroup|form)$/.test(box.getAttribute('role') || '') && box.getAttribute('aria-label')) return clean(box.getAttribute('aria-label'));
    if (box.tagName === 'FIELDSET') {
      const legend = box.querySelector(':scope > legend');
      if (legend && textOf(legend)) return textOf(legend);
    }
    for (const hd of box.querySelectorAll(HEADING_SEL)) {
      if (hd.contains(el) || hd.querySelector('input, select, textarea')) continue;
      if (!(hd.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING)) continue;
      const t = textOf(hd);
      if (t) return t;
    }
    return '';
  }

  /** The headings of the sections around a field, nearest first ("From", "Work Experience 1", "My Experience"), so a
   * question is read with the entry it belongs to. */
  function sectionsOf(el) {
    const out = [];
    for (let box = el.parentElement; box && box !== document.body && out.length < 6; box = box.parentElement) {
      const t = boxHeading(box, el);
      if (t && t.length < 120 && !out.includes(t)) out.push(t);
    }
    return out;
  }

  /** The boxes of one split date (Month / Day / Year) that `el` is part of, in page order, with the box that holds them
   * all: { box, els, parts }. Null when `el` is a lone box. */
  function dateGroup(el, partOf) {
    let box = el.parentElement;
    for (let i = 0; box && i < 5; i++, box = box.parentElement) {
      const inputs = [...box.querySelectorAll('input, select, textarea')].filter((n) => n.type !== 'hidden' && (n.type === 'file' || visible(n)));
      const parts = inputs.map(partOf);
      if (parts.some((p, j) => !p && inputs[j] !== el)) return null; // another field came first: el is alone
      if (inputs.length >= 2) return { box, els: inputs, parts };
    }
    return null;
  }

  /** What a split date is called: its group's own label, else the label just before it ("From"), else what its id says. */
  function dateLabel(box, els) {
    const own = boxHeading(box, els[0]);
    if (own && !JW.datePart(own)) return own;
    for (const el of els) { // a <label for> on one of its boxes that is not "Month"
      const q = questionOf(el);
      if (q && !JW.datePart(q) && (!JW.GENERIC.test(JW.normalize(q)) || /^(from|to|start date|end date)$/i.test(q))) return q;
    }
    let level = box;
    for (let i = 0; level && i < 4; i++) {
      const up = level.parentElement;
      if (!up) break;
      const others = [...up.querySelectorAll('input, select, textarea')].filter((n) => n.type !== 'hidden' && !els.includes(n) && visible(n));
      if (others.length) break; // that level holds another field: its labels may be the other field's
      const labels = [...up.querySelectorAll('label, legend, [class*="label" i], h1, h2, h3, h4, h5, h6')]
        .filter((l) => !l.querySelector('input, select, textarea') && !l.contains(box) && (l.compareDocumentPosition(box) & Node.DOCUMENT_POSITION_FOLLOWING));
      const t = labels.length ? labelText(labels[labels.length - 1]) : '';
      if (t && !JW.datePart(t)) return t;
      level = up;
    }
    const hint = els.map(hintOf).join(' ');
    return /startdate/i.test(hint) ? 'From' : /enddate/i.test(hint) ? 'To' : 'Date';
  }

  function optionLabel(input) {
    const own = [...(input.labels || [])].map(labelText).find(Boolean);
    if (own) return own;
    const wrap = input.closest('label');
    if (wrap && labelText(wrap)) return labelText(wrap);
    if (input.getAttribute('aria-label')) return clean(input.getAttribute('aria-label'));
    const next = input.nextSibling && clean(input.nextSibling.textContent || '');
    return next || input.value || '';
  }

  const hintOf = (el) => [el.name, el.id, el.getAttribute('placeholder'), el.getAttribute('data-qa'),
    el.getAttribute('aria-label')].filter(Boolean).join(' ').replace(/[_\-[\]]+/g, ' ');

  function comboControl(el) {
    return el.closest('[class*="control" i]') || el.closest('[class*="select" i]') || el.parentElement;
  }

  function comboValue(el) {
    const box = (el.parentElement && el.parentElement.closest('[class*="select" i], [class*="combobox" i]')) || el.parentElement;
    const v = box && box.querySelector('[class*="single-value" i], [class*="singleValue" i], [class*="selected" i]');
    if (v && textOf(v)) return textOf(v);
    return el.tagName === 'INPUT' ? el.value : textOf(el);
  }

  function comboListbox(el) {
    const id = el.getAttribute('aria-controls') || el.getAttribute('aria-owns');
    const box = id && document.getElementById(id);
    if (box && box.isConnected) return box;
    return [...document.querySelectorAll('[role="listbox"], [class*="menu" i]')].find(visible) || null;
  }

  function comboOptions(el) {
    const box = comboListbox(el);
    if (!box) return [];
    const o = [...box.querySelectorAll('[role="option"]')];
    return o.length ? o : [...box.querySelectorAll('[class*="option" i]')];
  }

  const key = (el, type, init) => el.dispatchEvent(new KeyboardEvent(type, { key: init, code: init, bubbles: true, cancelable: true }));

  async function openCombo(el) {
    if (comboOptions(el).length) return;
    el.focus();
    const c = comboControl(el);
    const mouse = (t) => c.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true, button: 0, view: window }));
    mouse('mousedown');
    if (!(await waitFor(() => comboOptions(el).length, 150))) {
      mouse('mouseup');
      mouse('click');
    }
    if (!(await waitFor(() => comboOptions(el).length, 150))) key(el, 'keydown', 'ArrowDown');
    if (!(await waitFor(() => comboOptions(el).length, 300))) {
      // Greenhouse's boards open the menu from a plain div's React handler (job_app_filler's trick).
      const shell = el.closest('[class*="select-shell" i]');
      const trigger = (shell && [...shell.children].find((n) => !n.attributes.length)) || c;
      const props = reactProps(trigger) || reactProps(c);
      const ev = { defaultPrevented: false, button: 0, preventDefault() {}, stopPropagation() {} };
      if (props && props.onMouseDown) props.onMouseDown(ev);
      if (props && props.onMouseUp && !comboOptions(el).length) props.onMouseUp(ev);
    }
    await waitFor(() => comboOptions(el).length, 500);
  }

  function closeCombo(el) {
    key(el, 'keydown', 'Escape');
    el.blur();
    el.dispatchEvent(new Event('blur'));
    el.dispatchEvent(new FocusEvent('focusout', { bubbles: true }));
  }

  /** A password, one-time code, social security or card field (JW.isSecretField), told without looking at its value:
   * it is left out of every scan, so nothing of it is read, kept or filled. A box with no label of its own (one of the
   * three of a social security number) goes by the heading over it. */
  function secretControl(el, type) {
    const label = type === 'radio' || type === 'checkbox' ? groupQuestion(el) : questionOf(el) || el.getAttribute('placeholder') || '';
    if (JW.isSecretField({ question: label, type, autocomplete: el.getAttribute('autocomplete'), hint: hintOf(el) })) return true;
    if (label && !JW.GENERIC.test(JW.normalize(label))) return false;
    return JW.isSecretField({ question: sectionsOf(el)[0] || '' });
  }

  /** Every fillable field on the page (but the secret ones), with what it says now. Sync, so a submit handler can use
   * it. `sent`: for what the person is sending, so read-only boxes (a date picker's) count too, and the rows of the
   * last scan are left as they are. */
  function gather({ sent = false } = {}) {
    const into = sent ? new Map() : registry;
    into.clear();
    let counter = 0;
    const fields = [];
    const seen = new Set();
    const add = (f, reg) => {
      f.id = `f${++counter}`;
      into.set(f.id, reg);
      fields.push(f);
    };
    for (const el of document.querySelectorAll('input, textarea, select, [role="combobox"]')) {
      if (seen.has(el)) continue;
      const type = (el.type || '').toLowerCase();
      const tag = el.tagName;
      if (tag === 'INPUT' && ['hidden', 'submit', 'button', 'image', 'reset', 'search', 'range', 'color'].includes(type)) continue;
      if (el.disabled || /captcha|honeypot/i.test(`${el.name} ${el.id} ${el.className}`)) continue;
      const combo = el.getAttribute('role') === 'combobox';
      if (type === 'file' ? !fileInSight(el) : !onScreen(el) || !inSight(el)) continue;
      if (tag === 'INPUT' && el.readOnly && !combo && !sent) continue;
      if (!combo && type !== 'file' && comboStandIn(el)) continue;
      if (type !== 'file' && secretControl(el, type)) continue;
      const base = { type, autocomplete: el.getAttribute('autocomplete') || '', hint: hintOf(el), required: el.required || el.getAttribute('aria-required') === 'true',
        sections: sectionsOf(el) };

      // A split date (Workday's From: MM / YYYY) is one field, named by its group, never a "Month" and a "Year".
      const partOf = (n) => ((n.tagName === 'INPUT' && !['radio', 'checkbox', 'file'].includes((n.type || '').toLowerCase())) || n.tagName === 'SELECT'
        ? JW.datePart(n.getAttribute('aria-label') || [...(n.labels || [])].map(labelText).join(' ') || n.getAttribute('placeholder') || '', hintOf(n)) : null);
      if (partOf(el)) {
        const group = dateGroup(el, partOf);
        if (group) {
          group.els.forEach((n) => seen.add(n));
          const values = group.els.map((n) => (n.tagName === 'SELECT' ? (n.selectedOptions[0] && n.selectedOptions[0].value ? clean(n.selectedOptions[0].textContent) : '') : n.value.trim()));
          add({ ...base, kind: 'date', question: dateLabel(group.box, group.els), options: [], parts: group.parts,
            hint: group.els.map(hintOf).join(' '), required: group.els.some((n) => n.required || n.getAttribute('aria-required') === 'true'),
            filled: values.every((v) => v && /\d|[a-z]{3}/i.test(v) && !/^(mm|dd|yyyy|yy)$/i.test(v)), current: values.join('/'),
            sections: sectionsOf(group.box) }, { els: group.els, parts: group.parts });
          continue;
        }
      }

      if (type === 'radio' || type === 'checkbox') {
        const same = el.name ? [...document.querySelectorAll(`input[type="${type}"]`)].filter((n) => n.name === el.name && onScreen(n) && inSight(n)) : [el];
        same.forEach((n) => seen.add(n));
        if (type === 'checkbox' && same.length === 1) {
          add({ ...base, kind: 'checkbox', question: optionLabel(el) || questionOf(el), options: [], filled: false, current: el.checked ? 'Yes' : '' }, { els: [el] });
          continue;
        }
        const labels = same.map(optionLabel);
        const checked = same.filter((n) => n.checked).map(optionLabel);
        add({ ...base, kind: type === 'radio' ? 'radio' : 'checkboxes', question: groupQuestion(same[0]), options: labels,
          required: base.required || !!el.closest('[aria-required="true"]'),
          filled: checked.length > 0, current: checked.join(', '), hint: hintOf(same[0]) }, { els: same });
        continue;
      }
      if (type === 'file') {
        add({ ...base, kind: 'file', question: questionOf(el) || hintOf(el), options: [], filled: !!(el.files && el.files.length),
          current: el.files && el.files[0] ? el.files[0].name : '' }, { els: [el] });
        continue;
      }
      if (combo) {
        const cur = comboValue(el);
        add({ ...base, kind: 'combobox', question: questionOf(el), options: [], filled: !!cur && !/^select/i.test(cur), current: cur }, { els: [el] });
        continue;
      }
      if (tag === 'SELECT') {
        const opts = [...el.options].map((o) => clean(o.textContent));
        const sel = el.selectedOptions[0];
        const filled = !!(sel && sel.value !== '' && !/^(select|choose|please)/i.test(clean(sel.textContent)));
        add({ ...base, kind: 'select', question: questionOf(el), options: opts, filled, current: filled ? clean(sel.textContent) : '' }, { els: [el] });
        continue;
      }
      add({ ...base, kind: tag === 'TEXTAREA' ? 'textarea' : 'text', question: questionOf(el), options: [], filled: !!el.value.trim(), current: el.value }, { els: [el] });
    }
    const done = new Set();
    // a radio group drawn with no input at all (role="radio" boxes): its choices are pressed like buttons
    for (const g of document.querySelectorAll('[role="radiogroup"]')) {
      if (g.querySelector('input[type="radio"]')) continue;
      const radios = [...g.querySelectorAll('[role="radio"]')].filter((n) => visible(n) && !concealed(n));
      if (radios.length < 2 || radios.some((n) => n.tagName === 'BUTTON' && n.type === 'submit' && n.form)) continue;
      radios.forEach((n) => done.add(n.parentElement));
      const on = radios.find((n) => n.getAttribute('aria-checked') === 'true');
      add({ kind: 'buttons', type: '', autocomplete: '', hint: '', required: markedRequired(radios[0]), question: groupQuestion(radios[0]),
        sections: sectionsOf(g), options: radios.map(choiceText), filled: !!on, current: on ? choiceText(on) : '' }, { els: radios });
    }
    // yes/no button pairs (Ashby's): two plain buttons reading Yes and No inside one wrapper
    for (const b of document.querySelectorAll('button')) {
      const p = b.parentElement;
      if (!p || done.has(p)) continue;
      const btns = [...p.children].filter((n) => n.tagName === 'BUTTON');
      const texts = btns.map((n) => JW.normalize(n.textContent));
      if (btns.length !== 2 || !(texts.includes('yes') && texts.includes('no')) || btns.some((n) => n.type === 'submit') || btns.some(concealed)) continue;
      done.add(p);
      const on = btns.find((n) => n.getAttribute('aria-pressed') === 'true' || /active|selected|checked/i.test(n.className));
      add({ kind: 'buttons', type: '', autocomplete: '', hint: '', required: markedRequired(btns[0]), question: nearby(btns[0]) || groupQuestion(btns[0]),
        sections: sectionsOf(btns[0]), options: btns.map(textOf), filled: !!on, current: on ? textOf(on) : '' }, { els: btns });
    }
    return fields;
  }

  /** gather(), plus the choices of each custom dropdown, read by opening it and closing it again. */
  async function scan() {
    const fields = gather();
    for (const f of fields) {
      if (f.kind !== 'combobox') continue;
      const el = registry.get(f.id).els[0];
      try {
        await openCombo(el);
        f.options = [...new Set(comboOptions(el).map(textOf))].slice(0, 300);
        closeCombo(el);
      } catch {
        f.options = [];
      }
    }
    for (const f of fields) f.weak = !f.question;
    for (const f of fields) f.question = f.question || clean(registry.get(f.id).els[0].getAttribute('placeholder') || f.hint);
    if (fields.length) trackForm();
    return { info: info(), fields, frame: location.href, ...(await framesHere()) };
  }

  // --- filling -------------------------------------------------------------------------------

  function setNative(el, value) {
    const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype
      : el instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value);
  }

  function settle(el) {
    el.dispatchEvent(new Event('change', { bubbles: true }));
    el.blur();
    el.dispatchEvent(new Event('blur'));
    el.dispatchEvent(new FocusEvent('focusout', { bubbles: true }));
  }

  /** The props React keeps on a DOM node (`__reactProps$...`), or null on a page that doesn't use React. */
  function reactProps(el) {
    for (const k in el) if (k.startsWith('__reactProps')) return el[k];
    return null;
  }

  function typeInto(el, value) {
    el.focus();
    setNative(el, value);
    el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: value }));
    // React put the old value back: hand it the change directly
    const props = reactProps(el);
    if (el.value !== value && props && props.onChange) {
      setNative(el, value);
      props.onChange({ target: el, currentTarget: el, preventDefault() {} });
    }
  }

  /** Type `text` into a box key by key, the way a person does: a date box that builds its own value from key presses
   * (Workday's, which takes the press and refuses a pasted value) gets each digit, and a plain box gets them as input. */
  function typeKeys(el, text) {
    el.focus();
    if (typeof el.select === 'function') el.select();
    setNative(el, '');
    el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'deleteContentBackward' }));
    for (const ch of String(text)) {
      const init = { key: ch, code: /\d/.test(ch) ? `Digit${ch}` : '', bubbles: true, cancelable: true };
      const down = el.dispatchEvent(new KeyboardEvent('keydown', init));
      el.dispatchEvent(new KeyboardEvent('keypress', init));
      if (down) { // the page didn't take the key itself
        setNative(el, el.value + ch);
        el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: ch }));
      }
      el.dispatchEvent(new KeyboardEvent('keyup', init));
    }
    if (el.value !== String(text) && !el.getAttribute('aria-valuenow')) {
      const props = reactProps(el); // React put the old value back: hand it the change directly
      setNative(el, String(text));
      if (props && props.onChange) props.onChange({ target: el, currentTarget: el, preventDefault() {} });
    }
  }

  /** A split date's boxes, each given its part of `value` ("04/2023"): { ok, picked } or { ok: false, error }. */
  async function fillDate(reg, value) {
    const d = JW.parseDate(value);
    if (!d) return { ok: false, error: 'Not a date: use MM/YYYY' };
    const want = reg.parts.map((p) => d[p]);
    if (want.some((w) => !w)) return { ok: false, error: `Needs the ${reg.parts.filter((p, i) => !want[i]).join(' and ')} too` };
    reg.els.forEach((el, i) => {
      if (el.tagName === 'SELECT') {
        const opts = [...el.options].map((o) => clean(o.textContent));
        let j = opts.findIndex((o, k) => Number(el.options[k].value) === Number(want[i]) || Number(o) === Number(want[i]));
        if (j < 0 && reg.parts[i] === 'month') j = opts.findIndex((o) => o.slice(0, 3).toLowerCase() === ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'][Number(want[i]) - 1]);
        if (j >= 0) { setNative(el, el.options[j].value); el.dispatchEvent(new Event('input', { bubbles: true })); settle(el); }
        return;
      }
      typeKeys(el, want[i]);
      settle(el);
    });
    await wait(60);
    const shown = reg.els.map((el) => (el.tagName === 'SELECT' ? el.value : el.getAttribute('aria-valuetext') || el.value || el.getAttribute('aria-valuenow') || ''));
    const missed = reg.parts.filter((p, i) => !String(shown[i]).replace(/\D/g, '') && !/[a-z]{3}/i.test(shown[i]));
    if (missed.length) return { ok: false, error: `The page didn't take the ${missed.join(' and ')}` };
    return { ok: true, picked: want.join('/') };
  }

  const press = (el) => {
    if (el.tagName === 'BUTTON' && el.type === 'submit') throw new Error('refusing to click a submit button');
    ['mousedown', 'mouseup'].forEach((t) => el.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true, view: window })));
    el.click();
  };

  async function fillCombo(el, value) {
    await openCombo(el);
    let opts = comboOptions(el);
    let i = JW.optionIndex(value, opts.map(textOf));
    if (i < 0 && el.tagName === 'INPUT') {
      typeInto(el, value);
      await waitFor(() => comboOptions(el).length, 700);
      opts = comboOptions(el);
      i = JW.optionIndex(value, opts.map(textOf));
    }
    if (i < 0) {
      closeCombo(el);
      return { ok: false, error: 'No matching option' };
    }
    const picked = textOf(opts[i]);
    press(opts[i]);
    await wait(60);
    if (comboOptions(el).length) closeCombo(el);
    return { ok: true, picked };
  }

  async function attachFile(el, file) {
    const dt = new DataTransfer();
    dt.items.add(file);
    el.files = dt.files;
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
    // Greenhouse's React upload shows the name in .file-upload__filename; when it doesn't, call its handler (job_app_filler's trick)
    const box = el.closest('[class*="file-upload" i]');
    const props = reactProps(el);
    if (box && props && props.onChange) {
      await wait(400);
      if (!box.querySelector('[class*="filename" i]')) props.onChange({ target: { files: [file] } });
    }
    const zone = el.closest('[class*="drop" i], [data-dropzone]') || (el.parentElement && el.parentElement.closest('[class*="drop" i]'));
    if (zone) {
      const d = new DataTransfer();
      d.items.add(file);
      for (const t of ['dragenter', 'dragover', 'drop']) zone.dispatchEvent(new DragEvent(t, { bubbles: true, cancelable: true, dataTransfer: d }));
    }
  }

  async function fillOne(item) {
    const reg = registry.get(item.id);
    if (!reg) return { id: item.id, ok: false, error: 'The page changed; scan again' };
    const els = reg.els;
    const value = String(item.value == null ? '' : item.value);
    // read in sight, then moved out of it (or its frame hidden) before Fill: nothing goes where the person can't see
    if (!item.clear && !(item.kind === 'file' ? fileInSight(els[0]) : els.some(inSight))) return { id: item.id, ok: false, error: "Out of sight on the page: jobwatch fills only what you can see" };
    try {
      if (item.kind === 'file' && item.clear) {
        els[0].value = '';
        els[0].files = new DataTransfer().files;
        els[0].dispatchEvent(new Event('input', { bubbles: true }));
        els[0].dispatchEvent(new Event('change', { bubbles: true }));
        return { id: item.id, ok: true, picked: 'Removed' };
      }
      if (item.kind === 'file') {
        if (!item.resume) return { id: item.id, ok: false, error: 'No file to attach' };
        const bytes = Uint8Array.from(atob(item.resume.b64), (c) => c.charCodeAt(0));
        await attachFile(els[0], new File([bytes], item.resume.name, { type: item.resume.type || 'application/octet-stream' }));
        return { id: item.id, ok: true, picked: item.resume.name };
      }
      if (item.kind === 'select') {
        const el = els[0];
        const i = JW.optionIndex(value, [...el.options].map((o) => clean(o.textContent)));
        if (i < 0) return { id: item.id, ok: false, error: 'No matching option' };
        el.focus();
        setNative(el, el.options[i].value);
        el.dispatchEvent(new Event('input', { bubbles: true }));
        settle(el);
        return { id: item.id, ok: true, picked: clean(el.options[i].textContent) };
      }
      if (item.kind === 'radio' || item.kind === 'checkboxes' || item.kind === 'buttons') {
        const label = item.kind === 'buttons' ? choiceText : optionLabel;
        const i = JW.optionIndex(value, els.map(label));
        if (i < 0) return { id: item.id, ok: false, error: 'No matching option' };
        const el = els[i];
        if (item.kind === 'buttons' ? concealed(el) : !inSight(el)) return { id: item.id, ok: false, error: "Out of sight on the page: jobwatch fills only what you can see" };
        if (item.kind === 'buttons') press(el);
        else if (!el.checked) el.click();
        await wait(60); // a page that redraws the choice itself may put the old one back
        const took = item.kind !== 'buttons' ? el.checked : el.getAttribute('role') !== 'radio' || el.getAttribute('aria-checked') === 'true';
        if (!took) return { id: item.id, ok: false, error: "The page didn't take the choice: click it yourself" };
        return { id: item.id, ok: true, picked: label(el) };
      }
      if (item.kind === 'date') return { id: item.id, ...(await fillDate(reg, value)) };
      if (item.kind === 'checkbox') {
        const want = /^(yes|true|checked)/i.test(value);
        if (want !== els[0].checked && (want || /^(no|false)/i.test(value))) els[0].click();
        return { id: item.id, ok: true, picked: want ? 'Ticked' : 'Not ticked' };
      }
      if (item.kind === 'combobox') return { id: item.id, ...(await fillCombo(els[0], value)) };
      typeInto(els[0], els[0].tagName === 'INPUT' ? JW.oneLine(value) : value);
      settle(els[0]);
      return { id: item.id, ok: true };
    } catch (e) {
      return { id: item.id, ok: false, error: String((e && e.message) || e) };
    }
  }

  async function fill(items) {
    const out = [];
    filling = true;
    try {
      for (const item of items) out.push(await fillOne(item));
    } finally {
      filling = false;
    }
    return out;
  }

  // --- the form being replaced in place -------------------------------------------------------------

  // Multi-step forms in a single-page app (Workday's Save and Continue) swap the step without a navigation, so the
  // side panel would keep rows for fields that are gone. After a scan, watch the page and tell the panel once when
  // most of the scanned fields have left it. Not while filling: that opens dropdowns and follow-up questions.
  let scanned = [];
  let filling = false;
  let observer = null;
  let checkTimer = 0;

  function stillThere(els) {
    return els.some((el) => el.isConnected && (el.type === 'file' || onScreen(el)));
  }

  function checkReplaced() {
    checkTimer = 0;
    if (!alive()) return standDown();
    if (filling) return;
    if (!JW.formReplaced(scanned.length, scanned.filter(stillThere).length)) return;
    stopTracking();
    tell({ type: 'formChanged' });
  }

  function stopTracking() {
    if (observer) observer.disconnect();
    observer = null;
    clearTimeout(checkTimer);
    checkTimer = 0;
  }

  function trackForm() {
    scanned = [...registry.values()].map((reg) => reg.els);
    if (observer) return;
    observer = new MutationObserver(() => {
      if (!alive()) return standDown();
      clearTimeout(checkTimer);
      checkTimer = setTimeout(checkReplaced, 400);
    });
    observer.observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['style', 'class', 'hidden'] });
  }

  // --- the files put on the form ------------------------------------------------------------------

  // The resume and the cover letter, noted as they are attached (by you or by Fill): many upload boxes empty their
  // input once they have the file, so at Submit it would be gone. Only those two kinds are ever read.
  const SENT_MAX = 5 * 1024 * 1024; // a bigger file is named, not copied: the extension's own storage holds ~10 MB
  const attached = new Map(); // 'resume' | 'letter' -> { input, name, size, at, b64 }

  function remember(input, dropped) {
    const file = dropped || (input.files && input.files[0]);
    const kind = JW.sentKind({ kind: 'file', question: questionOf(input) || hintOf(input), hint: hintOf(input), sections: sectionsOf(input) }, file && file.name);
    if (!kind) return;
    const had = attached.get(kind);
    if (!file) { // taken out of its box
      if (had && had.input === input) attached.delete(kind);
      return;
    }
    if (had && had.name === file.name && had.size === file.size && had.at === file.lastModified) {
      had.input = input;
      return;
    }
    const entry = { input, name: file.name, size: file.size, at: file.lastModified, b64: '' };
    attached.set(kind, entry);
    if (file.size > SENT_MAX) return;
    const reader = new FileReader();
    reader.onload = () => { entry.b64 = String(reader.result).split(',')[1] || ''; };
    reader.readAsDataURL(file);
  }

  const onAttach = (e) => {
    if (e.target && e.target.tagName === 'INPUT' && e.target.type === 'file') remember(e.target);
  };

  function onDrop(e) {
    const file = e.dataTransfer && e.dataTransfer.files[0];
    for (let box = e.target, i = 0; file && box && box.querySelector && i < 5; i++, box = box.parentElement) {
      const input = box.querySelector('input[type="file"]');
      if (input) return remember(input, file);
    }
  }

  /** What is attached as the form goes: [{ kind, name, b64 }]. One taken off again (its box still there and empty,
   * its name nowhere on the page) is forgotten. */
  function sentFiles() {
    for (const input of document.querySelectorAll('input[type="file"]')) if (input.files && input.files[0]) remember(input);
    for (const [kind, f] of attached) {
      if (f.input.isConnected && !(f.input.files && f.input.files.length) && !JW.normalize(document.body.innerText).includes(JW.normalize(f.name).slice(0, 12))) attached.delete(kind);
    }
    return [...attached].map(([kind, f]) => ({ kind, name: f.name, b64: f.b64 }));
  }

  // --- the person's own submit --------------------------------------------------------------------

  let watching = false;
  let lastCapture = 0;

  function currentErrors() {
    return [...document.querySelectorAll('[aria-invalid="true"], [role="alert"], [class*="error" i]')]
      .some((n) => visible(n) && (n.getAttribute('aria-invalid') === 'true' || textOf(n).length > 0));
  }

  /** The form as it is being sent: { pairs: every answered question (never a password or private number, nor the
   * voluntary ones), cover: a cover letter typed or pasted into it, missing: the required questions still empty }. */
  function sending() {
    const pairs = [], missing = [], asked = [], boxes = [], files = sentFiles();
    let cover = '';
    for (const f of gather({ sent: true })) {
      const question = f.question || clean(f.hint);
      if (!question || JW.isVoluntary(f)) continue;
      if (JW.sentKind(f)) boxes.push(JW.sentKind(f));
      const job = JW.workEntry(f.sections, f.hint);
      const named = job && JW.workKey(question, f.hint) ? `Work experience ${job.n}: ${question}` : question;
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
    return { pairs, cover, missing, files, asked, boxes };
  }

  const collect = () => sending().pairs;

  function capture() {
    if (!alive()) return standDown();
    const now = Date.now();
    if (now - lastCapture < 1500) return;
    lastCapture = now;
    const before = JW.looksSubmitted(document.body.innerText);
    tell({ type: 'captured', ...sending(), info: info(), frame: location.href });
    poll(before);
  }

  /** A multi-step form moving on: what this step holds is kept too, since it leaves the page. */
  function keepStep() {
    if (!alive()) return standDown();
    tell({ type: 'captured', step: true, ...sending(), info: info(), frame: location.href });
  }

  // A page that shows its thank-you in place (no navigation): watch for it after each submit, one watcher at a time.
  let polling = false;

  async function poll(before) {
    if (before || polling) return;
    polling = true;
    for (let i = 0; i < 120; i++) {
      await wait(1000);
      if (!alive()) break;
      if (JW.looksSubmitted(document.body.innerText) && !currentErrors()) {
        tell({ type: 'looksSubmitted' });
        break;
      }
    }
    polling = false;
  }

  function isSubmitControl(el) {
    const label = el.value && el.tagName === 'INPUT' ? el.value : el.textContent;
    if (JW.isSubmitLabel(label)) return true;
    return el.type === 'submit' && !/\b(next|continue|back|previous|upload|add|attach|save)\b/i.test(label);
  }

  // Only the person's own press counts: a page can click its Submit from a script, or send its form (a submit event
  // the browser fires, and so marks trusted), then show a thank-you, to have jobwatch keep answers of its choosing and
  // record an application nobody sent. A submit counts only right after the person pressed Enter in that form, or
  // pressed one of its buttons that isn't a choice (a Yes/No pair).
  let pressed = { at: 0, el: null }; // the person's last Enter or button press

  function onClick(e) {
    if (!e.isTrusted) return;
    const b = e.target.closest && e.target.closest('button, input[type="submit"], input[type="image"], [role="button"]');
    if (!b) return;
    if (![...registry.values()].some((reg) => reg.els.includes(b))) pressed = { at: Date.now(), el: b };
    if (isSubmitControl(b)) capture();
    else if (/\b(next|continue)\b/i.test(b.value || b.textContent)) keepStep();
  }

  function onKey(e) {
    if (e.isTrusted && e.key === 'Enter') pressed = { at: Date.now(), el: e.target };
  }

  function onSubmit(e) {
    const form = e.target;
    if (Date.now() - pressed.at < 1000 && form && form.contains && form.contains(pressed.el)) capture();
  }

  const LISTENERS = [['submit', onSubmit], ['click', onClick], ['keydown', onKey], ['change', onAttach], ['drop', onDrop]];

  function watch() {
    if (watching) return;
    watching = true;
    for (const [type, on] of LISTENERS) document.addEventListener(type, on, true);
    for (const input of document.querySelectorAll('input[type="file"]')) if (input.files && input.files[0]) remember(input);
  }

  /** Stop watching the page: no listeners, no observer, no timer left behind. */
  function standDown() {
    watching = false;
    for (const [type, on] of LISTENERS) document.removeEventListener(type, on, true);
    window.removeEventListener('message', onFrameMessage);
    attached.clear();
    stopTracking();
  }

  // --- the job posting on screen (the side panel's "Save this posting to jobwatch"), on a company's page ---------

  /** The company page's title and company, and the text it shows (its main part, else the whole page). */
  function readPosting() {
    const main = document.querySelector('main, [role="main"], article');
    const root = main && main.innerText.length > 400 ? main : document.body;
    const { title, company } = info();
    return { title, company, text: JW.tidyText(root.innerText) };
  }

  globalThis.JWPage = { scan, fill, info, collect, sending, watch, gather, readPosting, alive, standDown };
})();
