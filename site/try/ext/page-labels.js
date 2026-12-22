/* Copied from chrome-extension/page-labels.js by scripts/try_demo.py build: don't edit here. */
/** page.js's part: what question a field asks, from its labels, headings and the text around it. */
(function () {
  'use strict';
  const P = globalThis.JWPageParts;
  if (!P) return; // a live copy of page.js is already on this page (page-see.js)
  const JW = globalThis.JW;
  const { clean, textOf, visible, byIdNear } = P; // page-see.js
  const { adapter } = P; // page-sites.js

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
  const choiceText = (el) => textOf(el) || clean(el.getAttribute('aria-label') || '') || byIds(el.getAttribute('aria-labelledby') || '', el);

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

  /** The text of the elements `ids` names (aria-labelledby), looked up in `el`'s own tree first (a web component's). */
  function byIds(ids, el) {
    return clean(String(ids).split(/\s+/).map((i) => byIdNear(el, i)).filter(Boolean).map((n) => n.textContent).join(' '));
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
      const t = byIds(el.getAttribute('aria-labelledby'), el);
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
      const parts = ids.map((id) => byIdNear(box, id)).filter(Boolean).map(textOf).filter((t) => t && !FILE_JUNK.test(t));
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
      if (g.getAttribute('aria-labelledby') && byIds(g.getAttribute('aria-labelledby'), g)) return byIds(g.getAttribute('aria-labelledby'), g);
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
      const t = byIds(box.getAttribute('aria-labelledby'), box);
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
    const site = adapter();
    if (site.section) add(site.section(el)); // an entry the site marks only by its place (Greenhouse's Education)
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
    // Lever's: the whole group sits in one more <label>, which the browser counts as the first choice's too; its text
    // is every choice's, so "Decline to answer" matched it and ticked the first. A choice's label holds no other choice.
    const alone = (l) => ![...l.querySelectorAll('input[type="radio"], input[type="checkbox"]')].some((n) => n !== input);
    const own = [...(input.labels || [])].filter(alone).map(labelText).find(Boolean);
    if (own) return own;
    const wrap = input.closest('label');
    if (wrap && alone(wrap) && labelText(wrap)) return labelText(wrap);
    if (input.getAttribute('aria-label')) return clean(input.getAttribute('aria-label'));
    const next = input.nextSibling && clean(input.nextSibling.textContent || '');
    return next || input.value || '';
  }

  const hintOf = (el) => [el.name, el.id, el.getAttribute('placeholder'), el.getAttribute('data-qa'),
    el.getAttribute('aria-label')].filter(Boolean).join(' ').replace(/[_\-[\]]+/g, ' ');

  Object.assign(P, { labelText, drawnAs, onScreen, choiceText, markedRequired, comboStandIn, nearby, questionOf,
    fileQuestion, fileRequired, groupQuestion, sectionsOf, dateGroup, dateLabel, optionLabel, hintOf });
})();
