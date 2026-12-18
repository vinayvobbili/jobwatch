/* Copied from chrome-extension/page.js by scripts/try_demo.py build: don't edit here. */
/**
 * Content script, injected into every frame of the tab when the person clicks "Fill this application".
 * It reads the form (scan), puts values in it (fill), reads company and title off the page (info) and
 * watches for the person's own submit. It never clicks Submit, Next or any button that sends the form; the only
 * press the extension makes is Add Another, from add-entry.js (injected for that press, not part of this script).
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
    // Breezy: the job in the hero banner, the company in the header's brand; no wrapper, its labels read the plain way
    { name: 'breezy', match: (h) => /(^|\.)breezy\.hr$/.test(h),
      title: () => pick('.banner h1, .hero h1'),
      company: () => pick('.brand h1, a.brand') },
    // Workday: a dash in the job title is a team, so neither name is split off the title (JW.workdayNames)
    { name: 'workday', match: (h) => /(^|\.)myworkday(jobs|site)\.com$/.test(h), names: () => JW.workdayNames(location.href,
      pick('[data-automation-id="jobPostingHeader"]'), clean(document.title),
      (document.querySelector('meta[property="og:site_name"]') || {}).content || '') },
    // Paylocity: the page's title is "<company> - <job> Application", and the job's own dashes would split it wrong
    { name: 'paylocity', match: (h) => h === 'recruiting.paylocity.com',
      title: () => pick('.job-apply-title, .job-preview-title'),
      company: () => pick('#LayoutLogoName') || (document.title.match(/^(.+?)\s+-\s+/) || [])[1] || '' },
    { name: 'icims', match: (h) => /(^|\.)icims\.com$/.test(h), names: () => JW.icimsNames(location.href) },
  ];
  const adapter = () => ADAPTERS.find((a) => a.match(location.hostname)) || {};

  function pick(selector, strip) {
    const el = document.querySelector(selector);
    const t = el ? clean(el.textContent) : '';
    return strip ? t.replace(strip, '') : t;
  }

  function info() {
    const a = adapter();
    const named = a.names && a.names();
    if (named) return { system: a.name, ...named };
    const og = (p) => (document.querySelector(`meta[property="${p}"]`) || {}).content || '';
    let title = (a.title && a.title()) || '';
    let company = (a.company && a.company()) || '';
    // og:title is often the job title alone (Greenhouse's new boards); the page's own title names the company
    // an og:title's "Engineer - Payments" is a team, never the company: only the page's own title may be guessed from
    for (const [pageTitle, guess] of [[clean(og('og:title')), false], [clean(document.title), true]]) {
      if (title && company) break;
      const named = JW.pageNames(pageTitle, og('og:site_name'), guess);
      title = title || named.title;
      company = company || named.company;
    }
    company = company || clean(og('og:site_name'));
    return { system: a.name || 'other', title, company };
  }

  // --- reading the form ---------------------------------------------------------------------------

  const clean = (s) => String(s || '').replace(/\s+/g, ' ').replace(/[*✱]/g, '').replace(/\s*\(?required\)?$/i, '').replace(/^\s*required\.\s*/i, '').trim();
  /** Whether a label marks its field required in words or a star alone, with no attribute on the box (JazzHR's "First
   * Name*", Teamtailor's "Email*Required" and "Required. By submitting ..."). */
  const starred = (label) => !!label && /[*✱]\s*(required)?\s*$|\(required\)\s*$|^\s*required\./i.test(label.textContent.trim());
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
  // read what goes in. Such a field is never read, filled, suggested into or kept as the person's answer.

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
   * left, or past the right edge), see-through, or clipped to nothing by its own clip or a box around it. A box that sits
   * further down a scrolling box (overflow auto or scroll: a form in a <main> that scrolls by itself, the page itself
   * not) is only out of view, not concealed: scrolling brings it, so it counts as seen where that box is. */
  function concealed(box) {
    if (!box || !box.isConnected) return true;
    const r = box.getBoundingClientRect();
    if (r.width < SMALLEST || r.height < SMALLEST) return true;
    const x = r.left + window.scrollX, y = r.top + window.scrollY;
    if (x + r.width <= 0 || y + r.height <= 0 || x >= document.documentElement.clientWidth) return true;
    const seen = { left: r.left, top: r.top, right: r.right, bottom: r.bottom };
    let anchored = false;
    for (let n = box; n && n.nodeType === 1; n = n.parentElement) {
      const s = getComputedStyle(n);
      if (Number(s.opacity) < 0.1 || /opacity\(\s*0*(\.0\d*)?%?\s*\)/.test(s.filter || '') || clippedAway(s)) return true;
      if (n !== box && /hidden|clip/.test(`${s.overflowX} ${s.overflowY}`)) {
        const b = n.getBoundingClientRect();
        Object.assign(seen, { left: Math.max(seen.left, b.left), top: Math.max(seen.top, b.top), right: Math.min(seen.right, b.right), bottom: Math.min(seen.bottom, b.bottom) });
        if (seen.right - seen.left < SMALLEST || seen.bottom - seen.top < SMALLEST) return true;
      } else if (n !== box && scrolls(n, s)) {
        const b = n.getBoundingClientRect();
        // the first such box: scrolling brings the field to where that box shows; any further out is clipped as usual
        if (anchored) Object.assign(seen, { left: Math.max(seen.left, b.left), top: Math.max(seen.top, b.top), right: Math.min(seen.right, b.right), bottom: Math.min(seen.bottom, b.bottom) });
        else Object.assign(seen, { left: b.left, top: b.top, right: b.right, bottom: b.bottom });
        anchored = true;
        if (seen.right - seen.left < SMALLEST || seen.bottom - seen.top < SMALLEST) return true;
      }
    }
    return false;
  }

  /** A box the person scrolls (overflow auto or scroll, with more inside than it shows). */
  const scrolls = (n, s) => /auto|scroll/.test(`${s.overflowX} ${s.overflowY}`) && (n.scrollHeight > n.clientHeight + 1 || n.scrollWidth > n.clientWidth + 1);

  const overlaps = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;

  /** Whether the person can see a field: the box itself; for a choice, its label or the box the page draws it as (a
   * page hides the real input under its drawing); for a dropdown, its control; for a see-through select, the page's own
   * box laid under it (beside it in the same parent, overlapping it). */
  function inSight(el) {
    if (!concealed(el)) return true;
    if (el.matches('input[data-automation-id^="dateSection"]')) { // Workday's date boxes sit under its own MM / YYYY text
      const wrap = el.closest('[data-automation-id="dateInputWrapper"]');
      return !!wrap && !concealed(wrap);
    }
    const type = (el.type || '').toLowerCase();
    if (type === 'radio' || type === 'checkbox') return [drawnAs(el), ...(el.labels || []), el.closest('label')].some((b) => b && !concealed(b));
    if (el.getAttribute('role') === 'combobox') return !concealed(comboControl(el));
    if (el.tagName === 'SELECT' && el.parentElement) {
      const r = el.getBoundingClientRect();
      return [...el.parentElement.children].some((n) => n !== el && !concealed(n) && overlaps(n.getBoundingClientRect(), r));
    }
    return false;
  }

  const ASKS_RESUME = /\b(upload|attach|choose|select|add)\b.{0,20}(resume|résumé|\bcv\b)/i;

  /** A resume box whose button sits away from it (Breezy's "Upload Resume" at the top of its form): an input named for
   * the resume counts when its own form shows a button that says it uploads one. */
  function openedFromAfar(el) {
    if (!el.form || !/resume|(^|[^a-z])cv([^a-z]|$)/i.test(`${el.name} ${el.id}`)) return false;
    return [...el.form.querySelectorAll('button, a, label, [role="button"]')]
      .some((b) => ASKS_RESUME.test(b.textContent.replace(/\s+/g, ' ')) && visible(b) && !concealed(b));
  }

  /** Whether the person can see an upload box: a file input is nearly always hidden under the page's own button or drop
   * zone, so the box that holds it alone (a few levels up, before one that holds another field), its label or its
   * form's button for it must show. */
  function fileInSight(el) {
    for (let box = el, i = 0; box && box !== document.body && i < 4; i++, box = box.parentElement) {
      if (i && [...box.querySelectorAll('input, select, textarea')].some((n) => n !== el && n.type !== 'hidden')) break;
      if (visible(box) && !concealed(box)) return true;
    }
    return [...(el.labels || [])].some((l) => visible(l) && !concealed(l)) || openedFromAfar(el);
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
      const drop = p.closest('[aria-haspopup="listbox"]'); // a dropdown drawn inside its own label (Paylocity): its value is no part of the question
      if (drop && drop !== label && label.contains(drop)) continue;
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
    const aria = clean(el.getAttribute('aria-label') || '');
    // a dropdown whose name is only what it shows ("Select One Required"): its question is the legend of its fieldset
    // (seen live: a page of yes/no questions in rich-text legends, every one read as "Select One")
    if (aria && !ownWordsOnly(el, aria)) return aria;
    const legend = el.closest('fieldset')?.querySelector('legend');
    if (legend && textOf(legend)) return textOf(legend);
    return nearby(el) || precedingText(el) || aria;
  }

  /** Whether a name says nothing but the control's own shown text, maybe with "Required" after it. */
  function ownWordsOnly(el, name) {
    const own = clean(el.textContent || el.value || '');
    return !!own && name.replace(/\s*\brequired\s*$/i, '').trim().toLowerCase() === own.toLowerCase();
  }

  // What an upload box's own button or status line says: never the question ("Attach", "Total 0 file selected")
  const FILE_JUNK = /^(attach|upload|browse|choose( a)? file|select( a)? file|drop or select\b.*|drag (and|&) drop\b.*|.*\b\d+ files? selected|no file (chosen|selected)|enter manually)$/i;

  /** What an upload box asks for: the heading its box names itself by (Greenhouse's "Resume/CV", Rippling's "Résumé"),
   * else its field's label (Lever's "Resume/CV" beside "ATTACH RESUME/CV"), else its own label, else its name made
   * readable ("cResume" -> "Resume"). Never the button's word or a screen reader's file count. */
  function fileQuestion(el) {
    for (let box = el, i = 0; box && box !== document.body && i < 5; i++, box = box.parentElement) {
      const ids = (box.getAttribute('aria-labelledby') || '').split(/\s+/).filter(Boolean);
      const parts = ids.map((id) => document.getElementById(id)).filter(Boolean).map(textOf).filter((t) => t && !FILE_JUNK.test(t));
      if (parts.length) return clean(parts.join(' '));
    }
    if (adapter().wrapper && el.closest(adapter().wrapper)) {
      const t = nearby(el);
      if (t && !FILE_JUNK.test(t)) return t;
    }
    const own = questionOf(el);
    if (own && !FILE_JUNK.test(own)) return own;
    const hint = hintOf(el).replace(/([a-z])([A-Z])/g, '$1 $2');
    return /\b(resume|cv)\b/i.test(hint) ? 'Resume' : /\bcover\b/i.test(hint) ? 'Cover letter' : '';
  }

  /** Whether an upload box is required: its own mark, its group's aria-required, or a visible star or "required" mark
   * beside its heading, in a box that holds no other field. */
  function fileRequired(el) {
    if (el.required || el.closest('[aria-required="true"]')) return true;
    for (let box = el.parentElement, i = 0; box && box !== document.body && i < 5; i++, box = box.parentElement) {
      if ([...box.querySelectorAll('input, select, textarea')].some((n) => n !== el && n.type !== 'hidden' && (n.type === 'file' || onScreen(n)))) break;
      if ([...box.querySelectorAll('.required, [class*="required" i], span, label, div')]
        .some((n) => visible(n) && !n.querySelector('input') && (n.matches('.required, [class*="required" i]') || (!n.children.length && /^[*✱]$/.test(n.textContent.trim()))))) return true;
    }
    return false;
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

  function groupQuestion(first, same = [first]) {
    const fs = first.closest('fieldset');
    const legend = fs && fs.querySelector('legend');
    if (legend && textOf(legend)) return textOf(legend);
    const g = first.closest('[role="group"], [role="radiogroup"]');
    if (g) {
      if (g.getAttribute('aria-labelledby') && byIds(g.getAttribute('aria-labelledby'))) return byIds(g.getAttribute('aria-labelledby'));
      if (g.getAttribute('aria-label')) return clean(g.getAttribute('aria-label'));
    }
    // a wrapper shared with another field (Ashby's Phone, its texting consent radios under it): its label is that field's
    const a = adapter();
    const wrapper = a.wrapper && first.closest(a.wrapper);
    const shared = !!wrapper && [...wrapper.querySelectorAll('input, select, textarea')]
      .some((n) => !same.includes(n) && !['hidden', 'radio', 'checkbox'].includes(n.type) && onScreen(n));
    return (!shared && nearby(first)) || groupLead(same) || (shared ? nearby(first) : '');
  }

  /** The text just before a group of choices, read upwards from the box that holds them all: "SMS", then the paragraph
   * over it ("Check Yes or No to agree to text messages ..."), as "SMS: Check Yes or No ...". Climbing stops at a box
   * that holds a field other than choices, so it never reads a neighbour's question. */
  function groupLead(same) {
    let box = same[0].parentElement;
    while (box && !same.every((n) => box.contains(n))) box = box.parentElement;
    const found = [];
    for (let node = box, up = 0; node && node !== document.body && up < 5; up++, node = node.parentElement) {
      for (let s = node.previousElementSibling; s; s = s.previousElementSibling) {
        if (s.querySelector('input, select, textarea, button')) break;
        const t = labelText(s);
        if (t) { found.push(t.length > 200 ? `${t.slice(0, 200).replace(/\s+\S*$/, '')} …` : t); break; }
      }
      if (found.length && found[found.length - 1].split(' ').length > 3) break;
      const up1 = node.parentElement;
      if (!up1 || [...up1.querySelectorAll('input, select, textarea')].some((n) => !same.includes(n) && !['hidden', 'radio', 'checkbox'].includes(n.type) && onScreen(n))) break;
    }
    return found.join(': ');
  }

  // --- the headings a field sits under, and split dates ----------------------------------------------

  const HEADINGS = ['h1', 'h2', 'h3', 'h4', 'h5', 'h6', '[role="heading"]', '.section-heading']; // the last is Paylocity's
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
    const add = (t) => { if (t && t.length < 120 && !out.includes(t)) out.push(t); };
    for (let node = el, box = el.parentElement; box && box !== document.body && out.length < 6; node = box, box = box.parentElement) {
      add(headingBeside(node));
      add(boxHeading(box, el));
    }
    return out;
  }

  /** The heading just before `node` among its siblings ("Work Experience 1" over the box that holds that job's fields,
   * Workday's way), '' when another field's box comes first: the heading beside a section's fields, not around them. */
  function headingBeside(node) {
    for (let n = node.previousElementSibling, i = 0; n && i < 8; n = n.previousElementSibling, i++) {
      if (n.matches(HEADINGS.join(', '))) {
        const t = textOf(n);
        if (t) return t;
      } else if (n.querySelector('input, select, textarea')) return '';
    }
    return '';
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
      if (q && /[a-z]/i.test(q) && !JW.datePart(q) && (!JW.GENERIC.test(JW.normalize(q)) || /^(from|to|start date|end date)$/i.test(q))) return q; // not the "/" between the boxes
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

  const FIELDS = 'input:not([type=hidden]), textarea, select, [role=combobox], [role=radio], [role=checkbox]';
  const WD_DROPDOWN = '[data-automation-id^="formField"] button[aria-haspopup="listbox"]';
  const WD_DATE_INPUT = 'input[data-automation-id^="dateSection"]';

  /** A question's help text ("Please write this in your own words"): what its aria-describedby names, and the text of
   * the widest box around it that holds no other field. Read only to see what the question asks of the person. */
  function helpOf(els) {
    const out = [];
    for (const id of (els[0].getAttribute('aria-describedby') || '').split(/\s+/).filter(Boolean)) {
      const d = document.getElementById(id);
      if (d) out.push(d.textContent);
    }
    let best = null;
    for (let box = els[0].parentElement, i = 0; box && box !== document.body && i < 5; box = box.parentElement, i++) {
      if ([...box.querySelectorAll(FIELDS)].some((c) => !els.includes(c))) break; // reached another field
      best = box;
    }
    if (best) out.push(best.innerText || best.textContent || '');
    return out.join(' ').replace(/\s+/g, ' ').trim().slice(0, 800);
  }

  function comboControl(el) {
    if (el.tagName === 'BUTTON') return el; // Workday's dropdown is the button itself
    return el.closest('[class*="control" i]') || el.closest('[class*="select" i]') || el.parentElement;
  }

  function comboValue(el) {
    // the chosen option's text, a few levels up: react-select draws it beside its input's own box, not inside it
    for (let box = el.parentElement, i = 0; box && i < 4; i++, box = box.parentElement) {
      if (i && [...box.querySelectorAll('input, select, textarea')].some((n) => n !== el && n.type !== 'hidden' && !comboStandIn(n) && onScreen(n))) break;
      const v = box.querySelector('[class*="single-value" i], [class*="singleValue" i], [class*="selected" i]');
      if (v && textOf(v)) return textOf(v);
    }
    return el.tagName === 'INPUT' ? el.value : textOf(el);
  }

  const MENUS = '[role="listbox"], [class*="menu" i]';
  // the dropdown menus on screen: a site's own navigation "menu" holds no options, so it isn't one, nor is the list a
  // search box shows its chosen entry in (a listbox always on the page): read as the nearest menu, a School's
  // chosen pill was the Degree dropdown's one "option" below it, and no degree was ever picked (seen live)
  const PICKED_LIST = '[data-automation-id="selectedItemList"]';
  const menusShown = () => [...document.querySelectorAll(MENUS)].filter((m) => visible(m) && !m.matches(PICKED_LIST) &&
    (m.getAttribute('role') === 'listbox' || m.querySelector('[role="option"], [class*="option" i]')));
  const opened = new WeakMap(); // combobox -> the menu that appeared when it was opened

  /** The id of the list a dropdown says is its own: on the box typed into, or (Paylocity) on the box around it. */
  function namedList(el) {
    const owner = el.hasAttribute('aria-controls') || el.hasAttribute('aria-owns') ? el : el.closest('[aria-haspopup="listbox"][aria-owns]');
    return owner ? owner.getAttribute('aria-controls') || owner.getAttribute('aria-owns') : '';
  }

  /** Paylocity's own list (role="list" of role="listitem" rows), which keeps only the rows in view on the page. */
  function windowed(el) {
    const box = comboListbox(el);
    return !!box && box.id === namedList(el) && !box.querySelector('[role="option"]') && !!box.querySelector('[role="listitem"]');
  }

  /** Scrolls such a list from its top, handing `visit` the rows in view until it returns true or the list ends. */
  async function walkList(el, visit) {
    const box = comboListbox(el);
    const scroller = [box, ...box.querySelectorAll('*')].find((n) => n.scrollHeight > n.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(n).overflowY));
    if (scroller) scroller.scrollTop = 0;
    for (let turn = 0; turn < 100; turn++) {
      await wait(40); // the page draws the next rows on its scroll event
      if (visit(comboOptions(el))) return;
      if (!scroller || scroller.scrollTop + scroller.clientHeight >= scroller.scrollHeight - 1) return;
      scroller.scrollTop += Math.max(1, Math.floor(scroller.clientHeight * 0.8));
    }
  }

  /** What every choice of an open dropdown says. */
  async function optionTexts(el) {
    if (!windowed(el)) return comboOptions(el).map(textOf);
    const texts = [];
    await walkList(el, (opts) => { texts.push(...opts.map(textOf)); });
    return texts;
  }

  /** A dropdown's own menu: the one it names (aria-controls), else the one that appeared when it was opened, else, for
   * one that says it is open, the menu nearest it. Never just the first menu on the page: a menu another dropdown left
   * open (Rippling's) would give this one its options. */
  function comboListbox(el) {
    const id = namedList(el);
    const box = id && document.getElementById(id);
    if (box && box.isConnected) return box;
    const mine = opened.get(el);
    if (mine && mine.isConnected && visible(mine)) return mine;
    const shown = menusShown().filter((m) => !m.parentElement || !m.parentElement.closest(MENUS));
    if (!shown.length) return null;
    if (el.getAttribute('aria-expanded') === 'false') return null;
    const depth = (m) => { // how deep the box holding both the menu and the dropdown sits: the nearest menu shares the deepest
      let a = m;
      while (a && !a.contains(el)) a = a.parentElement;
      let d = 0;
      for (; a; a = a.parentElement) d++;
      return d;
    };
    return shown.map((m) => [depth(m), m]).sort((a, b) => b[0] - a[0])[0][1];
  }

  function comboOptions(el) {
    const box = comboListbox(el);
    if (!box) return [];
    let o = [...box.querySelectorAll('[role="option"]')];
    if (!o.length && box.id === namedList(el)) o = [...box.querySelectorAll('[role="listitem"]')];
    return o.length ? o : [...box.querySelectorAll('[class*="option" i]')];
  }

  const key = (el, type, init) => el.dispatchEvent(new KeyboardEvent(type, { key: init, code: init, bubbles: true, cancelable: true }));

  async function openCombo(el) {
    if (el.getAttribute('aria-expanded') === 'true' && comboOptions(el).length) return;
    if (menusShown().length) await clickAway(); // a menu another dropdown left open would be read as this one's
    const before = new Set(menusShown());
    const note = () => { // the menu that appeared for this dropdown is its own
      const fresh = menusShown().filter((m) => !before.has(m) && (m.querySelector('[role="option"], [class*="option" i]')));
      if (fresh.length && !opened.has(el)) opened.set(el, fresh[fresh.length - 1]);
      return comboOptions(el).length;
    };
    opened.delete(el);
    const seen = new MutationObserver(note);
    seen.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['style', 'class', 'aria-expanded'] });
    try {
      await openComboNow(el, note);
    } finally {
      seen.disconnect();
    }
  }

  async function openComboNow(el, note) {
    el.focus();
    const c = comboControl(el);
    const mouse = (t) => c.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true, button: 0, view: window }));
    mouse('mousedown');
    if (!(await waitFor(note, 150))) {
      mouse('mouseup');
      mouse('click');
    }
    if (!(await waitFor(note, 150))) key(el, 'keydown', 'ArrowDown');
    if (!(await waitFor(note, 300))) {
      // Greenhouse's boards open the menu from a plain div's React handler (job_app_filler's trick).
      const shell = el.closest('[class*="select-shell" i]');
      const trigger = (shell && [...shell.children].find((n) => !n.attributes.length)) || c;
      const props = reactProps(trigger) || reactProps(c);
      const ev = { defaultPrevented: false, button: 0, preventDefault() {}, stopPropagation() {} };
      if (props && props.onMouseDown) props.onMouseDown(ev);
      if (props && props.onMouseUp && !note()) props.onMouseUp(ev);
    }
    await waitFor(note, 500);
  }

  /** A press on the page's empty margin, which closes a menu that ignores Escape (Rippling's), then a wait for it to go. */
  async function clickAway() {
    const at = { bubbles: true, cancelable: true, button: 0, view: window, clientX: 1, clientY: 1 };
    for (const t of ['mousedown', 'mouseup', 'click']) document.body.dispatchEvent(new MouseEvent(t, at));
    await waitFor(() => !menusShown().length, 300);
  }

  async function closeCombo(el) {
    key(el, 'keydown', 'Escape');
    el.blur();
    el.dispatchEvent(new Event('blur'));
    el.dispatchEvent(new FocusEvent('focusout', { bubbles: true }));
    const mine = opened.get(el);
    const named = document.getElementById(namedList(el) || '');
    if ((mine && mine.isConnected && visible(mine)) || (named && visible(named) && named.getAttribute('role') === 'list')) await clickAway();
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

  /** A box that searches the site or its job list, or sorts it, asks nothing of an application: iCIMS shows its search
   * form where a closed posting was. A form that takes a file or writing is never one. */
  function siteSearch(el) {
    if (el.tagName === 'SELECT' && /sort/i.test(`${el.id} ${el.name}`) && /^sort( by)?\b/i.test(questionOf(el))) return true;
    const form = el.closest('form, [role="search"]');
    if (!form || form.querySelector('input[type="file"], textarea')) return false;
    const path = (form.getAttribute('action') || '').split(/[?#]/)[0];
    return form.getAttribute('role') === 'search' || /^(job)?search(form)?$/i.test(form.id || form.getAttribute('name') || '') || /\/search(\.\w+)?\/?$/i.test(path);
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
      Object.defineProperty(f, 'els', { value: reg.els }); // not enumerable: a field is sent as a message, an element can't be
      reg.kind = f.kind;
      into.set(f.id, reg);
      fields.push(f);
    };
    for (const el of document.querySelectorAll(`input, textarea, select, [role="combobox"], ${WD_DROPDOWN}`)) {
      if (seen.has(el)) continue;
      const wdDropdown = el.matches(WD_DROPDOWN); // Workday's dropdown: a button that opens a list, with no role of its own
      const type = wdDropdown ? '' : (el.type || '').toLowerCase();
      const tag = el.tagName;
      if (tag === 'INPUT' && ['hidden', 'submit', 'button', 'image', 'reset', 'search', 'range', 'color'].includes(type)) continue;
      if (el.disabled || /captcha|honeypot/i.test(`${el.name} ${el.id} ${el.className}`)) continue;
      if (siteSearch(el)) continue;
      // Paylocity's dropdowns are a text box inside a box that opens a list, with no role of their own
      const combo = wdDropdown || el.getAttribute('role') === 'combobox' || (el.getAttribute('aria-autocomplete') === 'list' && !!el.closest('[aria-haspopup="listbox"]'));
      // Workday's search box shrinks away once its choice sits beside it as a pill: the box around both is the field
      const prompt = tag === 'INPUT' && el.closest('[data-automation-id="multiSelectContainer"]');
      const pills = prompt ? [...prompt.querySelectorAll('[data-automation-id="selectedItem"]')].map(textOf).filter(Boolean) : [];
      // Workday draws a date's boxes under its own MM / YYYY text (the box may be see-through): the date's wrapper is what shows
      const wdWrap = el.matches(WD_DATE_INPUT) ? el.closest('[data-automation-id="dateInputWrapper"]') : null;
      if (pills.length ? concealed(prompt) : type === 'file' ? !fileInSight(el) : wdWrap ? !onScreen(wdWrap) || concealed(wdWrap) : !onScreen(el) || !inSight(el)) continue;
      if (tag === 'INPUT' && el.readOnly && !combo && !sent) continue;
      if (!combo && type !== 'file' && comboStandIn(el)) continue;
      if (type !== 'file' && secretControl(el, type)) continue;
      const base = { type, autocomplete: el.getAttribute('autocomplete') || '', hint: hintOf(el),
        // Workday's dropdown button says it in its own name ("Degree Select One Required"), with no label pointing at it
        required: el.required || el.getAttribute('aria-required') === 'true' || (wdDropdown && /\brequired\s*$/i.test(el.getAttribute('aria-label') || '')) ||
          (type !== 'radio' && ([...(el.labels || [])].some(starred) || !!el.closest('.form-group.form-required'))),
        sections: sectionsOf(el), typeahead: !!prompt && !pills.length };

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
        // Ashby names each box of a "select all that apply" after its own choice: its fieldset is the group
        const set = el.closest('.ashby-application-form-input-checkbox-group, .ashby-application-form-input-radio-group');
        const same = set ? [...set.querySelectorAll(`input[type="${type}"]`)].filter((n) => onScreen(n) && inSight(n))
          : el.name ? [...document.querySelectorAll(`input[type="${type}"]`)].filter((n) => n.name === el.name && onScreen(n) && inSight(n)) : [el];
        same.forEach((n) => seen.add(n));
        if (type === 'checkbox' && same.length === 1) {
          add({ ...base, kind: 'checkbox', question: optionLabel(el) || questionOf(el), options: [], filled: false, current: el.checked ? 'Yes' : '' }, { els: [el] });
          continue;
        }
        const labels = same.map(optionLabel);
        const checked = same.filter((n) => n.checked).map(optionLabel);
        add({ ...base, kind: type === 'radio' ? 'radio' : 'checkboxes', question: groupQuestion(same[0], same), options: labels,
          // a group's own mark is on its heading; a choice's label marks only that choice
          required: el.required || !!el.closest('[aria-required="true"]') || starred((el.closest('fieldset') || el).querySelector('legend')) ||!!(set && set.querySelector('.ashby-application-form-question-title[class*="required" i]')),
          filled: checked.length > 0, current: checked.join(', '), hint: hintOf(same[0]) }, { els: same });
        continue;
      }
      if (type === 'file') {
        // the page's own "Autofill from resume" drop zone (Ashby's) asks nothing of the form: no row for it
        if (el.closest('[class*="autofill" i]') && !questionOf(el)) continue;
        add({ ...base, kind: 'file', question: fileQuestion(el) || hintOf(el), required: fileRequired(el), options: [], filled: !!(el.files && el.files.length),
          current: el.files && el.files[0] ? el.files[0].name : '', listed: listedFiles(el) }, { els: [el] });
        continue;
      }
      if (pills.length) { // chosen already: shown as it is, its list never opened
        add({ ...base, kind: 'combobox', question: questionOf(el), options: [], filled: true, current: pills.join(', ') }, { els: [el], chosen: true });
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
      // a text box that is a date picker (Ashby's "Pick date..."): it takes a date, never words like "2 weeks"
      // one text box for a month and year (placeholder "MM/YYYY"): it builds its own value from key presses
      const monthbox = tag === 'INPUT' && /^\s*mm\s*[/-]\s*yyyy\s*$/i.test(el.getAttribute('placeholder') || el.getAttribute('aria-label') || '');
      const datebox = !monthbox && tag === 'INPUT' && (/\bdate\b|datepicker|mm\s*\/\s*dd/i.test(`${el.className} ${el.getAttribute('placeholder') || ''}`) || !!el.closest('[class*="datepicker" i]'));
      add({ ...base, kind: tag === 'TEXTAREA' ? 'textarea' : 'text', question: questionOf(el), options: [], filled: !!el.value.trim(), current: el.value,
        ...(datebox ? { datebox: true } : {}), ...(monthbox ? { monthbox: true } : {}) }, { els: [el], search: !!base.typeahead, monthbox });
    }
    const done = new Set();
    // a radio group drawn with no input at all (role="radio" boxes): its choices are pressed like buttons
    for (const g of document.querySelectorAll('[role="radiogroup"]')) {
      if (g.querySelector('input[type="radio"]')) continue;
      const radios = [...g.querySelectorAll('[role="radio"]')].filter((n) => visible(n) && !concealed(n));
      if (radios.length < 2 || radios.some((n) => submitsByName(n) && n.form)) continue;
      radios.forEach((n) => done.add(n.parentElement));
      const on = radios.find((n) => n.getAttribute('aria-checked') === 'true');
      add({ kind: 'buttons', type: '', autocomplete: '', hint: '', required: markedRequired(radios[0]), question: groupQuestion(radios[0], radios),
        sections: sectionsOf(g), options: radios.map(choiceText), filled: !!on, current: on ? choiceText(on) : '' }, { els: radios });
    }
    // yes/no button pairs (Ashby's): two plain buttons reading Yes and No inside one wrapper
    for (const b of document.querySelectorAll('button')) {
      const p = b.parentElement;
      if (!p || done.has(p)) continue;
      const btns = [...p.children].filter((n) => n.tagName === 'BUTTON');
      const texts = btns.map((n) => JW.normalize(n.textContent));
      if (btns.length !== 2 || !(texts.includes('yes') && texts.includes('no')) || btns.some(submitsByName) || btns.some(concealed)) continue;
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
    // a field still marked keeps its mark under the id this scan gave it; one gone from the page loses it
    const kept = [...marks];
    marks.clear();
    for (const [old, m] of kept) {
      const now = [...registry].find(([, reg]) => reg.els.includes(m.els[0]));
      if (now) { m.id = now[0]; marks.set(now[0], m); }
      else { marks.set(old, m); unmark(old); }
    }
    for (const f of fields) f.suggested = marks.has(f.id);
    const noAi = aiNotice(fields);
    for (const f of fields) {
      if (f.kind !== 'combobox' || registry.get(f.id).chosen) continue;
      const el = registry.get(f.id).els[0];
      try {
        await openCombo(el);
        f.options = [...new Set(await optionTexts(el))].slice(0, 300);
        await closeCombo(el);
      } catch {
        f.options = [];
      }
    }
    for (const f of fields) f.weak = !f.question;
    for (const f of fields) f.question = f.question || clean(registry.get(f.id).els[0].getAttribute('placeholder') || f.hint);
    if (fields.length) trackForm();
    // the sections with their own Add button (add-entry.js, injected beside this): a certifications section with no entry yet
    const addable = globalThis.JWAdd ? ['work', 'education', 'cert'].filter((k) => globalThis.JWAdd.find(k)) : [];
    // the empty sections it adds nothing to (Languages): named in the panel as passed over
    const passed = globalThis.JWAdd && globalThis.JWAdd.others ? globalThis.JWAdd.others() : [];
    return { info: info(), fields, noAi, addable, passed, next: nextButton(), frame: location.href, ...(await framesHere()) };
  }

  /** The label of the page's own button that moves the form on, so the panel can name it. Read only, never pressed. */
  function nextButton() {
    const buttons = [...document.querySelectorAll('button, input[type="submit"], [role="button"]')].filter(visible);
    return JW.stepButton(buttons.map((b) => clean(b.textContent || b.value)));
  }

  /** Gives each field its help text, and says whether the page forbids AI for the whole application. */
  function aiNotice(fields) {
    for (const f of fields) {
      if (['text', 'textarea', 'radio', 'checkboxes', 'buttons', 'select', 'combobox', 'file'].includes(f.kind)) f.help = helpOf(registry.get(f.id).els);
    }
    return JW.formNoAi(document.body ? document.body.innerText : '', fields.map((f) => `${f.question} ${f.help || ''}`));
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
      // keyCode and which too: a page's key handler may read the old fields, not `key`
      const init = { key: ch, code: /\d/.test(ch) ? `Digit${ch}` : '', keyCode: ch.charCodeAt(0), which: ch.charCodeAt(0), charCode: ch.charCodeAt(0), bubbles: true, cancelable: true };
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

  // Workday's boxes are typed as a keyboard does and read back from the page (fill-check.js); the second try, when the
  // page didn't keep the first, is the way they were filled before
  const fillWorkdayDate = (reg, want) => globalThis.JWType.date(reg.els, want, () => reg.els.forEach((el, i) => typeKeys(el, want[i])));
  function fillMonthBox(el, text) {
    const d = JW.parseDate(text);
    const want = d && d.month && d.year ? `${String(d.month).padStart(2, '0')}/${d.year}` : '';
    if (!want) return { ok: false, error: 'Not a month and year: use MM/YYYY' };
    return globalThis.JWType.monthBox(el, want, () => { typeKeys(el, want); settle(el); });
  }
  const fillWorkdayText = (el, text) => globalThis.JWType.text(el, text, () => { typeInto(el, text); settle(el); });

  /** A split date's boxes, each given its part of `value` ("04/2023"): { ok, picked } or { ok: false, error }. */
  async function fillDate(reg, value) {
    const d = JW.parseDate(value);
    if (!d) return { ok: false, error: 'Not a date: use MM/YYYY' };
    const want = reg.parts.map((p) => d[p]);
    if (want.some((w) => !w)) return { ok: false, error: `Needs the ${reg.parts.filter((p, i) => !want[i]).join(' and ')} too` };
    if (reg.els.every((el) => el.matches(WD_DATE_INPUT))) return fillWorkdayDate(reg, want);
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
    // what each box shows now: its value, or (Workday) the text of the display box drawn over it
    const display = (el) => { const d = el.parentElement && el.parentElement.querySelector('[data-automation-id$="-display"]'); return d ? textOf(d) : ''; };
    const shown = reg.els.map((el) => (el.tagName === 'SELECT' ? el.value : el.getAttribute('aria-valuetext') || el.value || el.getAttribute('aria-valuenow') || display(el)));
    // a box showing a number shows the one typed; a month list may show its name
    const missed = reg.parts.filter((p, i) => (reg.els[i].tagName !== 'SELECT' && /\d/.test(shown[i]) ?!globalThis.JWType.sameNumber(shown[i], want[i]) : !/[a-z]{3}/i.test(shown[i])));
    if (missed.length) return { ok: false, error: `The page didn't take the ${missed.join(' and ')}` };
    const err = globalThis.JWType.fieldError(reg.els[0]);
    if (err) return { ok: false, error: `The page says "${err}": type the date yourself` };
    return { ok: true, picked: want.join('/') };
  }

  /** A button written type="submit". A button with no type is one too by default, but Ashby's Yes and No are that and
   * only choose, so only the written word counts. */
  const submitsByName = (el) => el.tagName === 'BUTTON' && el.getAttribute('type') === 'submit';

  const press = (el) => {
    if (submitsByName(el)) throw new Error('refusing to click a submit button');
    ['mousedown', 'mouseup'].forEach((t) => el.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true, view: window })));
    el.click();
  };

  /** Whether a box still holds a value a moment after Fill left it. */
  async function stays(el) {
    await wait(150);
    return !!String(el.value || '').trim();
  }

  /** The list of places a typed-in box offers (Lever's "Current location"): the box is only filled once one of them is
   * picked, and the page empties it on leaving otherwise. null for an ordinary box. */
  function suggestBox(el) {
    const field = el.parentElement;
    return (field && field.querySelector(':scope > [class*="dropdown-container" i] [class*="dropdown-results" i]')) || null;
  }

  /** Type into a box that offers places, wait for its list and pick the entry that matches (else the first, the
   * site's best guess for what was typed), then check it held. */
  async function fillSuggested(el, value) {
    const list = suggestBox(el);
    const shown = () => [...list.children].filter(visible);
    typeKeys(el, value);
    if (!(await waitFor(() => shown().length, 4000))) {
      settle(el); // left as the page leaves an unpicked place (Lever empties it), never looking filled
      await stays(el);
      return { ok: false, error: 'The page offered no place for it: type and pick it yourself' };
    }
    const opts = shown();
    let i = JW.optionIndex(value, opts.map(textOf));
    if (i < 0) i = Math.max(0, JW.placeIndex(value, opts.map(textOf)));
    const picked = textOf(opts[i]);
    press(opts[i]);
    await wait(100);
    settle(el);
    if (!(await stays(el))) return { ok: false, error: 'The page emptied it again: type and pick it yourself' };
    return { ok: true, picked };
  }

  /** Whether a dropdown now shows `picked`: in its own box (up to the level that holds another field), or, unless it
   * was typed there to search, as the box's value. A row never says filled while the dropdown still shows nothing. */
  function showsChoice(el, picked, typed, was) {
    const want = JW.normalize(picked);
    if (!want) return true;
    // a dropdown that shows a short form of its choice (Greenhouse's phone country: "United States +1" shows "+1")
    const now = JW.normalize(comboValue(el));
    if (now && now !== JW.normalize(was) && !/^select/.test(now) && ` ${want} `.includes(` ${now} `)) return true;
    // the box's own value counts unless it is only what was typed into it to search
    if (JW.normalize(el.value || '').includes(want) && JW.normalize(el.value) !== JW.normalize(typed || '')) return true;
    for (let box = el.parentElement, i = 0; box && box !== document.body && i < 5; i++, box = box.parentElement) {
      if ([...box.querySelectorAll('input, select, textarea, [role="combobox"]')].some((n) => n !== el && n.type !== 'hidden' && !comboStandIn(n) && onScreen(n))) break;
      const menu = comboListbox(el);
      const text = menu && box.contains(menu) ? '' : box.innerText;
      if (JW.normalize(text).includes(want) || [...box.querySelectorAll('input')].some((n) => n !== el && JW.normalize(n.value).includes(want))) return true;
    }
    return false;
  }

  async function fillCombo(el, value) {
    const was = comboValue(el);
    await openCombo(el);
    let opts = comboOptions(el);
    let i = JW.degreeOption(value, opts.map(textOf)); // a Degree list: the one entry at that level
    if (i < 0) i = JW.optionIndex(value, opts.map(textOf));
    let typed = ''; // what was typed into the box to search its list
    const long = windowed(el);
    if (long) { // scroll to the row: it is only on the page while in view
      await walkList(el, (shown) => {
        opts = shown;
        i = JW.optionIndex(value, shown.map(textOf));
        return i >= 0;
      });
    }
    if (i < 0 && !long && el.tagName === 'INPUT') {
      typeInto(el, value);
      typed = value;
      await waitFor(() => comboOptions(el).length, 700);
      opts = comboOptions(el);
      i = JW.optionIndex(value, opts.map(textOf));
      if (i < 0) i = JW.placeIndex(value, opts.map(textOf));
    }
    if (i < 0) {
      await closeCombo(el);
      return { ok: false, error: 'No matching option' };
    }
    const picked = textOf(opts[i]);
    press(opts[i]);
    await wait(60);
    if (comboOptions(el).length) await closeCombo(el);
    if (!(await waitFor(() => showsChoice(el, picked, typed, was), 400))) {
      return { ok: false, error: `The page didn't take "${picked}": pick it yourself` };
    }
    return { ok: true, picked };
  }

  // The rows a page lists its uploaded files in (Workday's file-upload-item, "Successfully Uploaded!" and delete control;
  // others' chips): there the file is on the page though no input holds it.
  const UPLOAD_ROWS = '[data-automation-id^="file-upload-item"], [data-automation-id="file-upload-successful"], [class*="uploaded" i], [class*="file-chip" i], [class*="filename" i], [class*="file-name" i]';
  const sentNow = new Map(); // "name|size" -> when attached by this script: its row may not be drawn yet

  function leafTexts(row) {
    const out = [];
    const walk = document.createTreeWalker(row, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) if (clean(n.textContent)) out.push(clean(n.textContent));
    return out;
  }

  /** The files listed as uploaded in the box around an upload input: [{ name, size }]. The climb stops at a box holding
   * another upload, so one upload's rows are never taken for another's. */
  function listedFiles(el) {
    for (let box = el.parentElement, i = 0; box && box !== document.body && i < 6; box = box.parentElement, i++) {
      if ([...box.querySelectorAll('input[type="file"]')].some((n) => n !== el)) break;
      const found = JW.uploadedFiles([...box.querySelectorAll(UPLOAD_ROWS)].map(leafTexts));
      if (found.length) return found;
    }
    return [];
  }

  /** The name the page already shows for this file (or one this script attached a moment ago), else ''. */
  function alreadyThere(el, file) {
    const at = sentNow.get(`${file.name}|${file.size}`);
    if (at && Date.now() - at < 8000) return file.name; // attached just now, its row not yet drawn
    return JW.uploadedAlready(listedFiles(el), file.name, file.size);
  }

  async function attachFile(el, file) {
    sentNow.set(`${file.name}|${file.size}`, Date.now());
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
    // a page that lists its uploads (Workday) takes the file from the input at once: a drop as well would add a second row
    const listsRows = el.matches('[data-automation-id^="file-upload"]') && (await waitFor(() => JW.uploadedAlready(listedFiles(el), file.name, file.size), 2000));
    if (zone && !listsRows) {
      const d = new DataTransfer();
      d.items.add(file);
      for (const t of ['dragenter', 'dragover', 'drop']) zone.dispatchEvent(new DragEvent(t, { bubbles: true, cancelable: true, dataTransfer: d }));
    }
  }

  // --- suggested answers, marked on the page --------------------------------------------------------------
  // A suggestion (an answer jobwatch drafted) goes into the form like any other, and the field is marked on the page
  // itself: an outline and a small tag beside it, "From you" in green (solid outline) when something of the person's own
  // backs the answer and "Check" in orange (dashed) when nothing quoted does (logic.js markTone), with the quoted fact,
  // Looks right, Undo, and Draft again for an essay on hover. The mark lives outside the form (a shadow root on <body>, buttons that never
  // submit) and only sets the field's outline, so it changes neither its value nor what is sent, nor the layout. It
  // goes once the person edits the field or confirms it.

  const marks = new Map(); // field id -> { target, outline, host, els, off }

  /** Whether a field already holds an answer: a suggestion never goes over what the person typed or picked. */
  function holds(reg, kind) {
    const els = reg.els;
    if (kind === 'radio' || kind === 'checkboxes') return els.some((n) => (drawnAs(n) ? drawnAs(n).getAttribute('aria-checked') === 'true' : n.checked));
    if (kind === 'buttons') return els.some((n) => n.getAttribute('aria-checked') === 'true' || n.getAttribute('aria-pressed') === 'true' || /active|selected|checked/i.test(n.className));
    if (kind === 'checkbox') return els[0].checked;
    if (kind === 'combobox') { const v = comboValue(els[0]); return !!v && !/^(select|choose|start typing)/i.test(v); }
    if (kind === 'select') return !!(els[0].selectedOptions[0] && els[0].selectedOptions[0].value);
    return !!String(els[0].value || '').trim();
  }

  /** The box to outline: the field, a dropdown's control, or the box that holds a group's choices. */
  function markTarget(els, kind) {
    if (kind === 'combobox') return comboControl(els[0]);
    if (els.length === 1) return drawnAs(els[0]) || els[0];
    let box = els[0].parentElement;
    while (box && !els.every((n) => box.contains(n))) box = box.parentElement;
    return box || els[0];
  }

  // The two tones (see logic.js markTone): the field's outline, and the tag's words.
  const TONES = {
    green: { line: '2px solid #1a7f37', words: '✓ From you', flash: 'rgba(26,127,55,.45)' },
    amber: { line: '2px dashed #b7791f', words: '! Check', flash: 'rgba(183,121,31,.45)' },
  };

  const CITED = { resume: 'Your resume', story: 'Your story', answer: 'Your earlier answer', details: 'Your details' };

  // The tag is only its words; what it says and its buttons open on hover or focus (the pop's padding bridges the gap,
  // so the pointer can reach them). --s is the text size chosen in Settings (1, 1.15 or 1.3). Nothing in it can be
  // selected: the page reads a selection's text (getSelection), closed root or not.
  const MARK_CSS = `:host{all:initial}.tag{--s:1;--c1:#1a7f37;--c2:#2da44e;position:absolute;z-index:2147483646;user-select:none;-webkit-user-select:none;
width:max-content;box-sizing:border-box;white-space:nowrap;cursor:pointer;font:700 calc(12px*var(--s))/1.25 system-ui,-apple-system,sans-serif;color:#fff;
background:linear-gradient(180deg,rgba(255,255,255,.22),rgba(255,255,255,0) 55%),linear-gradient(135deg,var(--c1),var(--c2));padding:3px 9px;border-radius:999px;
box-shadow:inset 0 1px 0 rgba(255,255,255,.4),0 2px 8px rgba(20,30,60,.3);pointer-events:auto;outline:none}
.tag.amber{--c1:#8a5300;--c2:#b7791f}.tag:hover,.tag:focus-within{z-index:2147483647}.tag:focus-visible{box-shadow:0 0 0 3px rgba(9,105,218,.55)}
.pop{display:none;position:absolute;top:100%;right:0;padding-top:6px;cursor:default;white-space:normal;text-align:left}
.card{width:max-content;max-width:min(340px,calc(100vw - 16px));box-sizing:border-box;background:#fff;color:#1b2030;
font:500 calc(13.5px*var(--s))/1.45 system-ui,-apple-system,sans-serif;padding:9px 11px;border-radius:12px;border:2px solid var(--c2);box-shadow:0 14px 34px rgba(15,25,60,.32)}
.head{font-weight:800;color:var(--c1)}.why{margin-top:4px;overflow-wrap:anywhere}.acts{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
button{all:unset;cursor:pointer;font:700 calc(12.5px*var(--s))/1 system-ui,-apple-system,sans-serif;white-space:nowrap;border-radius:999px;padding:6px 10px;
border:1px solid #c9d1e3;color:#1b2030;background:linear-gradient(180deg,#fff,#eef1f8)}button:hover{border-color:var(--c2)}
button:focus-visible{outline:2px solid #0969da;outline-offset:1px}button.ok{color:#fff;border-color:transparent;background:#1a7f37}
.tag.up .pop{top:auto;bottom:100%;padding:0 0 6px}.tag.left .pop{right:auto;left:0}.tag:hover .pop,.tag:focus-within .pop{display:block}
@media (prefers-color-scheme:dark){.card{background:#161b22;color:#e6edf3}.head{color:var(--c2)}button{background:#222936;color:#e6edf3;border-color:#3d4656}}`;

  // Settings > Appearance > Text size, for the tags too
  const SCALE = { default: 1, large: 1.15, larger: 1.3 };
  let scale = 1;
  const rescale = (size) => {
    scale = SCALE[size] || 1;
    for (const m of marks.values()) m.tag.style.setProperty('--s', String(scale));
    placeAll();
  };
  try {
    const storage = alive() && globalThis.chrome.storage;
    if (storage) {
      storage.local.get('textSize').then((s) => rescale(s.textSize), () => {});
      storage.onChanged.addListener((c, area) => { if (area === 'local' && c.textSize) rescale(c.textSize.newValue); });
    }
  } catch { /* not in the extension (a test page): the default size */ }

  /** What a tag must not cover: the drawn text (labels, help, choices: as wide as its glyphs, not its block) and the
   * controls of a field's form. */
  function inTheWay(root) {
    const rects = [];
    const range = document.createRange();
    const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      if (!n.nodeValue.trim() || /^(STYLE|SCRIPT|OPTION|TEXTAREA|NOSCRIPT)$/.test(n.parentElement.tagName)) continue;
      range.selectNodeContents(n);
      rects.push(...range.getClientRects());
    }
    for (const n of root.querySelectorAll('input, textarea, select, button, img, [role="combobox"], [role="radio"], [role="checkbox"], [contenteditable="true"]')) {
      rects.push(n.getBoundingClientRect());
    }
    return rects.filter((r) => r.width >= SMALLEST && r.height >= SMALLEST);
  }

  const covered = (box, rects) => rects.reduce((sum, r) => sum + Math.max(0, Math.min(box.right, r.right) - Math.max(box.left, r.left))
    * Math.max(0, Math.min(box.bottom, r.bottom) - Math.max(box.top, r.top)), 0);

  const LIP = 3; // px a tag may lap over a field's border

  /** Put a field's tag where it covers nothing: beside the field, level with its top; else on its top border at the
   * right (or further left), in a group's own empty corner, or on its bottom border. With no clear spot at all, it goes
   * where it covers least. `rects` gains the tag, so the next one avoids it. */
  function placeTag(m, rects) {
    const r = m.target.getBoundingClientRect();
    const tag = m.tag; // not the shadow root's first child: that is its <style>
    tag.style.display = r.width || r.height ? 'block' : 'none';
    if (!r.width && !r.height) return;
    const width = document.documentElement.clientWidth;
    // a box's text is inside it; a group's box has empty room of its own, and its words are among `rects`
    const own = m.els.length === 1 ? [{ left: r.left + LIP, top: r.top + LIP, right: r.right - LIP, bottom: r.bottom - LIP }] : [];
    const itself = (q) => q.left === r.left && q.top === r.top && q.width === r.width && q.height === r.height;
    const avoid = [...rects.filter((q) => !itself(q)), ...own]; // the field's whole box is in `rects`: only its inside counts
    let best = null;
    const attempt = (x, y, w, h) => {
      if (x < 0 || x + w > width || y + window.scrollY < 0) return false;
      const over = covered({ left: x, top: y, right: x + w, bottom: y + h }, avoid);
      if (!best || over < best.over) best = { w, h, x, y, over };
      return !over;
    };
    Object.assign(tag.style, { top: '0px', left: '0px' });
    const [w, h] = [tag.offsetWidth, tag.offsetHeight];
    const xs = [0, 0.25, 0.5, 0.75].map((f) => r.right - w - f * Math.max(0, r.width - w));
    const fits = attempt(r.right + 8, r.top, w, h)
      || [r.top + LIP - h, r.top, r.bottom - LIP].some((y) => xs.some((x) => attempt(x, y, w, h)));
    if (!fits) attempt(r.right - w, r.top - h / 2, w, h); // packed all round: also try half over the top border
    if (!best) best = { w, h, x: r.left, y: r.top }; // a field off the window's side
    // Measured from the host, which a positioned <body> moves off the page's own corner.
    const o = m.host.getBoundingClientRect();
    tag.style.left = `${best.x - o.left}px`;
    tag.style.top = `${best.y - o.top}px`;
    // the popover grows into the window: from the tag's left edge in its left half, upward from a tag above its field
    tag.classList.toggle('left', best.x + best.w / 2 < width / 2);
    tag.classList.toggle('up', best.x < r.right && best.y < r.top && r.top > 180);
    rects.push({ left: best.x, top: best.y, right: best.x + best.w, bottom: best.y + best.h });
  }

  const placeMarks = () => {
    const seen = new Map(); // one reading of each form, shared by its tags
    for (const m of marks.values()) {
      const root = m.target.closest('form') || document.body;
      if (!seen.has(root)) seen.set(root, inTheWay(root));
      placeTag(m, seen.get(root));
    }
  };

  let placing = 0;
  const placeAll = () => {
    if (placing) return;
    placing = requestAnimationFrame(() => { placing = 0; placeMarks(); });
  };

  /** Take a mark off (the field keeps its value) and tell the panel why: 'edited', 'confirmed', 'undone' or 'gone'. */
  function unmark(id, how) {
    const m = marks.get(id);
    if (!m) return;
    marks.delete(id);
    m.target.style.outline = m.outline[0];
    m.target.style.outlineOffset = m.outline[1];
    m.host.remove();
    m.off();
    if (!marks.size) { window.removeEventListener('scroll', placeAll, true); window.removeEventListener('resize', placeAll); }
    if (how) tell({ type: 'suggestion', id, how });
  }

  async function undo(id, reg, kind) {
    const els = reg.els;
    unmark(id); // first: a box's click counts as a real change, which would read as the person's own edit
    if (kind === 'checkboxes') {
      for (const n of els) if (drawnAs(n) ? drawnAs(n).getAttribute('aria-checked') === 'true' : n.checked) (drawnAs(n) ? (n.closest('label') || n) : n).click();
    } else if (kind === 'checkbox') { if (els[0].checked) els[0].click(); }
    else if (kind === 'radio') { // no click unpicks a radio: the choice jobwatch made is cleared as the page would see it
      const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'checked').set;
      for (const n of els) if (n.checked) { set.call(n, false); n.dispatchEvent(new Event('input', { bubbles: true })); n.dispatchEvent(new Event('change', { bubbles: true })); }
    } else if (kind === 'select') { setNative(els[0], ''); settle(els[0]); }
    else { typeInto(els[0], ''); settle(els[0]); }
    tell({ type: 'suggestion', id, how: 'undone' });
  }

  /** Mark a field Fill just gave a suggestion: { fact, essay, tone } (tone: logic.js markTone). */
  function mark(id, reg, kind, info) {
    unmark(id);
    const target = markTarget(reg.els, kind);
    const tone = info && info.tone === 'green' ? 'green' : 'amber';
    const m = { id, tone, target, els: reg.els, outline: [target.style.outline, target.style.outlineOffset] }; // id: a rescan renumbers it
    // a plain div: nothing the page can see (tag name, id, class, attribute, text) names the tool
    const host = document.createElement('div');
    host.style.cssText = 'position:absolute;top:0;left:0;width:0;height:0;';
    // closed: the page's own scripts (and a session recorder) can't read the tag, whose hover quotes the resume, a story
    // or an earlier answer. The host carries nothing but its position; only this script holds the root.
    const root = host.attachShadow({ mode: 'closed' });
    const btn = (text, title, on) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = text;
      b.title = title;
      b.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); on(); });
      return b;
    };
    const tag = document.createElement('div');
    tag.className = `tag ${tone}`;
    tag.setAttribute('role', 'note');
    tag.setAttribute('aria-label', 'Suggested by jobwatch: check this answer');
    tag.tabIndex = 0; // the keyboard opens its buttons and the why, as the pointer does
    tag.style.setProperty('--s', String(scale));
    const words = document.createElement('span');
    words.textContent = TONES[tone].words;
    // who suggested it and why, with the buttons, in a popover inside this closed root (not a title: slow to show, and
    // tiny, and the page could read one outside the root)
    const div = (className, text) => {
      const d = document.createElement('div');
      d.className = className;
      if (text) d.textContent = text;
      return d;
    };
    const pop = div('pop');
    const card = div('card');
    card.setAttribute('role', 'tooltip');
    const why = div('why', (info && info.why) || (info && info.fact ? `Based on: ${info.fact}` : 'Drafted by jobwatch from your resume and stories: read it before you submit.'));
    card.append(div('head', 'Suggested by jobwatch'), why);
    const style = document.createElement('style');
    style.textContent = MARK_CSS;
    // a drawn radio, a Yes/No pair or a dropdown can't be emptied again: change the pick on the page instead
    const undoable = ['text', 'textarea', 'checkbox', 'checkboxes', 'select'].includes(kind) || (kind === 'radio' && !reg.els.some(drawnAs));
    const acts = div('acts');
    const keep = btn('Looks right', 'Keep this answer and take the mark off', () => unmark(m.id, 'confirmed'));
    keep.className = 'ok';
    acts.append(...[keep,
      undoable ? btn('Undo', 'Empty the field again', () => undo(m.id, reg, kind)) : null,
      info && info.essay ? btn('Draft again', 'Ask jobwatch for another draft', () => tell({ type: 'suggestion', id: m.id, how: 'redraft' })) : null].filter(Boolean));
    // what a green one quotes, to read in jobwatch. The popover says only the kind; which one stays in this script's
    // memory and goes to the background, so no address or id is ever in the page's DOM.
    const cites = tone === 'green' ? ((info && info.cites) || []).filter((c) => CITED[c.kind]) : [];
    if (cites.length) {
      const links = div('acts');
      links.append(...cites.map((cite) => btn(`${CITED[cite.kind]} ↗`, 'Open it in jobwatch', () => tell({ type: 'openSource', cite }))));
      card.append(links);
    }
    card.append(acts);
    pop.append(card);
    tag.append(words, pop);
    root.append(style, tag);
    document.body.append(host);
    // the person's own change (not a click into the box to read it; a Yes/No button has only its click)
    const edited = (e) => { if (e.isTrusted) unmark(m.id, 'edited'); };
    const on = [...new Set([target, ...reg.els])];
    const types = kind === 'buttons' ? ['click'] : ['input', 'change'];
    for (const n of on) for (const t of types) n.addEventListener(t, edited, true);
    m.host = host;
    m.root = root;
    m.tag = tag;
    m.why = why;
    m.off =() => { for (const n of on) for (const t of types) n.removeEventListener(t, edited, true); };
    target.style.outline = TONES[tone].line;
    target.style.outlineOffset = '2px';
    marks.set(id, m);
    if (marks.size === 1) { window.addEventListener('scroll', placeAll, true); window.addEventListener('resize', placeAll); }
    placeMarks();
    placeAll(); // again once the page has settled (it may answer a fill by drawing more)
  }

  /** Bring a field into view and flash its outline, for the panel's jump links. */
  function reveal(id) {
    const reg = registry.get(String(id).split('~')[0]);
    if (!reg) return false;
    const target = markTarget(reg.els, reg.els.length > 1 ? 'radio' : '');
    target.scrollIntoView({ block: 'center', behavior: 'smooth' });
    const was = [target.style.boxShadow, target.style.transition];
    target.style.transition = 'box-shadow .3s';
    const marked = [...marks.values()].find((m) => m.target === target);
    target.style.boxShadow = `0 0 0 4px ${marked ? TONES[marked.tone].flash : 'rgba(124,92,255,.45)'}`;
    setTimeout(() => { target.style.boxShadow = was[0]; target.style.transition = was[1]; }, 1600);
    return true;
  }

  /** fillField, but a suggestion (`item.suggest`: { fact, essay, replace }) never goes over an answer already there
   * (unless it replaces jobwatch's own suggestion, still marked), and is marked on the page once it is in. */
  async function fillOne(item) {
    // a row of its own for one of several files going into the same upload box ("f12~cert~ica"): the box is f12
    if (String(item.id).includes('~')) return { ...(await fillOne({ ...item, id: String(item.id).split('~')[0] })), id: item.id };
    const reg = registry.get(item.id);
    if (item.suggest && reg && holds(reg, item.kind) && !(item.suggest.replace && marks.has(item.id))) {
      return { id: item.id, ok: false, kept: true, error: 'Answered on the page already: left as it is' };
    }
    const r = await fillField(item);
    if (r.ok && item.suggest) mark(item.id, reg, item.kind, item.suggest);
    return r;
  }

  async function fillField(item) {
    const reg = registry.get(item.id);
    if (!reg) return { id: item.id, ok: false, error: 'The page changed; scan again' };
    if (reg.chosen) return { id: item.id, ok: false, kept: true, error: 'Chosen on the page already: change it there' };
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
        // listed on the page already (a Rescan, a second press of Fill): never a second copy, and none is taken off
        const had = alreadyThere(els[0], { name: item.resume.name, size: bytes.length });
        if (had) return { id: item.id, ok: true, picked: had, already: true };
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
        const picks = JW.pickedOptions(value, els.map(label), item.kind === 'checkboxes').map((i) => els[i]);
        if (!picks.length) return { id: item.id, ok: false, error: 'No matching option' };
        if (!picks.every((el) => (item.kind === 'buttons' ? !concealed(el) : inSight(el)))) return { id: item.id, ok: false, error: "Out of sight on the page: jobwatch fills only what you can see" };
        for (const el of picks) {
          // Workable's: the input is hidden inside a drawn role="radio" box, which says what is chosen (aria-checked); its
          // label takes the press the way a person's click does, and the input's own checked can lag behind
          const drawn = item.kind !== 'buttons' && drawnAs(el);
          if (item.kind === 'buttons') press(el);
          else if (drawn && drawn.getAttribute('aria-checked') !== 'true') (el.closest('label') || el).click();
          else if (!drawn && !el.checked) el.click();
          await wait(60); // a page that redraws the choice itself may put the old one back
          if (drawn) await waitFor(() => drawn.getAttribute('aria-checked') === 'true', 300);
          const took = drawn ? drawn.getAttribute('aria-checked') === 'true'
            : item.kind !== 'buttons' ? el.checked : el.getAttribute('role') !== 'radio' || el.getAttribute('aria-checked') === 'true';
          if (!took) return { id: item.id, ok: false, error: "The page didn't take the choice: click it yourself" };
        }
        return { id: item.id, ok: true, picked: picks.map(label).join(', ') };
      }
      if (item.kind === 'date') return { id: item.id, ...(await fillDate(reg, value)) };
      if (item.kind === 'checkbox') {
        const want = /^(yes|true|checked)/i.test(value);
        if (!want && !/^(no|false)/i.test(value)) return { id: item.id, ok: false, error: 'A box takes only a yes or no: tick it yourself' };
        const drawn = drawnAs(els[0]);
        const isOn = () => (drawn ? drawn.getAttribute('aria-checked') === 'true' : els[0].checked);
        if (want !== isOn()) (drawn ? (els[0].closest('label') || els[0]) : els[0]).click();
        await wait(60);
        if (isOn() !== want) {
          return { id: item.id, ok: false, error: "The page didn't take it: tick it yourself" };
        }
        return { id: item.id, ok: true, picked: want ? 'Ticked' : 'Not ticked' };
      }
      if (item.kind === 'combobox') return { id: item.id, ...(await fillCombo(els[0], value)) };
      const text = els[0].tagName === 'INPUT' ? JW.oneLine(value) : value;
      if (reg.search && globalThis.JWWorkday.takesMany(els[0])) return { id: item.id, ...(await globalThis.JWWorkday.searchMany(els[0], value)) }; // Skills: one entry per item
      if (reg.search) return { id: item.id, ...(await globalThis.JWWorkday.search(els[0], text, item.exact === true)) }; // Workday's search box: three letters, Enter, the entry
      if (reg.monthbox) return { id: item.id, ...(await fillMonthBox(els[0], text)) }; // a MM/YYYY box takes key presses
      if (suggestBox(els[0])) return { id: item.id, ...(await fillSuggested(els[0], text)) };
      if (els[0].closest('[data-automation-id^="formField"]')) return { id: item.id, ...(await fillWorkdayText(els[0], text)) };
      typeInto(els[0], text);
      settle(els[0]);
      // a box the page empties again (a date picker given words, a place box nobody picked from) is not filled
      if (!(await stays(els[0]))) return { id: item.id, ok: false, error: "The page emptied it again: type or pick it yourself" };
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

  /** A whole new entry on the step (the person pressed the page's "Add Another"): a heading with fields under it that the
   * scan never saw. Three or more new boxes, so one follow-up question or a menu's search box doesn't read the step again. */
  const reported = new WeakSet(); // boxes already said to be new once: a box the scan never takes can't ask for a read again
  function entryAdded() {
    const known = new Set(scanned.flat());
    const fresh = [...document.querySelectorAll('input:not([type=hidden]), textarea, select')]
      .filter((n) => !known.has(n) && !reported.has(n) && n.type !== 'file' && onScreen(n));
    if (fresh.length < 3 || !fresh.some((n) => /^(work|employment|education|school|degree|reference|project|language|certification)/i.test(sectionsOf(n)[0] || ''))) return false;
    fresh.forEach((n) => reported.add(n));
    return true;
  }

  function checkReplaced() {
    checkTimer = 0;
    if (!alive()) return standDown();
    if (filling) return;
    if (!JW.formReplaced(scanned.length, scanned.filter(stillThere).length) && !entryAdded()) return;
    stopTracking();
    tell({ type: 'formChanged' });
  }

  // The person answering on the page: after their own click or typing, say which of the scanned fields hold an answer
  // (yes or no, never the value), so the panel stops asking for it. A Yes/No button pair has no change event, and a
  // dropdown's list may hang outside the form, so every press on the page counts.
  const ANSWERING = ['click', 'input', 'change', 'keyup'];
  let answerTimer = 0;

  function onAnswer(e) {
    if (!e.isTrusted) return;
    if (!alive()) return standDown();
    clearTimeout(answerTimer);
    answerTimer = setTimeout(tellAnswers, 250); // once the page has drawn what was pressed
  }

  function answeredNow(reg) {
    if (reg.kind === 'date') return reg.els.every((n) => String(n.value || '').trim());
    if (reg.kind !== 'file') return holds(reg, reg.kind);
    // many upload boxes empty their input once they have the file: its name still on the page counts
    const [input] = reg.els;
    if (input.files && input.files[0]) reg.had = input.files[0].name;
    return !!reg.had && (!!(input.files && input.files.length) || document.body.innerText.includes(reg.had));
  }

  /** Which of the scanned fields hold an answer now ({ f1: true }), never the value: after a Fill, so a box the page
   * emptied again later (a page that redraws a box from its own state) is not counted as filled. */
  function held() {
    const fields = {};
    for (const [id, reg] of registry) {
      if (!reg.els.every((n) => n.isConnected)) continue;
      // Workday's search box empties itself once its choice sits beside it as a pill: the pill is the answer
      const box = reg.els[0].closest('[data-automation-id="multiSelectContainer"]');
      fields[id] = !!answeredNow(reg) || !!(box && box.querySelector('[data-automation-id="selectedItem"]'));
    }
    return fields;
  }

  function tellAnswers() {
    const fields = {};
    for (const [id, reg] of registry) if (reg.els.every((n) => n.isConnected)) fields[id] = !!answeredNow(reg);
    tell({ type: 'answered', fields });
  }

  function stopTracking() {
    for (const type of ANSWERING) document.removeEventListener(type, onAnswer, true);
    clearTimeout(answerTimer);
    if (observer) observer.disconnect();
    observer = null;
    clearTimeout(checkTimer);
    checkTimer = 0;
  }

  function trackForm() {
    scanned = [...registry.values()].map((reg) => reg.els);
    for (const type of ANSWERING) document.addEventListener(type, onAnswer, true); // the same one twice adds once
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
    for (const f of gather({ sent: true })) {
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
    return { pairs, cover, missing, files, asked, boxes };
  }

  const collect = () => sending().pairs;

  function capture() {
    if (!alive()) return standDown();
    const now = Date.now();
    if (now - lastCapture < 1500) return;
    lastCapture = now;
    const before = JW.successPhrases(document.body.innerText);
    tell({ type: 'captured', before, ...sending(), info: info(), frame: location.href });
    poll(before);
  }

  /** A multi-step form moving on: what this step holds is kept too, since it leaves the page. */
  function keepStep() {
    if (!alive()) return standDown();
    watcher++; // moving on: the last Submit didn't send it, and what a later step says is not its confirmation
    polling = false;
    tell({ type: 'captured', step: true, ...sending(), info: info(), frame: location.href });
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
        tell({ type: 'looksSubmitted' });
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
    const b = e.target.closest && e.target.closest('button, input[type="submit"], input[type="image"], [role="button"]');
    if (!b) return;
    if (![...registry.values()].some((reg) => reg.els.includes(b))) pressed = { at: Date.now(), el: b };
    if (isSubmitControl(b)) capture();
    else if (/\b(next|continue)\b/i.test(labelOf(b))) keepStep();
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
    for (const id of [...marks.keys()]) unmark(id); // a mark whose buttons nobody can hear goes too
  }

  // --- the job posting on screen (the side panel's "Save this posting to jobwatch"), on a company's page ---------

  /** The company page's title and company, and the text it shows (its main part, else the whole page). */
  function readPosting() {
    const main = document.querySelector('main, [role="main"], article');
    const root = main && main.innerText.length > 400 ? main : document.body;
    const { title, company } = info();
    return { title, company, text: JW.tidyText(root.innerText) };
  }

  const suggested = () => [...marks.keys()];
  // For tests, through the extension (this script's own world, which the page can't reach): each tag as drawn, and a
  // press of one of its buttons. The roots are closed, so nothing else can see inside them.
  const tags = () => [...marks.values()].map((m) => {
    const r = m.tag.getBoundingClientRect();
    return { id: m.id, top: r.top, bottom: r.bottom, left: r.left, right: r.right, why: m.why.textContent, tone: m.tone,
      buttons: [...m.tag.querySelectorAll('button')].map((b) => b.textContent), style: getComputedStyle(m.root.querySelector('style')).display,
      // where each button is drawn, for the videos' pointer (a hidden one has no box)
      boxes: Object.fromEntries([...m.tag.querySelectorAll('button')].map((b) => { const q = b.getBoundingClientRect(); return [b.textContent, q.width ? { x: q.left, y: q.top, width: q.width, height: q.height } : null]; })) };
  });
  const pressTag = (label, nth = 0) => {
    const b = [...marks.values()].flatMap((m) => [...m.tag.querySelectorAll('button')]).filter((x) => x.textContent === label)[nth];
    if (b) b.click();
    return !!b;
  };
  globalThis.JWPage = { scan, fill, held, info, collect, sending, watch, gather, aiNotice, readPosting, alive, standDown, nameOf, reveal, unmark, suggested, tags, pressTag };
})();
