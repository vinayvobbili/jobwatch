/* Copied from chrome-extension/page-see.js by scripts/try_demo.py build: don't edit here. */
/** page.js's part, loaded first: reading text, and what the person can see. It starts the parts' shared object. */
(function () {
  'use strict';
  // A live copy of page.js keeps the parts it was loaded with: these files then define nothing, and page.js returns.
  const earlier = globalThis.JWPage;
  if (earlier && earlier.alive && earlier.alive()) {
    globalThis.JWPageParts = null;
    return;
  }
  const P = globalThis.JWPageParts = { registry: new Map() };
  const runtime = globalThis.chrome && globalThis.chrome.runtime;
  const alive = () => { try { return !!runtime.id; } catch { return false; } };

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

  // --- a form inside web components (open shadow roots) ----------------------------------------------------------

  /** An element's parent, across a shadow root's edge to the host it is drawn in. */
  const parentOf = (n) => n.parentElement || (n.parentNode && n.parentNode.host) || null;

  /** Every open shadow root under `scope` (the page, or such a root), nested ones too. A closed one stays the page's. */
  function shadowRoots(scope = document) {
    const out = [];
    for (const n of scope.querySelectorAll('*')) if (n.shadowRoot) out.push(n.shadowRoot, ...shadowRoots(n.shadowRoot));
    return out;
  }

  /** querySelectorAll, into open shadow roots too, in the order the page draws them: a root's elements in its host's
   * place. A page with none (most) is one querySelectorAll. */
  function deepAll(selector, scope = document) {
    if (![...scope.querySelectorAll('*')].some((n) => n.shadowRoot)) return [...scope.querySelectorAll(selector)];
    const out = [];
    const walker = document.createTreeWalker(scope, NodeFilter.SHOW_ELEMENT);
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      if (n.matches(selector)) out.push(n);
      if (n.shadowRoot) out.push(...deepAll(selector, n.shadowRoot));
    }
    return out;
  }

  /** The element with this id in `el`'s own tree (a shadow root keeps its own ids), else in the page. */
  function byIdNear(el, id) {
    const root = el && el.getRootNode ? el.getRootNode() : null;
    return (root && root !== document && root.getElementById ? root.getElementById(id) : null) || document.getElementById(id);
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
    for (let n = box; n && n.nodeType === 1; n = parentOf(n)) {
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
    if (type === 'radio' || type === 'checkbox') return [P.drawnAs(el), ...(el.labels || []), el.closest('label')].some((b) => b && !concealed(b));
    if (el.getAttribute('role') === 'combobox') return !concealed(P.comboControl(el));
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

  Object.assign(P, { runtime, alive, clean, starred, textOf, wait, waitFor, visible, parentOf, shadowRoots, deepAll,
    byIdNear, SMALLEST, concealed, inSight, fileInSight });
})();
